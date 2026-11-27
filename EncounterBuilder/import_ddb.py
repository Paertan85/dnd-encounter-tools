#!/usr/bin/env python3
"""Convert stat blocks copied from D&D Beyond monster pages (2024 layout, innerText lines) to monsters.json entries.
Usage: python import_ddb.py raw.json monsters.json out_parsed.json "Source name"
raw.json = {href: [lines...]} as saved from the browser. Only new ids are written; existing entries are never touched."""
import json, re, sys, collections
raw_path, lib_path, out_path, source = sys.argv[1:5]
raw = json.load(open(raw_path, encoding='utf-8'))
lib = json.load(open(lib_path, encoding='utf-8'))
MINUS = '−'
XP = {'0': 10, '1/8': 25, '1/4': 50, '1/2': 100, '1': 200, '2': 450, '3': 700, '4': 1100, '5': 1800, '6': 2300, '7': 2900, '8': 3900,
      '9': 5000, '10': 5900, '11': 7200, '12': 8400, '13': 10000, '14': 11500, '15': 13000, '16': 15000, '17': 18000, '18': 20000,
      '19': 22000, '20': 25000, '21': 33000, '22': 41000, '23': 50000, '24': 62000, '25': 75000, '26': 90000, '27': 105000, '28': 120000, '29': 135000, '30': 155000}
SECS = ['Traits', 'Actions', 'Bonus Actions', 'Reactions', 'Legendary Actions', 'Lair Actions']
ABIL = ['STR', 'DEX', 'CON', 'INT', 'WIS', 'CHA']
DLAB = ['Skills', 'Gear', 'Vulnerabilities', 'Resistances', 'Immunities', 'Senses', 'Languages', 'CR']
sgn = lambda n: f'+{n}' if n >= 0 else f'{MINUS}{-n}'
norm = lambda s: s.replace('’', "'").replace('‘', "'").replace(' ', ' ').strip()
slug = lambda n: re.sub(r'[^a-z0-9]+', '-', n.lower().replace("'", '')).strip('-')
ITEM = re.compile(r"^([A-Z][\w'\-/]*(?: [\w'\-/&,]+){0,7}(?: \([^)]*\))?)\. (?=\S)")


def convert(lines):
    L = [norm(l) for l in lines]
    name = L[0]
    typ, _, align = L[1].partition(', ')
    typ = re.sub(r'\s*\([^)]*\)', '', typ)
    i = 2
    flags = []
    assert L[i] == 'AC'; ac = int(L[i + 1]); i += 2
    assert L[i] == 'Initiative'; init = re.match(r'([+\-−]\d+)', L[i + 1]).group(1).replace('-', MINUS); i += 2
    assert L[i] == 'HP'; hp = int(L[i + 1]); i += 2
    dice = None
    if L[i].startswith('('):
        dice = re.sub(r'\s*([+\-−])\s*', r'\1', L[i].strip('()')); i += 1
    assert L[i] == 'Speed'; speed = L[i + 1]; i += 2
    while L[i].startswith(','):
        speed += L[i]; i += 1
    # ability table
    ab = {}; sv = {}
    while L[i] in ('Mod', 'Save'):
        i += 1
    while L[i] in ABIL or L[i] in ('Mod', 'Save'):
        if L[i] in ('Mod', 'Save'):
            i += 1; continue
        a = L[i]; score = int(L[i + 1]); mod = int(L[i + 2].replace(MINUS, '-')); save = int(L[i + 3].replace(MINUS, '-'))
        ab[a] = (score, mod); sv[a] = save; i += 4
    assert len(ab) == 6, (name, ab)
    abilities = ', '.join(f'{a} {ab[a][0]} ({sgn(ab[a][1])})' for a in ABIL)
    for a in ABIL:
        if ab[a][1] != (ab[a][0] - 10) // 2:
            flags.append('mod-mismatch:' + a)
    # labelled details
    details = []; langs = ''; cr = xp = None
    saves = [f'{a} {sgn(sv[a])}' for a in ABIL if sv[a] != ab[a][1]]
    if saves:
        details.append(['Saves', ', '.join(saves)])
    while i < len(L) and L[i] in DLAB:
        lab = L[i]; val = L[i + 1]; i += 2
        if lab == 'Languages':
            langs = val
        elif lab == 'CR':
            m = re.match(r'(\S+) \(XP ([\d,]+)', val)
            cr = m.group(1); xp = int(m.group(2).replace(',', ''))
            if XP.get(cr) != xp:
                flags.append(f'xp-table:{XP.get(cr)}')
        else:
            details.append([lab, val])
    # passive perception check
    skl = next((v for k, v in details if k == 'Skills'), '')
    mp = re.search(r'Perception ([+\-−]\d+)', skl)
    pp = 10 + (int(mp.group(1).replace(MINUS, '-')) if mp else ab['WIS'][1])
    sen = next((d for d in details if d[0] == 'Senses'), None)
    if sen:
        m = re.search(r'Passive Perception (\d+)', sen[1])
        if not m or int(m.group(1)) != pp:
            flags.append(f'pp:{m.group(1) if m else None}!={pp}')
    # sections
    sections = []; cur = None; sec = None
    while i < len(L):
        ln = L[i]; i += 1
        if ln in SECS:
            sec = {'h': ln, 'items': []}; sections.append(sec); cur = None; continue
        if sec is None:
            flags.append('pre-section:' + ln[:30]); continue
        m = re.match(r'^Legendary Action Uses: (\d+(?: \([^)]*\))?)\.\s*', ln)
        if m and sec['h'] == 'Legendary Actions':
            cur = ['Legendary Action Uses', m.group(1) + ". Immediately after another creature's turn, can expend a use to take one of these actions; regains all uses at the start of its turn."]
            sec['items'].append(cur); cur = None; continue
        m = ITEM.match(ln)
        if m and not re.match(r'^(At Will|\d/Day)', ln):
            nm = re.sub(r'Recharge (\d)\s*[-–—]\s*(\d)', r'Recharge \1–\2', m.group(1))
            cur = [nm, ln[m.end():]]; sec['items'].append(cur)
        elif cur:
            sep = '; ' if re.match(r'^(1/Day Each|2/Day Each|3/Day Each|\d/Day)', ln) and not cur[1].rstrip().endswith(':') else ' '
            cur[1] = cur[1].rstrip() + sep + ln
        else:
            flags.append('orphan:' + ln[:30])
    for s in sections:
        for it in s['items']:
            it[1] = re.sub(r'\bHit: ', '', it[1])
            it[1] = re.sub(r'(?<=[A-Za-z\)])\s*(?=\d/Day(?: Each)?:)', '; ', it[1])
    sections = [s for s in sections if s['items']]
    # tracker
    dcs = collections.Counter(int(x) for s in sections if s['h'] == 'Actions' for n_, t_ in s['items'] for x in re.findall(r'DC (\d+)', t_))
    dc = max(dcs, key=lambda d: (dcs[d], d)) if dcs else None
    notes = []
    for s in sections:
        if s['h'] == 'Actions':
            for n_, t_ in s['items']:
                mm = re.search(r'Recharge (\d)', n_)
                if mm:
                    base = n_.split(' (')[0]
                    notes.append(base + ' ' + mm.group(1) + '-6')
    for s in sections:
        if s['h'] == 'Traits':
            for n_, t_ in s['items']:
                if n_.startswith('Legendary Resistance'):
                    mm = re.search(r'\((\d)/Day', n_); notes.append('LegRes ' + (mm.group(1) if mm else '3') + '/day')
    if any(s['h'] == 'Legendary Actions' for s in sections): notes.append('Legendary')
    notes.append(f'Init {init}')
    # HP arithmetic check
    if dice:
        m = re.match(r'(\d+)d(\d+)([+\-−]\d+)?$', dice)
        if m:
            n_, d_ = int(m.group(1)), int(m.group(2)); b_ = int(m.group(3).replace(MINUS, '-')) if m.group(3) else 0
            if int(n_ * (d_ + 1) / 2) + b_ != hp:
                flags.append(f'hp:{n_}d{d_}{b_:+d}!={hp}')
    entry = {'name': name, 'type': typ, 'cr': cr, 'xp': xp, 'ac': str(ac), 'hp': f'{hp} ({dice})' if dice else str(hp), 'speed': speed,
             'init': init, 'abilities': abilities, 'details': details, 'sections': sections,
             'tracker': {'ac': ac, 'dc': dc, 'hp': hp, 'note': ', '.join(notes)},
             'alignment': align.lower(), 'languages': langs, 'source': source}
    return entry, flags


out = collections.OrderedDict(); report = {}
for href, lines in raw.items():
    try:
        e, fl = convert(lines)
    except Exception as ex:  # noqa
        print('FAILED', href, repr(ex)); continue
    k = slug(e['name'])
    if k in lib:
        print('exists, skipped:', k); continue
    out[k] = e; report[k] = fl
json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(out), 'converted;', 'flags:', {k: v for k, v in report.items() if v})
