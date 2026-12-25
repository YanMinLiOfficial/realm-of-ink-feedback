"""Export aggregate topic IDs and counts only. Run after a verified original snapshot."""
from pathlib import Path
import json
from collections import Counter
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from windows import VERSIONS


def read(file):
    return json.loads(file.read_text(encoding='utf-8'))


def export(data, run):
    rankings = read(run / 'frozen.json')['orders']
    truth = read(run / 'scores.json')['truth']
    cases = read(run / 'audit.json')['audit']
    reviews = read(data / 'reviews_by_window.json')
    counts = Counter(x['window'] for x in read(run / 'issues.json'))
    summary = []
    for i, win in enumerate(reviews):
        row = dict(start=VERSIONS[i], end=VERSIONS[i+1],
                   reviews=len(win['reviews']), mentions=counts[i])
        if i >= 6:
            row['patch'] = sorted(map(int, truth[i]))
            row['order'] = {m:list(map(int, rankings[i][m]))
                            for m in ['frequency', 'qwen', 'pairwise']}
            row['specific'] = [int(k) for k in row['patch']
                               if cases.get(f'{i}/{k}', [False])[0]]
        summary.append(row)
    return summary


if __name__ == '__main__':
    print(json.dumps(export(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False, indent=2))
