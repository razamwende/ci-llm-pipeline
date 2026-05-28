# scripts/ai_risk_assessment.py
import os
import sys
import json
from common import llm_call, get_mr_diff, get_mr_info, save_report, post_mr_comment, parse_llm_json


SYSTEM_RISK = """Tu es un expert en sécurité et analyse de risque pour du code en production.
Analyse le diff et évalue les risques de déploiement.
Réponds UNIQUEMENT en JSON valide :
{
  "risk_level": "low|medium|high|critical",
  "risk_score": <entier 0-100>,
  "deployment_recommendation": "deploy|review_required|block",
  "risks": [
    {
      "category": "security|data_loss|performance|availability|regression",
      "severity": "low|medium|high|critical",
      "description": "<description du risque>",
      "mitigation": "<mesure d'atténuation proposée>"
    }
  ],
  "requires_db_migration": <bool>,
  "requires_config_change": <bool>,
  "breaking_changes": <bool>,
  "rollback_plan": "<plan de rollback en 1-2 phrases>"
}"""


RISK_EMOJIS = {
    "low": "🟢",
    "medium": "🟡",
    "high": "🟠",
    "critical": "🔴",
}


def run_risk_assessment() -> int:
    print("⚠️ Démarrage de l'analyse de risque AI...")
    
    try:
        diff = get_mr_diff()
        mr_info = get_mr_info()
    except Exception as e:
        print(f"⚠️ Mode dégradé : {e}")
        import subprocess
        result = subprocess.run(["git", "diff", "HEAD~1"], capture_output=True, text=True)
        diff = result.stdout[:15000]
        mr_info = {"title": "Local diff", "description": "", "source_branch": "feature", "target_branch": "main"}
    
    if not diff.strip():
        print("ℹ️ Aucun diff trouvé.")
        data = {"risk_level": "low", "risk_score": 0, "risks": [], "deployment_recommendation": "deploy"}
        save_report("risk_assessment", data, "# Risk Assessment\n\nAucun changement.")
        return 0
    
    prompt = f"""Analyse les risques de ce diff pour un déploiement en production.

Titre MR : {mr_info['title']}
Description : {mr_info.get('description', '')[:500]}
Branche : {mr_info['source_branch']} → {mr_info['target_branch']}

Diff :
{diff}
Réponds en JSON uniquement."""
    
    raw = llm_call(prompt, SYSTEM_RISK)
    
    try:
        data = parse_llm_json(raw)
    except json.JSONDecodeError:
        data = {"risk_level": "medium", "risk_score": 50, "risks": [], "deployment_recommendation": "review_required"}
    
    risk_level = data.get("risk_level", "medium")
    risk_score = data.get("risk_score", 50)
    recommendation = data.get("deployment_recommendation", "review_required")
    emoji = RISK_EMOJIS.get(risk_level, "⚪")
    
    # Markdown
    md = [f"# {emoji} AI Risk Assessment\n"]
    md.append(f"**Niveau de risque** : {risk_level.upper()} ({risk_score}/100)")
    md.append(f"**Recommandation** : `{recommendation}`\n")
    
    flags = []
    if data.get("requires_db_migration"):
        flags.append("🗄️ Migration DB requise")
    if data.get("requires_config_change"):
        flags.append("⚙️ Changement de configuration")
    if data.get("breaking_changes"):
        flags.append("🚨 Breaking changes")
    
    if flags:
        md.append("\n**Attention** : " + " | ".join(flags))
    
    if data.get("risks"):
        md.append("\n## Risques identifiés\n")
        for risk in data["risks"]:
            sev_emoji = RISK_EMOJIS.get(risk.get("severity", "low"), "⚪")
            md.append(f"### {sev_emoji} {risk.get('category', '').upper()}")
            md.append(f"{risk.get('description', '')}")
            if risk.get('mitigation'):
                md.append(f"> 🛡️ **Atténuation** : {risk['mitigation']}\n")
    
    if data.get("rollback_plan"):
        md.append(f"\n## Plan de rollback\n{data['rollback_plan']}")
    
    markdown = "\n".join(md)
    save_report("risk_assessment", data, markdown)
    
    # Commenter la MR
    try:
        post_mr_comment(
            f"## {emoji} AI Risk Assessment\n\n"
            f"Niveau : **{risk_level.upper()}** ({risk_score}/100)\n"
            f"Recommandation : **{recommendation}**\n\n"
            + (" | ".join(flags) + "\n" if flags else "") +
            "\n[Voir le rapport détaillé dans les artefacts CI]"
        )
    except Exception as e:
        print(f"⚠️ Commentaire MR impossible: {e}")
    
    # Bloquer si le niveau de risque atteint ou dépasse le seuil configuré
    severity_order = ["low", "medium", "high", "critical"]
    block_threshold = os.getenv("RISK_LEVEL_BLOCK", "high")
    threshold_idx = severity_order.index(block_threshold) if block_threshold in severity_order else severity_order.index("high")
    risk_idx = severity_order.index(risk_level) if risk_level in severity_order else 0

    if risk_idx >= threshold_idx:
        print(f"❌ Risque {risk_level} atteint le seuil de blocage ({block_threshold}).")
        return 1
    
    print(f"✅ Analyse terminée. Risque : {risk_level}.")
    return 0


if __name__ == "__main__":
    sys.exit(run_risk_assessment())