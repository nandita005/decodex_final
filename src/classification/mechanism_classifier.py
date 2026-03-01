def classify_clients(
    risk,
    cycle_nodes,
    reciprocity_scores=None,
    sync_scores=None,
    infra_flags=None
):

    labels = {}

    reciprocity_scores = reciprocity_scores or {}
    sync_scores = sync_scores or {}
    infra_flags = infra_flags or {}

    for client, r in risk.items():

        # default
        reason = "No strong structural evidence"

        if client in cycle_nodes and r > 0.5:
            reason = "Strong loop + high risk"
            label = "Circular Trading"

        elif r > 0.65:
            reason = "High risk score + volume behaviour"
            label = "Pump & Dump Coordination"

        elif r < 0.05:
            reason = "Low structural evidence (possible false positive)"
            label = "Insufficient Evidence"

        else:
            label = "Insufficient Evidence"

        labels[client] = label

        # 🔥 THIS PRINTS REASONING IN TERMINAL
        print(client, "→", label, "| Reason:", reason)

    return labels