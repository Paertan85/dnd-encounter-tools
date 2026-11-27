#!/usr/bin/env python3
"""Import SRD 5.2 (2024) monsters into the EncounterBuilder monsters.json format.

Usage:
    python import_srd.py SRD_DIR monsters.json out.json [--overwrite]

SRD_DIR is the Open5e folder data/v2/wizards-of-the-coast/srd-2024
(github.com/open5e/open5e-api) containing Creature.json, CreatureAction.json
and CreatureTrait.json. Existing entries in monsters.json are kept untouched
unless --overwrite is given. Imported entries carry "source": "SRD 5.2".
All text stays in English (statblocks are never translated).

This work includes material from the System Reference Document 5.2 (SRD 5.2)
by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd,
licensed under CC BY 4.0.
"""
import json, math, re, sys, os, collections

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OVERWRITE = '--overwrite' in sys.argv
srd_dir, in_path, out_path = args
load = lambda n: json.load(open(os.path.join(srd_dir, n + '.json'), encoding='utf-8'))
creatures, actions, traits = load('Creature'), load('CreatureAction'), load('CreatureTrait')
lib = json.load(open(in_path, encoding='utf-8')) if os.path.exists(in_path) else {}

XP = {0: 10, 0.125: 25, 0.25: 50, 0.5: 100, 1: 200, 2: 450, 3: 700, 4: 1100, 5: 1800, 6: 2300,
      7: 2900, 8: 3900, 9: 5000, 10: 5900, 11: 7200, 12: 8400, 13: 10000, 14: 11500,
      15: 13000, 16: 15000, 17: 18000, 18: 20000, 19: 22000, 20: 25000, 21: 33000,
      22: 41000, 23: 50000, 24: 62000, 25: 75000, 26: 90000, 27: 105000, 28: 120000,
      29: 135000, 30: 155000}
CR_STR = {0.125: '1/8', 0.25: '1/4', 0.5: '1/2'}
ABIL = [('STR', 'strength'), ('DEX', 'dexterity'), ('CON', 'constitution'),
        ('INT', 'intelligence'), ('WIS', 'wisdom'), ('CHA', 'charisma')]
MINUS = '−'


def sgn(n):
    return f'+{n}' if n >= 0 else f'{MINUS}{-n}'


def cap(s):
    return ', '.join(w.strip().capitalize() for w in s.split(',') if w.strip())


def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower().replace("'", '').replace('’', '')).strip('-')


def clean(t):
    t = t.replace('**', '').replace('\r', '')
    t = re.sub(r'(?<!\w)_([^_]+)_(?!\w)', r'\1', t)   # _Trigger:_ -> Trigger:
    t = re.sub(r'\n\s*\n\s*- ', '; ', t)     # "- " list after blank line -> "; "
    t = re.sub(r'\n\s*- ', '; ', t)
    t = re.sub(r'\s*\n\s*', ' ', t)
    # Open5e link artifacts: "Sphere [Area of Effect]|XPHB|Sphere" -> "Sphere"; "Cover|XPHB|Total Cover" -> "Total Cover"
    t = re.sub(r'\s*\[[^\]]*\]\|XPHB\|\w+', '', t)
    t = t.replace('Short Rest|XPHB|Short or Long Rest', 'Short or Long Rest').replace('Cover|XPHB|Total Cover', 'Total Cover')
    t = re.sub(r'\s+', ' ', t).strip()
    return t.replace(': ;', ':').replace(':;', ':').replace('; ;', ';')


by_parent_a, by_parent_t = collections.defaultdict(list), collections.defaultdict(list)
for a in actions:
    by_parent_a[a['fields']['parent']].append(a['fields'])
for t in traits:
    by_parent_t[t['fields']['parent']].append(t['fields'])

out, added, skipped = dict(lib), [], []
for c in creatures:
    f, pk = c['fields'], c['pk']
    cid = slug(f['name'])
    if cid in lib and not OVERWRITE:
        skipped.append(cid)
        continue
    cr = float(f['challenge_rating'])
    pb = 2 + max(math.ceil(max(cr, 1) / 4) - 1, 0)
    cr_s = CR_STR.get(cr, str(int(cr)))

    # speed
    sp = []
    if f.get('walk') or not any(f.get(k) for k in ('burrow', 'climb', 'fly', 'swim')):
        sp.append(f"{f.get('walk') or 0} ft.")
    for k in ('burrow', 'climb', 'fly', 'swim'):
        if f.get(k):
            sp.append(f"{k.capitalize()} {f[k]} ft." + (' (hover)' if k == 'fly' and f.get('hover') else ''))

    mods = {k: (f[f'ability_score_{n}'] - 10) // 2 for k, n in ABIL}
    abilities = ', '.join(f"{k} {f[f'ability_score_{n}']} ({sgn(mods[k])})" for k, n in ABIL)

    details = []
    saves = [f"{k} {sgn(f[f'saving_throw_{n}'])}" for k, n in ABIL
             if f.get(f'saving_throw_{n}') is not None and f[f'saving_throw_{n}'] != mods[k]]
    if saves:
        details.append(['Saves', ', '.join(saves)])
    skills = [f"{k[12:].replace('_', ' ').title()} {sgn(v)}" for k, v in f.items()
              if k.startswith('skill_bonus_') and v is not None]
    if skills:
        details.append(['Skills', ', '.join(sorted(skills))])
    if f.get('damage_vulnerabilities_display'):
        details.append(['Vulnerabilities', cap(f['damage_vulnerabilities_display'])])
    res = cap(f.get('damage_resistances_display') or '')
    if f.get('nonmagical_attack_resistance'):
        res = (res + '; ' if res else '') + 'Bludgeoning, Piercing, Slashing (nonmagical)'
    if res:
        details.append(['Resistances', res])
    imm = cap(f.get('damage_immunities_display') or '')
    if f.get('nonmagical_attack_immunity'):
        imm = (imm + '; ' if imm else '') + 'Bludgeoning, Piercing, Slashing (nonmagical)'
    cimm = cap(f.get('condition_immunities_display') or '')
    imm = '; '.join(x for x in (imm, cimm) if x)
    if imm:
        details.append(['Immunities', imm])
    senses = [f"{lab} {f[k]} ft." for lab, k in (('Blindsight', 'blindsight_range'),
              ('Darkvision', 'darkvision_range'), ('Tremorsense', 'tremorsense_range'),
              ('Truesight', 'truesight_range')) if f.get(k)]
    senses.append(f"Passive Perception {f['passive_perception']}")
    details.append(['Senses', ', '.join(senses)])

    sections = []
    tr = [[t['name'], clean(t['desc'])] for t in by_parent_t[pk]]
    if tr:
        sections.append({'h': 'Traits', 'items': tr})
    groups = collections.OrderedDict((k, []) for k in ('ACTION', 'BONUS_ACTION', 'REACTION', 'LEGENDARY_ACTION'))
    for a in sorted(by_parent_a[pk], key=lambda a: a.get('order_in_statblock') or 0):
        name = a['name']
        ut, up = a.get('uses_type'), a.get('uses_param')
        if '(' not in name:
            if ut == 'RECHARGE_ON_ROLL' and up:
                name += f' (Recharge {up}–6)'
            elif ut == 'RECHARGE' and up:
                name += f' (Recharge {up}–6)'
            elif ut == 'RECHARGE':
                name += ' (Recharge after a Short or Long Rest)'
            elif ut == 'PER_DAY' and up:
                name += f' ({up}/Day)'
        cost = a.get('legendary_action_cost')
        if cost and cost > 1:
            name += f' (Costs {cost} Actions)'
        groups[a['action_type']].append([name, clean(a['desc'])])
    for key, h in (('ACTION', 'Actions'), ('BONUS_ACTION', 'Bonus Actions'),
                   ('REACTION', 'Reactions'), ('LEGENDARY_ACTION', 'Legendary Actions')):
        if groups[key]:
            items = groups[key]
            if key == 'LEGENDARY_ACTION':
                items = [['Legendary Action Uses', "3 (4 in Lair). Immediately after another creature's turn, "
                          "can expend a use to take one of these actions; regains all uses at the start of its turn."]] + items
            sections.append({'h': h, 'items': items})

    # tracker block
    dcs = collections.Counter(int(m) for a in by_parent_a[pk] if a['action_type'] == 'ACTION'
                              for m in re.findall(r'DC (\d+)', a['desc']))
    dc = max(dcs, key=lambda d: (dcs[d], d)) if dcs else None
    notes = []
    for a in by_parent_a[pk]:
        m = re.search(r'Recharge (\d)', a['name']) or (a.get('uses_type', '') or '').startswith('RECHARGE') and a.get('uses_param') and re.match(r'(\d)', str(a['uses_param']))
        if m and a['action_type'] == 'ACTION':
            n = m.group(1)
            notes.append(f"{re.sub(r' \(.*', '', a['name'])} {n}-6")
    for t in by_parent_t[pk]:
        if t['name'].startswith('Legendary Resistance'):
            notes.append('LegRes ' + (re.search(r'\((\d)/Day', t['name']) or [0, '3'])[1] + '/day')
    if groups['LEGENDARY_ACTION']:
        notes.append('Legendary')
    notes.append(f"Init {sgn(f['initiative_bonus'])}")

    ac = str(f['armor_class'])
    if f.get('armor_detail') and f['armor_detail'].lower() != 'natural armor':
        ac += f" ({f['armor_detail']})"
    hd = (f.get('hit_dice') or '').replace(' - ', MINUS).replace(' + ', '+').replace('-', MINUS)
    entry = {
        'name': f['name'],
        'type': f"{f['size'].capitalize()} {f['type'].capitalize()}",
        'cr': cr_s, 'xp': XP[cr],
        'ac': ac,
        'hp': f"{f['hit_points']} ({hd})" if hd else str(f['hit_points']),
        'speed': ', '.join(sp),
        'init': sgn(f['initiative_bonus']),
        'abilities': abilities,
        'details': details,
        'sections': sections,
        'tracker': {'ac': f['armor_class'], 'dc': dc, 'hp': f['hit_points'], 'note': ', '.join(notes)},
        'alignment': f.get('alignment'),
        'languages': f.get('languages_desc') or '',
        'source': 'SRD 5.2',
    }
    out[cid] = entry
    added.append(cid)

if '_info' in out and isinstance(out['_info'], str) and 'SRD 5.2' not in out['_info']:
    out['_info'] += " Entries with source 'SRD 5.2' are imported by import_srd.py (CC BY 4.0, Wizards of the Coast); English only."
json.dump(out, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'added {len(added)}, kept existing {len(skipped)} {skipped}, total {len(out) - ("_info" in out)}')
