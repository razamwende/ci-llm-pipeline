import os
import sys
import json
from common import llm_call, get_mr_diff, get_mr_info, save_report, post_mr_comment, parse_llm_json


SYSTEM_REVIEW = """Tu es un expert en code review Python et Java.
Analyse le diff fourni et identifie les problèmes concrets.
Réponds UNIQUEMENT en JSON valide avec cette structure exacte :
{
  "score": <entier 0-10>,
  "summary": "<résumé en 1 phrase>",
  "issues": [
    {
      "severity": "critical|error|warning|info",
      "file": "<nom du fichier>",
      "line": <numéro de ligne ou null>,
      "category": "security|performance|bug|style|maintainability",
      "message": "<description du problème>",
      "suggestion": "<correction proposée>"
    }
  ],
  "positives": ["<point positif 1>", "<point positif 2>"]
}"""


def run_review() -> int:
    """Exécute la revue de code et retourne 0 (OK) ou 1 (bloquant)."""
    print("🔍 Démarrage de la revue de code AI...")
    
    # Récupérer le diff
    try:
        diff = get_mr_diff()
    except Exception as e:
        print(f"⚠️ Impossible de récupérer le diff GitLab: {e}")
        print("💬 Mode dégradé : lecture du diff local via git")
        import subprocess
        result = subprocess.run(
            ["git", "diff", "HEAD~1", "--", "*.py", "*.java"],
            capture_output=True, text=True
        )
        diff = result.stdout[:15000]
    
    if not diff.strip():
        print("ℹ️ Aucun diff Python/Java trouvé. Revue ignorée.")
        save_report("code_review", {"score": 10, "issues": [], "summary": "Aucun changement à analyser"}, "# Code Review\n\nAucun changement à analyser.")
        return 0
    
    # Appel LLM
    try:
        mr_info = get_mr_info()
        context = f"Titre MR : {mr_info['title']}\nBranche : {mr_info['source_branch']} → {mr_info['target_branch']}"
    except Exception:
        context = "Contexte MR non disponible"
    
    prompt = f"""Analyse ce diff de code pour une Merge Request.

{context}

Diff :
{diff}
Réponds en JSON uniquement."""
    
    raw = llm_call(prompt, SYSTEM_REVIEW)
    
    # Parser le JSON
    try:
        data = parse_llm_json(raw)
    except json.JSONDecodeError as e:
        print(f"❌ Erreur parsing JSON: {e}")
        data = {"score": 5, "summary": "Erreur de parsing", "issues": [], "positives": []}
    
    score = data.get("score", 5)
    issues = data.get("issues", [])
    criticals = [i for i in issues if i.get("severity") == "critical"]
    errors = [i for i in issues if i.get("severity") == "error"]
    
    # Générer le rapport Markdown
    md_lines = ["# 🔍 AI Code Review\n"]
    md_lines.append(f"**Score** : {score}/10 | **Problèmes critiques** : {len(criticals)} | **Erreurs** : {len(errors)}\n")
    md_lines.append(f"**Résumé** : {data.get('summary', '')}\n")
    
    if issues:
        md_lines.append("\n## Problèmes détectés\n")
        severity_order = {"critical": 0, "error": 1, "warning": 2, "info": 3}
        for issue in sorted(issues, key=lambda x: severity_order.get(x.get("severity"), 4)):
            sev = issue.get("severity", "info").upper()
            emoji = {"CRITICAL": "🔴", "ERROR": "🟠", "WARNING": "🟡", "INFO": "🔵"}.get(sev, "⚪")
            md_lines.append(f"### {emoji} [{sev}] {issue.get('file', '?')}:{issue.get('line', '?')}")
            md_lines.append(f"**Catégorie** : `{issue.get('category', '?')}`\n")
            md_lines.append(f"{issue.get('message', '')}\n")
            if issue.get('suggestion'):
                md_lines.append(f"> 💡 **Suggestion** : {issue['suggestion']}\n")
    
    if data.get('positives'):
        md_lines.append("\n## Points positifs\n")
        for pos in data['positives']:
            md_lines.append(f"- ✅ {pos}")
    
    markdown = "\n".join(md_lines)
    save_report("code_review", data, markdown)
    
    # Poster le commentaire sur la MR
    try:
        post_mr_comment(f"## 🤖 AI Code Review\n\n{data.get('summary', '')}\n\nScore : **{score}/10** | Critiques : {len(criticals)} | Erreurs : {len(errors)}\n\n[Voir le rapport complet dans les artefacts CI]")
    except Exception as e:
        print(f"⚠️ Impossible de poster le commentaire: {e}")
    
    # Retourner 1 si le score est sous le seuil
    threshold = int(os.getenv("REVIEW_SCORE_THRESHOLD", "6"))
    if score < threshold:
        print(f"❌ Score {score}/10 inférieur au seuil {threshold}/10. La MR est bloquée.")
        return 1
    
    print(f"✅ Score {score}/10 acceptable. Revue terminée.")
    return 0


if __name__ == "__main__":
    sys.exit(run_review())