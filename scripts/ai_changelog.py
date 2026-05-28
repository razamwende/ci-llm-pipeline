import os
import sys
import subprocess
from datetime import date
from common import llm_call, save_report
from pathlib import Path


SYSTEM_CHANGELOG = """Tu es un expert en documentation de logiciel.
Génère une entrée CHANGELOG.md au format Keep a Changelog.
Ajoute les commits sous les catégories Added, Changed, Fixed, Removed, Security.
Sois orienté utilisateur, pas technique. Génère UNIQUEMENT le nouveau bloc de version."""


def get_last_tag() -> str:
    """Récupère le dernier tag git."""
    result = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0"],
        capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def get_commits_since_tag(tag: str) -> str:
    """Récupère les commits depuis le dernier tag."""
    if tag:
        range_spec = f"{tag}..HEAD"
    else:
        range_spec = "HEAD~20"  # Fallback : 20 derniers commits
    
    result = subprocess.run(
        ["git", "log", range_spec,
         "--pretty=format:%h | %s | %an",
         "--no-merges", "--max-count=50"],
        capture_output=True, text=True
    )
    return result.stdout.strip()


def run_changelog() -> int:
    print("📋 Génération du changelog AI...")
    
    last_tag = get_last_tag()
    commits = get_commits_since_tag(last_tag)
    
    if not commits:
        print("ℹ️ Aucun nouveau commit depuis le dernier tag.")
        return 0
    
    # Déterminer le numéro de version
    ci_commit_tag = os.getenv("CI_COMMIT_TAG", "")
    version = ci_commit_tag or "Unreleased"
    today = date.today().isoformat()
    
    prompt = f"""Génère une entrée de changelog pour la version {version} ({today}).

Dernier tag : {last_tag or '(aucun)'}

Commits à inclure :
{commits}

Génère uniquement le bloc ## [{version}] - {today} avec les sous-sections."""
    
    new_entry = llm_call(prompt, SYSTEM_CHANGELOG)
    
    # Mettre à jour CHANGELOG.md
    changelog_path = Path("CHANGELOG.md")
    if changelog_path.exists():
        existing = changelog_path.read_text()
        # Insérer après le titre
        if "# Changelog" in existing:
            updated = existing.replace(
                "# Changelog\n",
                f"# Changelog\n\n{new_entry}\n"
            )
        else:
            updated = f"# Changelog\n\n{new_entry}\n\n{existing}"
    else:
        updated = f"# Changelog\n\n{new_entry}\n"
    
    changelog_path.write_text(updated)
    print(f"✅ CHANGELOG.md mis à jour pour la version {version}")
    
    save_report("changelog", {"version": version, "commits_count": len(commits.splitlines())}, new_entry)
    return 0


if __name__ == "__main__":
    sys.exit(run_changelog())