import json
from pathlib import Path
import re
import unittest

from demo.replay import replay
from windows import VERSIONS

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / 'demo/snapshot.json').read_text())


class SnapshotTests(unittest.TestCase):
    def test_snapshot_matches_page(self):
        html = (ROOT / 'demo/index.html').read_text()
        snapshot = re.search(r'<script id="snapshot" type="application/json">(.*?)</script>', html, re.S)
        self.assertEqual(DATA, json.loads(snapshot[1]))

    def test_windows(self):
        self.assertEqual([row['start'] for row in DATA] + [DATA[-1]['end']], VERSIONS)
        self.assertEqual([row['end'] for row in DATA], VERSIONS[1:])
        self.assertEqual(sum(row['reviews'] for row in DATA), 1613)
        self.assertEqual(sum(row['mentions'] for row in DATA), 646)
        self.assertEqual(sum(row['reviews'] for row in DATA[6:]), 681)

    def test_top_ten(self):
        expected = {'frequency': (5, 2, 0.401), 'qwen': (7, 2, 0.474), 'pairwise': (4, 1, 0.468)}
        for method, (h, s, q) in expected.items():
            hits, specific, slots, metric = replay(DATA[6:], method)
            self.assertEqual((hits, specific, slots, round(metric, 3)), (h, s, 32, q))
            self.assertIsNone(replay([DATA[8]], method)[-1])

    def test_case_union(self):
        union = set()
        for idx, row in enumerate(DATA[6:], 6):
            self.assertLessEqual(set(row['specific']),set(row['patch']))
            for topics in row['order'].values():
                for topic in set(topics[:10]) & set(row['patch']):
                    union.add((idx, topic))
        self.assertEqual(union, {(6,1),(6,9),(6,11),(6,22),(7,7),(9,2),(9,8),(9,13)})
