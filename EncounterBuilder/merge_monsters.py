#!/usr/bin/env python3
"""Add new monster entries to a monsters.json library.
Usage: python merge_monsters.py monsters.json out.json new1.json [new2.json ...]
The new files are entries in the monsters.json format, e.g. from import_ddb.py or import_srd.py.
Existing entries are never changed; only new ids are added. Put stat blocks from books you own in
your private library (..\\..\\Statblocks Files\\monsters.json), not in the SRD monsters.json of this repo."""
import json, re, sys

lib_path, out_path, *new_paths = sys.argv[1:]
with open(lib_path, encoding='utf-8') as f:
    lib = json.load(f)
added = []
for path in new_paths:
    with open(path, encoding='utf-8') as f:
        for k, e in json.load(f).items():
            if k == '_info' or k in lib or not isinstance(e, dict):
                continue
            for s in e.get('sections', []):
                for it in s['items']:
                    it[1] = re.sub(r'\s+', ' ', it[1]).strip()
            lib[k] = e
            added.append(k)
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump(lib, f, ensure_ascii=False, indent=1)
print(len(added), 'added;', len(lib) - ('_info' in lib), 'monsters total')
