"""Independent check of helix.py: labelled-track forward-backward DP.

Different state (last block of track A, last of track B) and different edge
accounting (forward x backward path counts instead of bitmask union/intersection).
Must reproduce minimum misses, tied assignments and forced links.
"""
from common import *
from collections import defaultdict

def check(H, k=11.1, lower=299, upper=1501):
    C = e[H].tolist(); V = (t[H] - k * e[H]).tolist(); N = len(H)

    def step(state, j):
        # Yields (new_state, link_or_None, cost) for placing event j.
        a, b = state
        for side in (0, 1):
            prev = (a, b)[side]
            if prev >= 0 and C[j] <= C[prev]:
                continue
            bad = 0 if prev < 0 else int(not lower <= V[j] - V[prev] <= upper)
            yield ((j, b) if side == 0 else (a, j)), (prev, j) if prev >= 0 else None, bad

    def merge(table, key, cost, ways):
        c, w = table.get(key, (None, 0))
        if c is None or cost < c: table[key] = (cost, ways)
        elif cost == c: table[key] = (c, w + ways)

    fwd = [{(-1, -1): (0, 1)}]
    for j in range(N):
        nxt = {}
        for s, (c, w) in fwd[-1].items():
            for ns, _, bad in step(s, j):
                merge(nxt, ns, c + bad, w)
        fwd.append(nxt)
    final = {s: v for s, v in fwd[-1].items() if s[0] >= 0 and s[1] >= 0}
    best = min(c for c, _ in final.values())
    ways = sum(w for c, w in final.values() if c == best)
    # Backward: bwd[j][s] = min cost and count to finish from state s before event j.
    bwd = [None] * (N + 1)
    bwd[N] = {s: (0, 1) for s in final}
    for j in range(N - 1, -1, -1):
        cur = {}
        for s in fwd[j]:
            for ns, _, bad in step(s, j):
                if ns in bwd[j + 1]:
                    c, w = bwd[j + 1][ns]
                    merge(cur, s, c + bad, w)
        bwd[j] = cur
    assert bwd[0][(-1, -1)] == (best, ways)
    use = defaultdict(int)
    for j in range(N):
        for s, (c, w) in fwd[j].items():
            for ns, link, bad in step(s, j):
                if link and ns in bwd[j + 1]:
                    c2, w2 = bwd[j + 1][ns]
                    if c + bad + c2 == best:
                        use[link] += w * w2
    # Labelled tracks double-count each unordered pair.
    assert ways % 2 == 0
    forced = {l for l, n in use.items() if n == ways}
    return best, ways // 2, use, forced

if __name__ == '__main__':
    ix = h[L & (h >= 1400) & (h <= 1916)]
    best, ways, use, forced = check(ix)
    ref = pd.read_csv(out / 'helix_links.csv')
    pos = {int(x): i for i, x in enumerate(ix)}
    mine = {(int(ix[a]), int(ix[b])) for a, b in use}
    mine_forced = {(int(ix[a]), int(ix[b])) for a, b in forced}
    theirs = set(zip(ref['from'], ref['to']))
    theirs_forced = set(zip(ref['from'][ref.forced], ref['to'][ref.forced]))
    print('events', len(ix), 'min misses', best, 'tied assignments', ways,
          'links used', len(mine), 'forced', len(mine_forced))
    assert (best, ways) == (2, 2**30), (best, ways)
    assert mine == theirs and mine_forced == theirs_forced
    for kk, exp in [(0, 28), (12, 4)]:
        assert check(ix, k=kk)[0] == exp, kk
    print('helix.py reproduced: same minimum, count, link union and forced links; k=0 -> 28, k=12 -> 4')
