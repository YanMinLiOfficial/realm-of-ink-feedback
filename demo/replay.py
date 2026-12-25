"""Recompute test metrics without review text, third-party packages, or API calls."""
import json
import math
from pathlib import Path

def replay(windows, method):
    hits = specific = slots = 0
    quality = []
    for w in windows:
        patch, order = set(w['patch']), w['order'][method]
        if len(order) != len(set(order)) or set(order) != set(w['order']['frequency']):
            raise ValueError('Methods must rank the same unique candidates')
        top = order[:10]
        slots += len(top)
        hits += len(patch.intersection(top))
        specific += len(set(w['specific']).intersection(top))
        ideal_hits = min(len(patch.intersection(order)), 10)
        if ideal_hits:
            gains = [1 / math.log2(i+2) for i in range(10)]
            quality.append(sum(gains[i] for i,t in enumerate(top) if t in patch)
                           / sum(gains[:ideal_hits]))
    return hits, specific, slots, sum(quality)/len(quality) if quality else None


if __name__ == '__main__':
    data = json.loads(Path(__file__).with_name('snapshot.json').read_text())
    print('method       topic  specific  slots  NDCG@10')
    for method in ['frequency','qwen','pairwise']:
        h, s, n, ndcg = replay(data[6:], method)
        print(f'{method:12} {h:5} {s:9} {n:6} {ndcg:8.3f}')
