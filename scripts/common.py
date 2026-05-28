import os
import json
import subprocess
from pathlib import Path
from anthropic import Anthropic


MODEL = os.getenv("AI_MODEL", "claude-haiku-4-5-20251001")
REPORTS_DIR = Path("reports")


def get_client() -> Anthropic:
    """Retourne un client Anthropic configuré."""
    return Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def llm_call(prompt: str, system: str, max_tokens: int = 2048) -> str:
    """Appel LLM générique avec gestion d'erreur."""
    client = get_client()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def get_mr_diff() -> str:
    """
    Récupère le diff de la Merge Request via l'API GitLab.
    
    Utilise les variables d'environnement injectées par GitLab CI :
    - CI_SERVER_URL, CI_PROJECT_ID, CI_MERGE_REQUEST_IID
    - GITLAB_TOKEN (variable manuelle dans CI/CD Settings)
    """
    import gitlab
    
    gl = gitlab.Gitlab(
        url=os.environ["CI_SERVER_URL"],
        private_token=os.environ["GITLAB_TOKEN"],
    )
    project = gl.projects.get(os.environ["CI_PROJECT_ID"])
    mr = project.mergerequests.get(os.environ["CI_MERGE_REQUEST_IID"])
    
    # Récupérer tous les diffs de fichiers
    diffs = mr.diffs.list()
    if not diffs:
        return ""
    
    full_diff = []
    for diff_version in diffs[:1]:  # Prendre la version la plus récente
        for change in diff_version.diffs:
            if change.get("diff"):
                full_diff.append(f"--- {change['old_path']}\n+++ {change['new_path']}")
                full_diff.append(change["diff"])
    
    return "\n".join(full_diff)[:15000]  # Limiter à 15 Ko


def get_mr_info() -> dict:
    """Récupère les métadonnées de la Merge Request."""
    import gitlab
    
    gl = gitlab.Gitlab(
        url=os.environ["CI_SERVER_URL"],
        private_token=os.environ["GITLAB_TOKEN"],
    )
    project = gl.projects.get(os.environ["CI_PROJECT_ID"])
    mr = project.mergerequests.get(os.environ["CI_MERGE_REQUEST_IID"])
    
    return {
        "title": mr.title,
        "description": mr.description or "",
        "author": mr.author["name"],
        "source_branch": mr.source_branch,
        "target_branch": mr.target_branch,
        "changes_count": mr.changes_count,
    }


def post_mr_comment(message: str) -> None:
    """Publie un commentaire sur la Merge Request."""
    import gitlab
    
    gl = gitlab.Gitlab(
        url=os.environ["CI_SERVER_URL"],
        private_token=os.environ["GITLAB_TOKEN"],
    )
    project = gl.projects.get(os.environ["CI_PROJECT_ID"])
    mr = project.mergerequests.get(os.environ["CI_MERGE_REQUEST_IID"])
    mr.notes.create({"body": message})


def parse_llm_json(raw: str) -> dict:
    """Parse la réponse LLM en JSON, en gérant les blocs ```json éventuels."""
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


def save_report(name: str, data: dict, markdown: str) -> None:
    """Sauvegarde un rapport JSON + Markdown dans reports/."""
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    (REPORTS_DIR / f"{name}.md").write_text(markdown)
    print(f"✅ Rapport sauvegardé : reports/{name}.json et reports/{name}.md")


def get_changed_python_files() -> list[str]:
    """
    Récupère la liste des fichiers Python modifiés dans la MR.
    Utilise git diff entre la branche source et target.
    """
    target = os.getenv("CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "main")
    result = subprocess.run(
        ["git", "diff", "--name-only", f"origin/{target}...", "--", "*.py"],
        capture_output=True, text=True
    )
    return [f for f in result.stdout.strip().splitlines() if f.endswith(".py")]