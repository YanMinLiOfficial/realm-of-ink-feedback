"""Merge exactly the 10 Realm of Ink windows used by the benchmark."""
from pathlib import Path
import json
import re

from collect import save

VERSIONS = ['1.01', '1.02', '1.03', '1.04', '1.05', '1.06', '1.07', '1.1', '1.11', '1.12', '1.13']


def merge(folder):
    reviews, patches = [], []
    seen = set()
    paths = sorted((folder / 'schinese').glob('[0-9]*-[0-9]*'))
    if len(paths) != len(VERSIONS) - 1:
        raise ValueError('Expected ten complete windows. Check the collection date and data directory.')
    for i, path in enumerate(paths):
        start, end = map(int, path.name.split('-'))
        data = json.loads((path / 'reviews.json').read_text(encoding='utf-8'))
        evaluation = json.loads((path / 'evaluation.json').read_text(encoding='utf-8'))
        patch = evaluation['next_patch']
        if start >= end or patch['date'] != end or (i and start != patches[-1]['cutoff']):
            raise ValueError(f'Non-contiguous or invalid timestamps in {path.name}')
        for title, version in zip([evaluation['previous_title'], patch['title']], VERSIONS[i:i+2]):
            if not re.search(r'Version\s+' + re.escape(version) + r'\s', title, re.I):
                raise ValueError(f'Unexpected version in {title!r}')
        valid = []
        for row in data['reviews']:
            if not row['text'].strip():
                continue
            if (row['id'] in seen or row['language'] != 'schinese' or
                    not start <= row['created'] <= row['updated'] < end):
                raise ValueError(f'Duplicate, language or time mismatch in {path.name}')
            seen.add(row['id'])
            valid.append(row)
        reviews.append(dict(start_version=VERSIONS[i], start=start, cutoff=end, reviews=valid))
        patches.append(dict(start_version=VERSIONS[i], cutoff=end, next_patch=patch))
    return reviews, patches


if __name__ == '__main__':
    folder = Path(__file__).resolve().parent / 'data' / '2597080'
    reviews, patches = merge(folder)
    save(folder / 'reviews_by_window.json', reviews)
    save(folder / 'patches_by_window.json', patches)
    print(len(reviews), 'windows,', sum(len(w['reviews']) for w in reviews), 'reviews')
