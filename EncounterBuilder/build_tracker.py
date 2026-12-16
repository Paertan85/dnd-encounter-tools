"""Usage: python build_tracker.py CombatTracker.xlsx monsters.json encounter.json out.xlsx [--library monsters.json] [--spare 12]
Builds one sheet per battle from the user's CombatTracker template (template is never modified).
Every battle sheet ends with --spare blank rows for NPCs or extra monsters: type a name from the
'Monsters' sheet (e.g. "Goblin Warrior" or "Goblin Warrior 4") and AC/DC/HP/notes fill in; for an NPC
just type the numbers over the formulas. --library is the monster list for that sheet (default: monsters.json arg)."""
import copy, json, os, re, sys, zipfile, io
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '_lib'))
import openpyxl
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import PatternFill, Font
from openpyxl.worksheet.datavalidation import DataValidation

import argparse
_ap = argparse.ArgumentParser()
for _n in ('tpl', 'mon', 'enc', 'out'): _ap.add_argument(_n)
_ap.add_argument('--library'); _ap.add_argument('--spare', type=int, default=12)
_A = _ap.parse_args()
tpl_path, mon_path, enc_path, out = _A.tpl, _A.mon, _A.enc, _A.out
MON = json.load(open(mon_path, encoding='utf-8-sig'))
LIB = {k: v for k, v in json.load(open(_A.library or mon_path, encoding='utf-8-sig')).items() if isinstance(v, dict) and v.get('tracker')}
LIB_ROWS = sorted({v.get('trackerName', v['name']): v for v in reversed(list(LIB.values()))}.items(), key=lambda kv: kv[0].lower())
LIB_LAST = len(LIB_ROWS) + 1
LIB_NAMES = f"Monsters!$A$2:$A${LIB_LAST}"

def lookup(r, col):
    """Value from the Monsters sheet for the name in C{r}; also tries the name without a trailing ' 1'..' 99'."""
    rng = f"Monsters!${col}$2:${col}${LIB_LAST}"
    m = lambda nm: f"INDEX({rng},MATCH({nm},{LIB_NAMES},0))"
    return (f'=IF(TRIM($C{r})="","",IFERROR({m(f"TRIM($C{r})")},IFERROR({m(f"TRIM(LEFT(TRIM($C{r}),LEN(TRIM($C{r}))-2))")},'
            f'IFERROR({m(f"TRIM(LEFT(TRIM($C{r}),LEN(TRIM($C{r}))-3))")},""))))')
ENC = json.load(open(enc_path, encoding='utf-8-sig'))

# The template has SoftMaker extLst/attributes openpyxl can't read: clean an in-memory copy.
buf = io.BytesIO()
with zipfile.ZipFile(tpl_path) as zin, zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
    for it in zin.infolist():
        data = zin.read(it.filename)
        if it.filename in ('xl/styles.xml',) or it.filename.startswith('xl/worksheets/sheet'):
            s = data.decode('utf-8')
            s = re.sub(r'<extLst>.*?</extLst>', '', s, flags=re.S)
            s = re.sub(r'(<dataValidation [^>]*?) view="[^"]*"', r'\1', s)
            data = s.encode('utf-8')
        zout.writestr(it, data)
buf.seek(0)
wb = openpyxl.load_workbook(buf)
tpl = wb.worksheets[0]
NCOL = 34  # A..AH

def snap(r):
    return [(copy.copy(tpl.cell(r, c)._style), tpl.cell(r, c).value) for c in range(1, NCOL + 1)]
rows_by_name, enemy_row = {}, None
for r in range(2, tpl.max_row + 1):
    v = tpl.cell(r, 3).value
    if not v: continue
    v = str(v).strip()
    if v.lower().startswith('fiende'):
        enemy_row = enemy_row or r
    else:
        rows_by_name[v] = r
ENEMY = snap(enemy_row)
rows_by_lower = {k.lower(): v for k, v in rows_by_name.items()}


def sheet_title(t):
    """Excel-safe sheet name: no []:*?/\\, at most 31 chars, not the 'Monsters' lookup sheet."""
    t = re.sub(r'[\[\]:*?/\\]', '-', str(t or 'Battle')).strip("' ")[:31].strip() or 'Battle'
    return 'Monsters (battle)' if t.lower() == 'monsters' else t
dv_formula = tpl.data_validations.dataValidation[0].formula1 if tpl.data_validations.dataValidation else None

def put(ws, r, rs):
    for c, (st, v) in enumerate(rs, start=1):
        cell = ws.cell(r, c); cell._style = copy.copy(st); cell.value = v

for b in ENC['battles']:
    ws = wb.copy_worksheet(tpl); ws.title = sheet_title(b.get('title'))
    for r in range(2, max(ws.max_row, 40) + 1):
        for c in range(1, NCOL + 1):
            ws.cell(r, c).value = None; ws.cell(r, c)._style = copy.copy(tpl.cell(60, c)._style)
    r, used, links = 2, [], {}
    def friendly(name):
        row = rows_by_name.get(name) or rows_by_lower.get(str(name).strip().lower())
        if row: return snap(row)
        if not rows_by_name: raise SystemExit(f'"{name}" not found in template column C')
        # a player the template doesn't know (typed in the Encounter Builder): the first player row's look, own name, no stats
        rs = snap(next(iter(rows_by_name.values())))
        blank = {3: str(name).strip(), 4: None, 5: None, 6: 0, 7: 0, 33: None}   # C name, D AC, E DC, F MHP, G CHP, AG note
        return [(st, blank.get(c, v)) for c, (st, v) in enumerate(rs, start=1)]
    for name in ENC.get('players', []):
        put(ws, r, friendly(name)); ws.cell(r, 1).value = None; used.append(r); r += 1
    for e in b['monsters']:
        m = MON[e['id']]; t = m['tracker']; base = m.get('trackerName', m['name']); cnt = int(e['count'])
        for i in range(1, cnt + 1):
            put(ws, r, ENEMY); ws.cell(r, 1).value = None
            ws.cell(r, 3).value = base if cnt == 1 else f'{base} {i}'
            ws.cell(r, 4).value = t['ac']; ws.cell(r, 5).value = t.get('dc'); ws.cell(r, 6).value = t['hp']
            ws.cell(r, 7).value = f'=F{r}-AF{r}'; ws.cell(r, 9).value = False
            ws.cell(r, 10).value = None; ws.cell(r, 33).value = t.get('note'); ws.cell(r, 34).value = '.'
            if m.get('ddb'): links[r] = m['ddb']
            used.append(r); r += 1
    for name in ENC.get('companions', []):
        put(ws, r, friendly(name)); ws.cell(r, 1).value = None; used.append(r); r += 1
    first_spare = r
    for _ in range(_A.spare):  # blank rows: monster name -> stats from the Monsters sheet, or type NPC values
        put(ws, r, ENEMY); ws.cell(r, 1).value = None; ws.cell(r, 3).value = None
        ws.cell(r, 4).value = lookup(r, 'B'); ws.cell(r, 5).value = lookup(r, 'C'); ws.cell(r, 6).value = lookup(r, 'D')
        ws.cell(r, 33).value = lookup(r, 'E'); ws.cell(r, 9).value = False; ws.cell(r, 10).value = None
        used.append(r); r += 1
    last = r - 1
    for rr in used:
        ws.cell(rr, 2).value = f'=IF(ISNUMBER(A{rr}),RANK(A{rr},$A$2:$A${last},0),"")'
        ws.cell(rr, 32).value = f'=SUM(K{rr}:Z{rr})-SUM(AA{rr}:AE{rr})'
        if rr >= first_spare:
            ws.cell(rr, 7).value = f'=IF(ISNUMBER(F{rr}),F{rr}-AF{rr},"")'
    if _A.spare:
        names_dv = DataValidation(type='list', formula1=LIB_NAMES, allow_blank=True, showErrorMessage=False,
                                  showInputMessage=True, promptTitle='NPC or extra monster',
                                  prompt='Pick or type a monster (add a number: "Goblin Warrior 4"). For an NPC type the name and write AC/DC/HP over the formulas.')
        names_dv.add(f'C{first_spare}:C{last}'); ws.add_data_validation(names_dv)
    rng = f'G2:G{last}'
    ws.conditional_formatting.add(rng, FormulaRule(formula=['LEN(TRIM(G2))=0'], fill=PatternFill('solid', bgColor='FFD9D9D9'), stopIfTrue=True))
    ws.conditional_formatting.add(rng, CellIsRule(operator='lessThanOrEqual', formula=['0'], fill=PatternFill('solid', bgColor='FF666666'), font=Font(color='FFFF0000'), stopIfTrue=True))
    ws.conditional_formatting.add(rng, CellIsRule(operator='lessThanOrEqual', formula=['0.5*$F2'], fill=PatternFill('solid', bgColor='FFFF0000'), stopIfTrue=True))
    ws.conditional_formatting.add(rng, CellIsRule(operator='lessThanOrEqual', formula=['0.99*$F2'], fill=PatternFill('solid', bgColor='FFFFE599'), stopIfTrue=True))
    ws.conditional_formatting.add(rng, CellIsRule(operator='equal', formula=['$F2'], fill=PatternFill('solid', bgColor='FF93C47D'), stopIfTrue=True))
    ws.conditional_formatting.add(rng, CellIsRule(operator='greaterThan', formula=['$F2'], fill=PatternFill('solid', bgColor='FF9FE2E8'), font=Font(color='FF000000')))
    if dv_formula:
        dv = DataValidation(type='list', formula1=dv_formula, allow_blank=True, showErrorMessage=True); dv.add(f'H2:H{last}'); ws.add_data_validation(dv)
    # template's 'Cell Height Adjust' helper column moves AH -> AI; the D&D Beyond link takes AH, right next to Notes (AG)
    for rr in range(1, last + 1):
        a, b = ws.cell(rr, 34), ws.cell(rr, 35)
        b._style = copy.copy(a._style); b.value = a.value
        a.value = None
    ws.cell(1, 34).value = 'D&D Beyond'; ws.cell(1, 34)._style = copy.copy(ws.cell(1, 33)._style)
    ws.column_dimensions['AH'].width = 14; ws.column_dimensions['AI'].width = 15.63
    for rr, url in links.items():
        c = ws.cell(rr, 34); c.value = f'=HYPERLINK("{url}","D&D Beyond")'; c.font = Font(color='FF0563C1', underline='single')
    ws.freeze_panes = 'D2'; ws.auto_filter.ref = f'A1:AG{last}'; ws.sheet_view.tabSelected = False

# lookup sheet for the spare rows
ls = wb.create_sheet('Monsters')
hdr = ['Name', 'AC', 'DC', 'HP', 'Note', 'CR', 'XP', 'Source', 'id']
key_of = {id(v): k for k, v in LIB.items()}
for c, h in enumerate(hdr, 1):
    ls.cell(1, c).value = h; ls.cell(1, c).font = Font(bold=True)
for i, (nm, m) in enumerate(LIB_ROWS, start=2):
    t = m['tracker']
    for c, v in enumerate([nm, t['ac'], t.get('dc') if t.get('dc') is not None else '-', t['hp'], t.get('note') or '',
                           str(m.get('cr', '')), m.get('xp'), m.get('source') or '', key_of.get(id(m), '')], 1):
        ls.cell(i, c).value = v
for col, w in zip('ABCDEFGHI', (30, 5, 5, 6, 30, 5, 8, 26, 28)):
    ls.column_dimensions[col].width = w
ls.freeze_panes = 'A2'; ls.auto_filter.ref = f'A1:I{LIB_LAST}'
ls.cell(1, 11).value = 'Type a Name from column A in the empty rows at the bottom of a battle sheet ("Name 3" works too). Add your own NPCs here to reuse them.'
ls.sheet_properties.tabColor = '808080'
wb.remove(tpl); wb.active = 0; wb.worksheets[0].sheet_view.tabSelected = True
tmp = out + '.part'   # written in full first, then put in place: a failed save never leaves half a file
wb.save(tmp); os.replace(tmp, out); print('wrote', out)
