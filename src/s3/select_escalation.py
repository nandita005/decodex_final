import json

MAX_ESCALATION = 12

def select_escalation(risk):

    sorted_clients = sorted(
        risk.items(),
        key=lambda x: x[1],
        reverse=True
    )

    escalated = sorted_clients[:MAX_ESCALATION]
    borderline = sorted_clients[12:20]

    with open("outputs/escalated.json", "w") as f:
        json.dump(escalated, f, indent=2)

    with open("outputs/borderline.json", "w") as f:
        json.dump(borderline, f, indent=2)

    return escalated