import json

def compute_composite_risk(data):

    risk = {}

    for c, v in data.items():

        network = v["stage2_score"]
        loop = 0.25 if "Circular" in v["label"] else 0.05
        sync = 0.2
        confidence = 1 - v["stability"]

        final = (
            0.4 * network +
            0.25 * loop +
            0.2 * sync +
            0.15 * confidence
        )

        risk[c] = final

    with open("outputs/final_risk.json", "w") as f:
        json.dump(risk, f, indent=2)

    return risk