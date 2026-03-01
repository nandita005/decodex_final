import json, os

def generate_evidence(signals, labels, stage_name="s1"):

    os.makedirs("outputs/evidence_logs", exist_ok=True)

    evidence = {}

    for c, s in signals.items():

        score = s.get("network_score", 0)

        evidence[c] = {
            "label": labels.get(c, "Insufficient Evidence"),
            "network_score": score,
            "evidence_strength": round(score, 4)
        }

    # save with stage name
    filename = f"outputs/evidence_logs/evidence_{stage_name}.json"

    with open(filename, "w") as f:
        json.dump(evidence, f, indent=2)

    return evidence