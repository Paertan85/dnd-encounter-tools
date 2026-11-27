"""Usage: python build_deck.py monsters.json encounter.json out.pptx
One slide per battle where it fits: two columns, statblocks stacked by estimated height; more spill onto a next slide.
A statblock a bit too tall for a column gets a slightly smaller font (down to 8pt); a much taller one
(Strahd, Beholder...) gets a slide of its own, split over both columns, shrunk only if it still doesn't fit.
Needs python-pptx (kept in _lib next to this script). Other code can call build_deck(monsters, encounter, out_path)."""
import json, math, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '_lib'))
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

RED, TXT, BLACK, FONT = RGBColor(0x7A, 0x20, 0x0D), RGBColor(0x22, 0x22, 0x22), RGBColor(0, 0, 0), 'Calibri'

L, R, W, T, COLH, GAP, HEAD = 0.3, 5.15, 4.55, 0.15, 5.35, 0.12, 0.36
# Estimated number of 9pt lines a statblock needs in a 4.55in column (~88 chars/line), and inches per line.
# Both scale with the font size: fs pt -> 88*9/fs chars per line, 0.156*fs/9 inches per line.
CPL, LH, FS, MIN_FS_ONE, MIN_FS_SPLIT = 88, 0.156, 9, 8, 6
# Paragraph spacing in points: every paragraph gets SPACE_AFTER, a section heading also its 'before'.
# It doesn't scale with the font, and height() must count it or long statblocks run off the slide.
SPACE_AFTER = 1
BULLET_INDENT = Pt(10)


def run(text, **opts):
    return {'text': '' if text is None else str(text), **opts}


def tlen(s):
    """String length as JavaScript counts it (UTF-16 units), so the estimates match the old Node builder."""
    return len(s.encode('utf-16-le')) // 2


# A statblock as rows; each row is one paragraph that knows its estimated line count and makes its own runs.
def head_row(h):
    return {'fixed': 1, 'head': h, 'before': 4, 'runs': lambda f: [run(h, bold=True, size=f + 1)]}


def item_row(n, t, sec):
    return {'text': f'{n}. {t}', 'sec': sec, 'item': (n, t), 'bullet': True,
            'runs': lambda f: [run(f'{n}. ', bold=True), run(t)]}


def rows(m):
    dets = m.get('details') or []

    def det_runs(f):
        r = []
        for lab, txt in dets:
            if lab:
                r.append(run(lab + ' ', bold=True))
            r.append(run(('' if txt is None else txt) + ' '))
        return r
    out = [
        {'fixed': 2, 'runs': lambda f: [run('AC ', bold=True), run(f"{m.get('ac', '')}; "), run('HP ', bold=True),
                                         run(f"{m.get('hp', '')}; "), run('Speed ', bold=True), run(f"{m.get('speed', '')}; "),
                                         run('Initiative ', bold=True), run(m.get('init'))]},
        {'text': m.get('abilities') or '', 'runs': lambda f: [run(m.get('abilities'))]},
        {'text': ' '.join(f'{a} {b}' for a, b in dets), 'runs': det_runs},
    ]
    for s in m.get('sections') or []:
        out.append(head_row(s['h']))
        for n, t in s.get('items') or []:
            out.append(item_row(n, t, s['h']))
    return out


def row_lines(r, f):
    return r.get('fixed') or max(1, math.ceil(tlen(r['text']) / (CPL * FS / f)))


def height(rs, f):
    gaps = sum(SPACE_AFTER + r.get('before', 0) for r in rs) / 72  # points -> inches
    return HEAD + sum(row_lines(r, f) for r in rs) * LH * f / FS + gaps


def split2(rs, f, force=False):
    """Split rows into two columns at font f: fill the first, never end it on a heading, and split a long
    item between sentences if needed (Death Tyrant's Eye Rays is a column on its own). The second column
    starts with the section heading as "(cont.)". None if they don't fit."""
    k = 0
    while k < len(rs) and height(rs[:k + 1], f) <= COLH:
        k += 1
    a, b = rs[:max(1, k)], rs[max(1, k):]
    nxt = b[0] if b else None
    if k > 0 and nxt and nxt.get('item'):
        n, t = nxt['item']
        sents = re.split(r'(?<=\.)\s+(?=\S)', t)
        j = len(sents) - 1
        while j > 0 and height(a + [item_row(n, ' '.join(sents[:j]), nxt['sec'])], f) > COLH:
            j -= 1
        if j > 0:
            a = a + [item_row(n, ' '.join(sents[:j]), nxt['sec'])]
            b = [item_row(f'{n} (cont.)', ' '.join(sents[j:]), nxt['sec'])] + b[1:]
    while len(a) > 1 and a[-1].get('head'):
        b.insert(0, a.pop())
    if not b:
        return [a]
    if not b[0].get('head'):
        sec = b[0].get('sec') or next((r['head'] for r in reversed(a) if r.get('head')), None)
        if sec:
            b.insert(0, head_row(f'{sec} (cont.)'))
    return [a, b] if force or (height(a, f) <= COLH and height(b, f) <= COLH) else None


def font_steps(hi, lo):
    f = hi
    while f >= lo:
        yield f
        f -= 0.5


def plan(m):
    """How to lay out one statblock: font size and one part (a column) or two parts (a slide of its own)."""
    rs = rows(m)
    for f in font_steps(FS, MIN_FS_ONE):
        if height(rs, f) <= COLH:
            return f, [rs]
    for f in font_steps(FS, MIN_FS_SPLIT):
        p = split2(rs, f)
        if p:
            return f, p
    return MIN_FS_SPLIT, split2(rs, MIN_FS_SPLIT, True)


def col_h(col):
    return sum(it['h'] for it in col) + GAP * (len(col) - 1)


def pack_columns(items):
    """Columns are filled first-fit by decreasing size, so short statblocks stack under each other
    (or under a long one) wherever there is room; 2 columns per slide."""
    order = sorted(items, key=lambda it: (-it['h'], it['idx']))
    cols = []
    for it in order:
        c = next((c for c in cols if col_h(c + [it]) <= COLH), None)
        if c is not None:
            c.append(it)
        else:
            cols.append([it])
    # Same number of slides, but use every column: spread the statblocks over 2 per slide, tallest first
    # into the emptiest column, if that still fits (no stacked columns with an empty one beside them).
    want = min(len(items), 2 * math.ceil(len(cols) / 2))
    if want > len(cols):
        spread = [[] for _ in range(want)]
        for it in order:
            min(spread, key=col_h).append(it)
        if all(len(c) == 1 or col_h(c) <= COLH for c in spread):
            cols = spread
    for c in cols:
        c.sort(key=lambda it: it['idx'])  # keep the encounter's order inside a column
    cols.sort(key=lambda c: c[0]['idx'])
    return cols


# ---------- drawing ----------
def text_box(slide, x, y, w, h, anchor):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    return tf


def set_para(p, bullet=False, before=None, after=None):
    pPr = p._p.get_or_add_pPr()
    if bullet:
        pPr.set('marL', str(BULLET_INDENT)); pPr.set('indent', str(-BULLET_INDENT))
    else:
        pPr.set('marL', '0'); pPr.set('indent', '0')
    if before is not None:
        p.space_before = Pt(before)
    if after is not None:
        p.space_after = Pt(after)
    if bullet:
        etree.SubElement(pPr, qn('a:buSzPct')).set('val', '100000')
        etree.SubElement(pPr, qn('a:buChar')).set('char', '•')
    else:
        etree.SubElement(pPr, qn('a:buNone'))


def add_run(p, r, size, color):
    x = p.add_run()
    x.text = r['text']
    fnt = x.font
    fnt.name, fnt.size = FONT, Pt(r.get('size', size))
    fnt.bold = r.get('bold') or None
    fnt.italic = r.get('italic') or None
    fnt.color.rgb = r.get('color', color)
    if r.get('url'):
        x.hyperlink.address = r['url']
        fnt.underline = True
        h = x._r.get_or_add_rPr().find(qn('a:hlinkClick'))
        h.set('tooltip', r.get('tooltip', ''))
        # keep the link in the run's own colour instead of the theme's hyperlink blue
        ext = etree.SubElement(etree.SubElement(h, qn('a:extLst')), qn('a:ext'))
        ext.set('uri', '{A12FA001-AC4F-418D-AE19-62706E023703}')
        etree.SubElement(ext, '{http://schemas.microsoft.com/office/drawing/2018/hyperlinkcolor}hlinkClr',
                         nsmap={'ahyp': 'http://schemas.microsoft.com/office/drawing/2018/hyperlinkcolor'}).set('val', 'tx')


def block(slide, it, x, y, w, h):
    m, f, rs, cont = it['m'], it['f'], it['rows'], it['cont']
    title = [run(f"{m['name']} (×{it['count']}){' (cont.)' if cont else ''}", bold=True, color=RED)]
    if not cont:
        title.append(run(f" — {m.get('type', '')}", italic=True, color=RED))
        if m.get('ddb'):
            title.append(run('  D&D Beyond ↗', size=8, url=m['ddb'], tooltip='Open on D&D Beyond'))
    p = text_box(slide, x, y, w, 0.3, MSO_ANCHOR.BOTTOM).paragraphs[0]
    set_para(p)
    for r in title:
        add_run(p, r, 11, BLACK)
    ln = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x), Inches(y + 0.32), Inches(x + w), Inches(y + 0.32))
    ln.line.color.rgb = RGBColor(0xB0, 0xB0, 0xB0)
    ln.line.width = Pt(0.75)
    style = ln._element.find(qn('p:style'))  # the theme style would add a shadow to the line
    if style is not None:
        ln._element.remove(style)
    if not rs:
        return
    tf = text_box(slide, x, y + 0.36, w, h - 0.36, MSO_ANCHOR.TOP)
    for i, r in enumerate(rs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        set_para(p, bullet=r.get('bullet', False), before=r.get('before'), after=SPACE_AFTER)
        for x_ in r['runs'](f):
            add_run(p, x_, f, TXT)


def new_presentation(title):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(9144000), Emu(5143500)  # 16:9, 10 x 5.625 in
    prs.core_properties.title = title
    return prs


def build_deck(MON, ENC, out_path):
    prs = new_presentation(ENC.get('session') or 'Encounters')
    blank = prs.slide_layouts[6]
    for b in ENC['battles']:
        items, slides = [], []
        for idx, e in enumerate(b['monsters']):
            m = MON.get(e['id'])
            if not m:
                raise ValueError('Unknown monster id: ' + e['id'])
            f, parts = plan(m)
            part = lambda rs, k: {'m': m, 'count': e['count'], 'f': f, 'rows': rs, 'h': height(rs, f), 'idx': idx, 'cont': k > 0}
            if len(parts) == 1:
                items.append(part(parts[0], 0))
            else:
                slides.append([[part(rs, k)] for k, rs in enumerate(parts)])  # its own slide: part 1 left, part 2 right
        cols = pack_columns(items) if items else []
        slides += [cols[i:i + 2] for i in range(0, len(cols), 2)]
        slides.sort(key=lambda sl: min(it['idx'] for col in sl for it in col))  # slides in the encounter's monster order
        for sc in slides:
            s = prs.slides.add_slide(blank)
            for j, col in enumerate(sc):
                x = R if j else L
                # share the spare height out so every text box ends at the bottom of the column
                spare = max(0, COLH - col_h(col)) / len(col)
                y = T
                for it in col:
                    h = it['h'] + spare
                    block(s, it, x, y, W, h)
                    y += h + GAP
            s.notes_slide.notes_text_frame.text = f"{b['title']}{' (' + b['xp'] + ')' if b.get('xp') else ''}. {b.get('notes') or ''}"
    prs.save(out_path)
    return out_path


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    mon_path, enc_path, out_path = sys.argv[1:]
    with open(mon_path, encoding='utf-8') as fh:
        MON = json.load(fh)
    with open(enc_path, encoding='utf-8') as fh:
        ENC = json.load(fh)
    print('wrote', build_deck(MON, ENC, out_path))


if __name__ == '__main__':
    try:
        main()
    except Exception as err:  # short, readable message for encounter.py's run_step
        print(err, file=sys.stderr)
        sys.exit(1)
