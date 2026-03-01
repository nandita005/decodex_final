def detect_cycles(G):

    cycle_nodes = {
        n for n in G.nodes()
        if G.in_degree(n) > 0 and G.out_degree(n) > 0
    }

    return cycle_nodes