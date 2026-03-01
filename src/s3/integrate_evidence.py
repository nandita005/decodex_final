import json

def integrate_evidence():

    with open("outputs/evidence_logs/evidence_s1.json") as f:
        s1 = json.load(f)

    with open("outputs/evidence_logs/evidence.json") as f:
        s2 = json.load(f)

    combined = {}

    for c in s1:
        s1_score = s1[c]["network_score"]
        s2_score = s2.get(c, {}).get("network_score", 0)

        combined[c] = {
            "stage1_score": s1_score,
            "stage2_score": s2_score,
            "label": s2.get(c, {}).get("label", "Insufficient Evidence"),
            "stability": abs(s1_score - s2_score)
        }

    with open("outputs/stage3_combined.json", "w") as f:
        json.dump(combined, f, indent=2)

    return combined