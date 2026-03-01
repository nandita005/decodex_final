def compute_client_risk(signals):

    risk = {}

    for client, s in signals.items():
        risk[client] = s["network_score"]

    return risk


def compute_member_risk(G_member, client_risk):

    member_risk = {}

    for m, c in G_member.edges():
        member_risk[m] = member_risk.get(m, 0) + client_risk.get(c, 0)

    return member_risk