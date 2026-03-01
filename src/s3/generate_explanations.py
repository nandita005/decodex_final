import json

def generate_explanations(escalated):

    report = {}

    for c, score in escalated:

        # ----- Dynamic classification + confidence + reason -----
        if score > 0.75:
            conf = "HIGH"
            cls = "High Risk"
            reason = "Strong structural coordination with stable cross-stage evidence."
            regulatory_rationale = (
                "Escalation recommended due to persistent structural manipulation signals "
                "with high evidence stability across stages."
            )

        elif score > 0.5:
            conf = "MEDIUM"
            cls = "Medium Risk"
            reason = "Moderate structural signals with partial stability across stages."
            regulatory_rationale = (
                "Entity shows moderate coordinated behaviour; monitored under proportional "
                "enforcement strategy."
            )

        else:
            conf = "LOW"
            cls = "Low Risk"
            reason = "Weak structural coordination; limited evidence stability."
            regulatory_rationale = (
                "Not prioritized for escalation due to weaker structural evidence and "
                "lower enforcement confidence."
            )

        # ----- Explainable report output -----
        report[c] = {
            "classification": cls,
            "evidence_type": [
                "loop persistence",
                "reciprocity",
                "stability check"
            ],
            "reason": reason,
            "regulatory_rationale": regulatory_rationale,
            "confidence": conf,
            "final_score": round(score, 4)
        }

    # ----- Save output -----
    with open("outputs/final_enforcement_report.json", "w") as f:
        json.dump(report, f, indent=2)

    return report