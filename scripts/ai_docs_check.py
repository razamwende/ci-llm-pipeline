import os
import sys
import json
import ast
from pathlib import Path
from common import llm_call, get_changed_python_files, save_report, post_mr_comment


SYSTEM_DOCS = """Tu es un expert en documentation Python.
Analyse le code et identifie les éléments manquants ou incomplets.
Réponds UNIQUEMENT en JSON :
{
  "coverage_score": <entier 0-100>,
  "issues": [
    {
      "file": "<fichier>",
      "element": "<fonction ou classe>",
      "type": "missing_docstring|incomplete_docstring|missing_type_hints|missing_return_type",
      "message": "<description>"
    }
  ],
  "summary": "<résumé>"
}"""


def check_file_docs(filepath: str) -> list[dict]:
    """
    Analyse un fichier Python et retourne les problèmes de documentation.
    Utilise AST pour détecter les fonctions sans docstring ou sans type hints.
    """
    try:
        source = Path(filepath).read_text()
        tree = ast.parse(source)
    except (FileNotFoundError, SyntaxError):
        return []
    
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Ignorer les fonctions privées (commencent par __)
            if node.name.startswith("__") and node.name.endswith("__"):
                continue
            
            # Vérifier docstring
            has_docstring = (
                node.body and
                isinstance(node.body[0], ast.Expr) and
                isinstance(node.body[0].value, ast.Constant)
            )
            if not has_docstring:
                issues.append({
                    "file": filepath,
                    "element": node.name,
                    "type": "missing_docstring",
                    "message": f"La fonction `{node.name}` (ligne {node.lineno}) n'a pas de docstring"
                })
            
            # Vérifier return type hint
            if node.returns is None and node.name != "__init__":
                issues.append({
                    "file": filepath,
                    "element": node.name,
                    "type": "missing_return_type",
                    "message": f"La fonction `{node.name}` n'a pas d'annotation de retour"
                })
    
    return issues


def run_docs_check() -> int:
    print("📖 Vérification de la documentation...")
    
    changed_files = get_changed_python_files()
    
    if not changed_files:
        print("ℹ️ Aucun fichier Python modifié.")
        save_report("docs_check", {"coverage_score": 100, "issues": [], "summary": "Aucun fichier à vérifier"}, "# Docs Check\n\nAucun fichier modifié.")
        return 0
    
    print(f"🔍 {len(changed_files)} fichier(s) Python à vérifier")
    
    # Analyse AST statique
    all_issues = []
    for filepath in changed_files:
        if Path(filepath).exists():
            all_issues.extend(check_file_docs(filepath))
    
    # Calculer score : -10 par problème, plancher à 0
    coverage_score = max(0, 100 - (len(all_issues) * 10))
    
    data = {
        "coverage_score": coverage_score,
        "issues": all_issues,
        "summary": f"{len(all_issues)} problème(s) de documentation sur {len(changed_files)} fichier(s)"
    }
    
    # Générer rapport Markdown
    md = ["# 📖 AI Docs Check\n"]
    md.append(f"**Score de couverture** : {coverage_score}/100")
    md.append(f"**Fichiers analysés** : {len(changed_files)}")
    md.append(f"**Problèmes** : {len(all_issues)}\n")
    
    if all_issues:
        md.append("## Problèmes détectés\n")
        by_file: dict[str, list] = {}
        for issue in all_issues:
            by_file.setdefault(issue['file'], []).append(issue)
        
        for filepath, issues in by_file.items():
            md.append(f"### `{filepath}`")
            for issue in issues:
                type_icon = {
                    "missing_docstring": "📝",
                    "missing_return_type": "📌",
                    "incomplete_docstring": "⚠️",
                }.get(issue['type'], "•")
                md.append(f"- {type_icon} {issue['message']}")
            md.append("")
    else:
        md.append("✅ Documentation complète sur tous les fichiers modifiés !")
    
    markdown = "\n".join(md)
    save_report("docs_check", data, markdown)
    
    # Poster si des problèmes existent
    if all_issues:
        try:
            post_mr_comment(
                f"## 📖 AI Docs Check\n\n"
                f"Score : **{coverage_score}/100** | "
                f"{len(all_issues)} problème(s) de documentation\n\n"
                "[Voir le rapport dans les artefacts CI]"
            )
        except Exception as e:
            print(f"⚠️ Commentaire impossible: {e}")
    
    print(f"✅ Vérification terminée. Score : {coverage_score}/100")
    return 0  # Ce job n'est pas bloquant (allow_failure: true)


if __name__ == "__main__":
    sys.exit(run_docs_check())