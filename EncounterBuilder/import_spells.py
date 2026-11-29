#!/usr/bin/env python3
"""Build spells.json (the Spells window in the Encounter Builder) from the SRD 5.2 (2024 rules) spells,
or a private spell file from spells copied from D&D Beyond.

Usage:
    python import_spells.py SRD_DIR spells.json
    python import_spells.py --ddb raw.json spells.json private\\spells-ddb.json

SRD mode: SRD_DIR is the Open5e folder data/v2/wizards-of-the-coast/srd-2024 (github.com/open5e/open5e-api),
the same one import_srd.py reads; this script needs its Spell.json. Only SRD 5.2 spells, so the data
stays CC BY 4.0 like monsters.json. Text stays in English. Descriptions are stored as a small, safe
subset of HTML (p, b, i, ul/li, table) so the page only has to show them.

--ddb mode: raw.json is a list of spell pages copied from D&D Beyond (one object per spell: name, items =
the stat block labels and values, desc = the description HTML, blurbs = the "* - ..." notes, classes =
the "Available For" tags, source). Spells already in spells.json are skipped. The result is text from books
you bought, so it goes in the private folder (git ignores it), never in spells.json; the tools merge it in.

This work includes material from the System Reference Document 5.2 (SRD 5.2) by Wizards of the Coast LLC,
available at https://www.dndbeyond.com/srd, licensed under CC BY 4.0.
"""
import html, json, os, re, sys
from html.parser import HTMLParser

CLASSES = ['Bard', 'Cleric', 'Druid', 'Paladin', 'Ranger', 'Sorcerer', 'Warlock', 'Wizard']
TIME = {'action': 'Action', 'bonus-action': 'Bonus Action', 'reaction': 'Reaction'}


# --- description text: Open5e markdown -> safe HTML (everything is escaped first)
def inline(t):
    t = html.escape(t.strip(), quote=False)
    t = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', t)            # links: keep the text
    t = re.sub(r'\*\*_(.+?)_\*\*|\*\*\*(.+?)\*\*\*', lambda m: f'<b>{m.group(1) or m.group(2)}</b>', t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', t)
    t = re.sub(r'(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])', r'<b>\1</b>', t)   # "_Option._" is a run-in heading
    return t


def table_html(title, rows):
    cap = f'<caption>{inline(title)}</caption>' if title.strip() else ''
    return (f'<table>{cap}<thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in rows[0]) + '</tr></thead><tbody>'
            + ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rows[1:]) + '</tbody></table>')


def cells(line):
    return [c for c in line.strip().strip('|').split('|')]


def flat_tables(text, keep):
    """Some tables come on one line: 'Table: Omens | Omen | Result | |---|---| | Weal | Good | more text'.
    Rows are split by a cell holding only spaces; the header gives the number of columns."""
    out, pos = [], 0
    for m in re.finditer(r'Table: ([^|\n]*?)\s*(?=\|)', text):
        if m.start() < pos:
            continue
        line = text[m.end():].split('\n', 1)[0]
        tok = line.split('|')                                # tok[0] is '' (before the first |)
        n = 1
        while n < len(tok) and tok[n].strip():
            n += 1
        ncol = n - 1
        if ncol < 1 or n + ncol >= len(tok) or not all(re.fullmatch(r'\s*:?-+:?\s*', c) for c in tok[n + 1:n + 1 + ncol]):
            continue
        rows, p = [tok[1:n]], n + 1 + ncol                   # p: the token after the separator row
        while p + ncol < len(tok) and not tok[p].strip():
            rows.append(tok[p + 1:p + 1 + ncol]); p += 1 + ncol
        keep.append(table_html(m.group(1), rows))
        out.append(text[pos:m.start()] + f'\n\n\x00{len(keep) - 1}\x00\n\n' + '|'.join(tok[p:]).strip())
        pos = m.end() + len(line)
    out.append(text[pos:])
    return ''.join(out)


def md(text):
    if not text:
        return ''
    keep = []
    text = text.replace('\r', '')
    while (new := flat_tables(text, keep)) != text:   # again for a second table on the same line
        text = new
    text = re.sub(r'(?<=[.:])\s+(?=_[A-Z][^_\n]{1,40}\._\s)', '\n\n', text)   # "… one. _Aquatic Adaptation._ You …"
    out, para, items, rows = [], [], [], []
    title = ['']

    def flush():
        if para:
            out.append('<p>' + inline(' '.join(para)) + '</p>'); para.clear()
        if items:
            out.append('<ul>' + ''.join(f'<li>{inline(i)}</li>' for i in items) + '</ul>'); items.clear()
        if rows:
            body = [cells(r) for r in rows if not re.fullmatch(r'[\s|:\-]+', r)]
            if body:
                out.append(table_html(title[0], body))
            rows.clear(); title[0] = ''
    for line in text.split('\n'):
        line = line.strip()
        m = re.fullmatch(r'\x00(\d+)\x00', line)
        if m:
            flush(); out.append(keep[int(m.group(1))]); continue
        if not line:
            flush(); continue
        if line.startswith('|'):
            if para and not rows and re.fullmatch(r'(Table: )?[^.]{1,60}', para[-1]):   # a title line above it
                title[0] = re.sub(r'^Table: ', '', para.pop())
            if (para or items) and not rows:
                flush()
            rows.append(line); continue
        if rows:
            flush()
        li = re.fullmatch(r'[-*•]\s+(.+)', line)
        if li:
            if para:
                flush()
            items.append(li.group(1))
        else:
            if items:
                flush()
            para.append(line)
    flush()
    return ''.join(out)


# --- the other fields
def cap(s):
    return s[:1].upper() + s[1:] if s else s


def cast_time(f):
    t = f['casting_time']
    m = re.fullmatch(r'(\d+)(minute|hour)s?', t)
    s = f'{m.group(1)} {m.group(2)}{"s" * (m.group(1) != "1")}' if m else TIME.get(t, cap(t))
    if t == 'reaction' and f.get('reaction_condition'):
        s += ', ' + f['reaction_condition'].strip().rstrip('.')
    return s


def duration(f):
    d = (f.get('duration') or '').strip()
    return 'Concentration, up to ' + d if f.get('concentration') else cap(d)


def components(f):
    s = ', '.join(x for x, k in (('V', 'verbal'), ('S', 'somatic'), ('M', 'material')) if f.get(k))
    mat = (f.get('material_specified') or '').strip().rstrip('.')
    return s + f' ({mat})' if f.get('material') and mat else s


def write_spells(path, head, spells):
    # one spell per line, so a re-import gives a readable diff
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "spells": [\n')
        fh.write(',\n'.join('  ' + json.dumps(s, ensure_ascii=False) for s in spells))
        fh.write('\n ]\n}\n')


# --- D&D Beyond pages -> the same format
class Clean(HTMLParser):
    """D&D Beyond description HTML -> the safe subset (p, b, i, ul/li, table). Links, spans and divs keep
    only their text; headings and stat block titles become a bold paragraph; everything is escaped."""
    KEEP = {'p': 'p', 'strong': 'b', 'b': 'b', 'em': 'i', 'i': 'i', 'ul': 'ul', 'ol': 'ul', 'li': 'li', 'table': 'table',
            'thead': 'thead', 'tbody': 'tbody', 'tr': 'tr', 'th': 'th', 'td': 'td', 'caption': 'caption'}
    HEAD = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get('class') or ''
        if tag in self.HEAD or (tag == 'p' and re.search(r'Stat-Block-(Title|Heading)', cls)):
            self.out.append('<p><b>'); self.stack.append('</b></p>')
        elif tag in self.KEEP:
            t = self.KEEP[tag]; self.out.append(f'<{t}>'); self.stack.append(f'</{t}>')
        elif tag == 'br':
            self.out.append(' ')
        else:
            self.stack.append('')

    def handle_endtag(self, tag):
        if tag != 'br' and self.stack:
            self.out.append(self.stack.pop())

    def handle_data(self, data):
        self.out.append(html.escape(data.replace('\xa0', ' '), quote=False))

    @classmethod
    def run(cls, text):
        c = cls(); c.feed(text); c.close()
        t = ''.join(c.out) + ''.join(reversed(c.stack))
        t = re.sub(r'\s+', ' ', t)
        t = re.sub(r'\s*(</?(?:p|ul|li|table|thead|tbody|tr|th|td|caption)>)\s*', r'\1', t)
        t = re.sub(r'<b><i>(.*?)</i></b>|<i><b>(.*?)</b></i>', lambda m: f'<b>{m.group(1) or m.group(2)}</b>', t)
        t = re.sub(r'<(b|i)>\s*</\1>|<p></p>', '', t)
        t = re.sub(r'<p>(Traits|Actions|Bonus Actions|Reactions|Legendary Actions)</p>', r'<p><b>\1</b></p>', t)   # stat block sections
        t = re.sub(r'<b>([^<]*?)\s*</b>\s*', lambda m: f'<b>{m.group(1)}</b> ', t)      # "<b>AC </b>11" -> "<b>AC</b> 11"
        return t.replace('’', "'").replace('‘', "'").replace(' </p>', '</p>').strip()


HIGHER = re.compile(r'^<p><b>\s*(Using a Higher-Level Spell Slot|At Higher Levels|Cantrip Upgrade)\.?\s*</b>\s*(.*)</p>$')
SCALING = re.compile(r"^<p>(This|The) spell'?s damage increases by")   # an unlabelled cantrip upgrade (2014 books)
ORDINAL = {'Cantrip': 0, '1st': 1, '2nd': 2, '3rd': 3, '4th': 4, '5th': 5, '6th': 6, '7th': 7, '8th': 8, '9th': 9}
# Spells reprinted in Xanathar's Guide come from these books on D&D Beyond
SOURCE = {"Elemental Evil Player's Companion": "Xanathar's Guide to Everything",
          "Sword Coast Adventurer's Guide": "Xanathar's Guide to Everything"}


def unit_text(t):
    """'10 Minutes' -> '10 minutes', '60 ft.' -> '60 feet' (the SRD wording)."""
    t = re.sub(r'(\d+) ft\.?', r'\1 feet', t.strip())
    return re.sub(r'\b(Minutes?|Hours?|Rounds?|Days?|Miles?|Dispelled|Triggered)\b', lambda m: m.group(1).lower(), t)


def ddb_spell(r):
    it = {k: v.strip() for k, v in r['items'].items()}
    blurbs = r.get('blurbs') or {}
    name = r['name'].replace('’', "'").strip()
    sp = {'id': slug(name), 'name': name}
    sp['level'] = ORDINAL[it['Level']]
    sp['school'] = it['School']
    t = it['Casting Time']
    ritual = '[ritual]' in t
    t = re.sub(r'\s*\[ritual\]|\s*\*', '', t).strip()
    t = re.sub(r'^1 (Action|Bonus Action|Reaction)$', r'\1', t)
    t = unit_text(t)
    trig = re.sub(r'^\*\s*-\s*', '', blurbs.get('casting-time-blurb', '')).strip().rstrip('.')
    if trig:
        t += ', ' + trig
    sp['time'] = t
    rng = re.split(r'\s*\(', it['Range/Area'])[0]
    rng = re.sub(r'^Self\b.*', 'Self', rng).replace('*', '').strip()
    sp['range'] = unit_text(rng)
    comp = it['Components'].replace('*', '').strip().rstrip(',').strip()
    mat = re.sub(r'^\*\s*-\s*\(?|\)?\s*$', '', blurbs.get('components-blurb', '')).strip().rstrip('.')
    sp['components'] = comp + (f' ({mat})' if 'M' in comp.split(', ') and mat else '')
    d = it['Duration']
    conc = '[concentration]' in d
    d = unit_text(d.replace('[concentration]', '').strip())
    sp['duration'] = f'Concentration, up to {d}' if conc else d
    tags = [c.strip() for c in r.get('classes') or [] if ' - ' not in c]
    now = [c for c in tags if c in CLASSES]
    old = [c.replace('(Legacy)', '').strip() for c in tags if c.endswith('(Legacy)')]
    sp['classes'] = sorted(set(now or [c for c in old if c in CLASSES]))
    paras = re.findall(r'<p>.*?</p>|<ul>.*?</ul>|<table>.*?</table>', Clean.run(r['desc']))
    text, higher = [], []
    for p in paras:
        m = HIGHER.match(p)
        if m:
            higher.append(f'<p>{m.group(2).strip()}</p>')
        elif sp['level'] == 0 and SCALING.match(p) and not higher:
            higher.append(p)
        else:
            text.append(p)
    sp['text'] = ''.join(text)
    if conc:
        sp['concentration'] = True
    if ritual:
        sp['ritual'] = True
    if higher:
        sp['higher'] = ''.join(higher)
    src = re.sub(r',? pg\. \d+$', '', r.get('source') or '').strip()
    src = re.sub(r'\s+Ch \d+:.*$', '', src)
    src = src.replace('’', "'")
    sp['source'] = SOURCE.get(src, src)
    return sp


def slug(n):
    return re.sub(r'[^a-z0-9]+', '-', n.lower().replace("'", '')).strip('-')


def ddb_main(raw_path, srd_path, out_path):
    raw = json.load(open(raw_path, encoding='utf-8'))
    have = {s['id'] for s in json.load(open(srd_path, encoding='utf-8'))['spells']}
    spells, skipped, bad = [], [], []
    for r in raw:
        try:
            sp = ddb_spell(r)
        except Exception as e:  # noqa: BLE001 - report and go on with the rest
            bad.append(f"{r.get('name')}: {e!r}"); continue
        if sp['id'] in have:
            skipped.append(sp['name']); continue
        if not sp['classes']:
            print('no class list:', sp['name'])
        spells.append(sp)
    spells.sort(key=lambda s: s['name'].lower())
    head = {'_about': 'Spells from D&D Beyond books you own, made by import_spells.py --ddb. Private: not for git or sharing. '
                      'The tools add them to the SRD spells.json.',
            'classes': CLASSES}
    write_spells(out_path, head, spells)
    print(f'{len(spells)} spells -> {out_path}; {len(skipped)} already in {os.path.basename(srd_path)}')
    for b in bad:
        print('FAILED', b)


def srd_main(srd_dir, out_path):
    raw = json.load(open(os.path.join(srd_dir, 'Spell.json'), encoding='utf-8'))
    spells = []
    for s in raw:
        f = s['fields']
        sp = {'id': s['pk'].split('_', 1)[1], 'name': f['name'].strip(), 'level': f['level'], 'school': cap(f['school']),
              'time': cast_time(f), 'range': cap((f.get('range_text') or '').strip()), 'components': components(f),
              'duration': duration(f),
              'classes': sorted(c for c in (x.split('_', 1)[1].capitalize() for x in f.get('classes') or []) if c in CLASSES),
              'text': md(f.get('desc'))}
        if f.get('concentration'):
            sp['concentration'] = True
        if f.get('ritual'):
            sp['ritual'] = True
        if (f.get('higher_level') or '').strip():
            sp['higher'] = md(f['higher_level'])
        spells.append(sp)
    spells.sort(key=lambda s: s['name'].lower())

    head = {
        '_about': 'SRD 5.2 (2024 rules) spells for the Spells window of the Encounter Builder, made by import_spells.py '
                  'from the Open5e srd-2024 data (github.com/open5e/open5e-api). The code of this repo is MIT; this data is CC BY 4.0.',
        'attribution': 'This work includes material from the System Reference Document 5.2 (SRD 5.2) by Wizards of the Coast LLC, '
                       'available at https://www.dndbeyond.com/srd. The SRD 5.2 is licensed under the Creative Commons Attribution '
                       '4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.',
        'classes': CLASSES,
    }
    write_spells(out_path, head, spells)
    print(f'{len(spells)} SRD 5.2 spells -> {out_path}')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--ddb']:
        ddb_main(*sys.argv[2:5])
    else:
        srd_main(*sys.argv[1:3])
