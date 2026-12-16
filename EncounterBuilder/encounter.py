"""Encounter helper for the dnd-encounter-builder skill. All output is short on purpose.

  python encounter.py find  [--cr 2-5] [--type undead] [--habitat forest] [--name ghoul]
                            [--move fly] [--source mm] [--limit 40]
  python encounter.py show  ID [ID ...] [--full]
  python encounter.py budget [--party Fighter,Rogue,Cleric,Wizard] ID:COUNT [ID:COUNT ...]
  python encounter.py budget --enc encounter.json
  python encounter.py build encounter.json OUTDIR          (the Excel combat tracker, checked row by row)
  python encounter.py tracker encounter.json [OUT.xlsx]   (the same tracker, no check; default: next to the json)

Files are found next to this script: monsters.json (SRD 5.2), party.json, build_tracker.py
and template/CombatTracker.xlsx. Your own files go in a private folder, see PRIVATE_DIRS.
"""
import argparse, difflib, json, os, re, subprocess, sys

FROZEN = getattr(sys, 'frozen', False)  # running inside "Encounter Builder.exe" (PyInstaller)
# CODE: where build_tracker.py is (inside the exe when packed).
# HERE: the EncounterBuilder data folder (monsters.json, party.json, template, _work); for the exe that is
# the EncounterBuilder folder next to it, so the data files stay normal files you can edit.
CODE = getattr(sys, '_MEIPASS', None) if FROZEN else os.path.dirname(os.path.abspath(__file__))
HERE = os.path.join(os.path.dirname(sys.executable), 'EncounterBuilder') if FROZEN else CODE
# Private folders, never in git: EncounterBuilder/private/ (ignored by git), and a "Statblocks Files" folder
# next to the repo (survives deleting or cleaning the clone). In them:
#  - every monster .json file is added to the SRD monsters.json here; for the same id the private entry wins
#    (files are read in name order, private/ first, so a later file wins over an earlier one)
#  - party.json and CombatTracker.xlsx are used instead of the example ones here
PRIVATE_DIRS = [os.path.join(HERE, 'private'), os.path.normpath(os.path.join(HERE, '..', '..', 'Statblocks Files'))]
SRD_PATH = os.path.join(HERE, 'monsters.json')


def _private_or(name, *public):
    for d in PRIVATE_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return os.path.join(HERE, *public)


PARTY_PATH = _private_or('party.json', 'party.json')
TEMPLATE = _private_or('CombatTracker.xlsx', 'template', 'CombatTracker.xlsx')   # never modified
LIB = os.path.join(HERE, '_lib')  # openpyxl is installed here if Python lacks it (never on C:)
sys.path.insert(0, LIB)


def ensure_lib(module, package):
    """Install a package into _lib once if the current Python doesn't have it."""
    import importlib
    try:
        importlib.import_module(module)
        return
    except ImportError:
        if FROZEN:  # the exe carries its libraries; pip can't run from it
            sys.exit(f'{package} is missing from this build of Encounter Builder.exe. Rebuild it with build_exe.bat.')
    print(f'Installing {package} into {LIB} (one time)...')
    r = subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir',
                        '--target', LIB, package])
    if r.returncode:
        sys.exit(f'Could not install {package}. Check the internet connection, or run: python -m pip install {package}')
    importlib.invalidate_caches()
    importlib.import_module(module)


def ensure_openpyxl():
    ensure_lib('openpyxl', 'openpyxl')


# 2024 DMG XP budget per character: level -> (Low, Moderate, High)
BUDGET = {1: (50, 75, 100), 2: (100, 150, 200), 3: (150, 225, 400), 4: (250, 375, 500),
          5: (500, 750, 1100), 6: (600, 1000, 1400), 7: (750, 1300, 1700), 8: (1000, 1700, 2100),
          9: (1300, 2000, 2600), 10: (1600, 2300, 3100), 11: (1900, 2900, 4100), 12: (2200, 3700, 4700),
          13: (2600, 4200, 5400), 14: (2900, 4900, 6200), 15: (3300, 5400, 7800), 16: (3800, 6100, 9800),
          17: (4500, 7200, 11700), 18: (5000, 8700, 14200), 19: (5500, 10700, 17200), 20: (6400, 13200, 22000)}


# XP per character for one adventuring day (between long rests). The 2024 DMG has no daily
# budget, so this is the 2014 DMG "Adventuring Day XP" table (monster XP per CR is unchanged).
DAY_BUDGET = {1: 300, 2: 600, 3: 1200, 4: 1700, 5: 3500, 6: 4000, 7: 5000, 8: 6000, 9: 7500, 10: 9000,
              11: 10500, 12: 11500, 13: 13500, 14: 15000, 15: 18000, 16: 20000, 17: 25000, 18: 27000,
              19: 30000, 20: 40000}


def day_rate(pct):
    if pct < 75:
        return 'light day'
    if pct <= 110:
        return 'full day'
    if pct <= 150:
        return 'OVER the daily budget'
    return 'FAR OVER the daily budget'


def monster_files():
    """The SRD monsters.json first, then every .json in the private folders (party.json aside)."""
    files = [SRD_PATH]
    for d in PRIVATE_DIRS:
        if os.path.isdir(d):
            files += sorted(os.path.join(d, f) for f in os.listdir(d)
                            if f.lower().endswith('.json') and f.lower() != 'party.json')
    return files


def load_monsters(files=None, used=None):
    """All monsters {id: entry}. Files that hold no monster entries (encounters, raw copies) add nothing;
    the ones that do are appended to the list `used` if one is given."""
    lib = {}
    for path in files or monster_files():
        try:
            with open(path, encoding='utf-8-sig') as f:   # -sig: also a file saved with a BOM
                data = json.load(f)
        except (OSError, ValueError) as e:
            print(f'Skipped {path}: {e}', file=sys.stderr)
            continue
        if isinstance(data, dict) and 'battles' not in data:
            found = {k: v for k, v in data.items() if isinstance(v, dict) and 'name' in v and 'sections' in v}
            lib.update(found)
            if found and used is not None:
                used.append(path)
    return lib


def write_library(M, work):
    """The merged library as one file for build_tracker.py's Monsters sheet."""
    path = os.path.join(work, 'library.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(M, f, ensure_ascii=False)
    return path


def load_party():
    with open(PARTY_PATH, encoding='utf-8-sig') as f:
        return json.load(f)


def cr_value(cr):
    cr = str(cr).strip()
    if '/' in cr:
        a, b = cr.split('/')
        return int(a) / int(b)
    try:
        return float(cr)
    except ValueError:
        return -1


def resolve_key(M, mid):
    """Return the library id for an id or monster name, or exit with close matches (ids and names)."""
    mid = str(mid).strip()
    if mid in M:
        return mid
    by_name = {v['name'].lower(): k for k, v in M.items()}
    if mid.lower() in by_name:
        return by_name[mid.lower()]
    close = difflib.get_close_matches(mid, list(M), n=5, cutoff=0.5)
    close += [by_name[n] for n in difflib.get_close_matches(mid.lower(), list(by_name), n=3, cutoff=0.6)]
    sys.exit(f'Unknown monster id "{mid}". Close: {", ".join(dict.fromkeys(close)) or "none"}')


def resolve(M, mid):
    """Return monster for id or name, or exit with close matches."""
    return M[resolve_key(M, mid)]


def load_encounter(path, M):
    """Read an encounter json and normalise it: monster names -> library ids, counts -> int,
    missing titles filled in, empty battles dropped."""
    try:
        with open(path, encoding='utf-8-sig') as f:  # -sig: also reads files saved "UTF-8 with BOM" (Notepad)
            E = json.load(f)
    except OSError as e:
        sys.exit(f'Could not open {path}: {e.strerror}')
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        sys.exit(f'{path} is not a valid encounter file: {e}')
    if not isinstance(E, dict):
        sys.exit(f'{path} is not an encounter file (expected {{"session": ..., "battles": [...]}})')
    battles = []
    for i, bt in enumerate(E.get('battles') or [], start=1):
        bt['title'] = str(bt.get('title') or f'Battle {i}')
        mons = []
        for x in bt.get('monsters') or []:
            x['id'] = resolve_key(M, x.get('id', ''))
            try:
                x['count'] = int(x.get('count', 1))
            except (TypeError, ValueError):
                sys.exit(f'Bad count {x.get("count")!r} for {x["id"]} in "{bt["title"]}"')
            if x['count'] > 0:
                mons.append(x)
        bt['monsters'] = mons
        if mons:
            battles.append(bt)
    E['battles'] = battles
    return E


def canon_names(names, P):
    """Spell character names as in party.json (matching ignores case); unknown names are kept as given."""
    return [next((k for k in P['levels'] if k.lower() == n.lower()), n) for n in names]


def hp_num(m):
    return m['tracker']['hp']


def move_short(speed):
    out = [w for w in ('Fly', 'Swim', 'Burrow', 'Climb') if w.lower() in speed.lower()]
    return ','.join(x[0] for x in out)  # F,S,B,C


# ---------- find ----------
def cmd_find(a):
    M = load_monsters()
    lo, hi = -1, 99
    if a.cr:
        p = a.cr.split('-')
        lo, hi = cr_value(p[0]), cr_value(p[-1])
    rows = []
    for k, m in M.items():
        c = cr_value(m['cr'])
        if not (lo <= c <= hi):
            continue
        if a.type and not re.search(a.type, m['type'], re.I):
            continue
        if a.habitat and not any(re.search(a.habitat, h, re.I) for h in m.get('habitat', [])):
            continue
        if a.name and not (re.search(a.name, m['name'], re.I) or re.search(a.name, k, re.I)):
            continue
        if a.move and a.move.lower() not in m['speed'].lower():
            continue
        if a.source and not re.search(a.source, m.get('source') or '', re.I):
            continue
        if a.text:
            blob = ' '.join(t for s in m['sections'] for it in s['items'] for t in it)
            if not re.search(a.text, blob, re.I):
                continue
        rows.append((c, k, m))
    rows.sort(key=lambda r: (r[0], r[1]))
    print(f'{len(rows)} match' + ('' if len(rows) == 1 else 'es') + (f', showing {a.limit}' if len(rows) > a.limit else ''))
    print('id | CR | XP | AC | HP | type | move | habitat')
    for c, k, m in rows[:a.limit]:
        t = m['tracker']
        hab = '/'.join(h.replace('Planar (', '').rstrip(')') for h in m.get('habitat', [])[:3])
        print(f"{k} | {m['cr']} | {m['xp']} | {t['ac']} | {t['hp']} | {m['type']} | {move_short(m['speed'])} | {hab}")


# ---------- show ----------
def cmd_show(a):
    M = load_monsters()
    for mid in a.ids:
        m = resolve(M, mid)
        t = m['tracker']
        print(f"## {m['name']} ({mid}) CR {m['cr']}, {m['xp']} XP, {m['type']}, {m.get('source') or ''}")
        print(f"AC {m['ac']}; HP {m['hp']}; Speed {m['speed']}; Init {m['init']}; save DC {t.get('dc')}")
        print(m['abilities'])
        for lab, txt in m.get('details', []):
            print(f'{lab}: {txt}')
        for s in m['sections']:
            if a.full:
                print(f"{s['h']}:")
                for n, txt in s['items']:
                    print(f'- {n}. {txt}')
            else:
                print(f"{s['h']}: " + '; '.join(n for n, _ in s['items']))
        if m.get('dmNote'):
            print('DM note:', m['dmNote'])


def free_path(path):
    """path, or "name (2).xlsx", "name (3).xlsx"… when it exists: a tracker filled in at the table is never overwritten."""
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f'{base} ({n}){ext}'; n += 1
    return path


# ---------- budget ----------
def enc_budgets(E, names, P):
    """(budget per battle, budget for the day, level) for the players. The encounter's own level (the Encounter
    Builder sets one for the whole party) counts for every player; without one, each player's level in party.json."""
    try:
        lv = int(E.get('level'))
    except (TypeError, ValueError):
        lv = None
    if lv in BUDGET and names:
        return [v * len(names) for v in BUDGET[lv]], DAY_BUDGET[lv] * len(names), lv
    return party_budget(names, P), party_day_budget(names, P), party_level(names, P)


def party_budget(names, P):
    tot = [0, 0, 0]
    for n in names:
        key = next((k for k in P['levels'] if k.lower() == n.lower()), None)
        if key is None:
            sys.exit(f'"{n}" not in party.json. Known: {", ".join(P["levels"])}')
        for i, v in enumerate(BUDGET[P['levels'][key]]):
            tot[i] += v
    return tot


def rate(xp, b):
    low, mod, high = b
    if xp < low * 0.9:
        return 'below Low'
    if xp <= low * 1.1:
        return 'Low'
    if xp < mod * 0.9:
        return 'between Low and Moderate'
    if xp <= mod * 1.1:
        return 'Moderate'
    if xp < high * 0.9:
        return 'between Moderate and High'
    if xp <= high * 1.1:
        return 'High'
    return 'ABOVE High'


def nearest_label(xp, b):
    names = ('Low', 'Moderate', 'High')
    i = min(range(3), key=lambda j: abs(b[j] - xp))
    return f'{xp:,} / {b[i]:,} {names[i]}'


def party_day_budget(names, P):
    return sum(DAY_BUDGET[P['levels'][next(k for k in P['levels'] if k.lower() == n.lower())]] for n in names)


def party_level(names, P):
    """Average character level (rounded), used for the CR warning."""
    lv = [P['levels'][next(k for k in P['levels'] if k.lower() == n.lower())] for n in names]
    return round(sum(lv) / len(lv))


def battle_report(M, title, mons, b, level=None, quiet=False):
    """Print one battle's XP vs the budget (unless quiet). Returns (xp, rating)."""
    xp, hp, n, lines, strong = 0, 0, 0, [], []
    for mid, cnt in mons:
        m = resolve(M, mid)
        xp += m['xp'] * cnt; hp += hp_num(m) * cnt; n += cnt
        t = m['tracker']
        lines.append(f"  {cnt}x {m['name']} CR {m['cr']} {m['xp']} XP (AC {t['ac']}, HP {t['hp']}, DC {t.get('dc')})")
        if level and cr_value(m['cr']) > level:
            strong.append(f"{m['name']} (CR {m['cr']})")
    r = rate(xp, b)
    if not quiet:
        print(f'{title}: {xp:,} XP -> {r} [{nearest_label(xp, b)}]; {n} enemies, {hp} HP total')
        print('\n'.join(lines))
        if strong:
            print(f"  ! CR above party level {level}: {', '.join(strong)}. Such a creature can drop a character in one turn.")
    return xp, r


def session_report(results, b, day=None):
    """Totals for all battles, assumed to be one adventuring day: a short rest between
    battles, no long rest.

    The 2024 DMG budgets one battle at a time, so the total is compared with
    N x the per-battle budget (the average difficulty per battle) and with the
    party's daily XP budget (DAY_BUDGET)."""
    results = [x for x in results if x[1] > 0]
    if not results:
        return
    n = len(results)
    tot = sum(xp for _, xp, _ in results)
    if day:
        pct = tot * 100 / day
        print(f"Day ({n} battle{'s' if n > 1 else ''}, {n - 1} short rest{'' if n == 2 else 's'}, no long rest): "
              f"{tot:,} / {day:,} XP daily budget = {pct:.0f}% -> {day_rate(pct)}"
              + (f'; {day - tot:,} XP left' if tot < day else ''))
    if n < 2:
        return
    nb = [v * n for v in b]
    hardest = max(results, key=lambda x: x[1])
    counts = {}
    for _, _, r in results:
        counts[r] = counts.get(r, 0) + 1
    print(f"All {n} battles: {tot:,} XP vs {n} x budget (Low {nb[0]:,} / Moderate {nb[1]:,} / High {nb[2]:,})"
          f" -> average {rate(tot, nb)}; {tot / n:,.0f} XP per battle")
    print(f"  Hardest: {hardest[0]} ({hardest[1]:,} XP, {hardest[2]}). "
          + ', '.join(f'{c}x {r}' for r, c in counts.items()))


def cmd_budget(a):
    M, P = load_monsters(), load_party()
    names = [s.strip() for s in a.party.split(',')] if a.party else None
    if a.enc:
        E = load_encounter(a.enc, M)
        if names:   # --party: the levels in party.json
            names = canon_names(names, P); b, day, lvl = party_budget(names, P), party_day_budget(names, P), party_level(names, P)
        else:
            names = canon_names(E.get('players') or P['default'], P); b, day, lvl = enc_budgets(E, names, P)
        print(f"Party: {', '.join(names)} (level {lvl}) -> Low {b[0]:,} / Moderate {b[1]:,} / High {b[2]:,} per battle")
        results = []
        for bt in E['battles']:
            xp, r = battle_report(M, bt['title'], [(x['id'], x['count']) for x in bt['monsters']], b, lvl)
            results.append((bt['title'], xp, r))
        session_report(results, b, day)
        return
    names = canon_names(names or P['default'], P)
    b = party_budget(names, P)
    lvl = party_level(names, P)
    print(f"Party: {', '.join(names)} (level {lvl}) -> Low {b[0]:,} / Moderate {b[1]:,} / High {b[2]:,}")
    mons = []
    for s in a.monsters:
        mid, _, cnt = s.partition(':')
        mons.append((mid, int(cnt or 1)))
    if mons:
        battle_report(M, 'Encounter', mons, b, lvl)


# ---------- build ----------
def run_step(script, args, out):
    """Run one build script in this process (no child Python needed, so it also works in a packed app);
    on failure exit with a short, readable message instead of a traceback."""
    import contextlib, io, runpy, traceback
    buf, argv = io.StringIO(), sys.argv
    sys.argv = [script] + [str(x) for x in args]
    code, msg = 0, ''
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            runpy.run_path(os.path.join(CODE, script), run_name='__main__')
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
        msg = '' if e.code is None or isinstance(e.code, int) else str(e.code)
    except Exception as e:
        code, msg = 1, ''.join(traceback.format_exception_only(e)).strip()
    finally:
        sys.argv = argv
    if code:
        msg = (buf.getvalue() + '\n' + msg).strip()
        if re.search(r'EBUSY|EPERM|EACCES|PermissionError|Permission denied', msg):
            sys.exit(f'Could not write {out}. Is it open in Excel? Close it and try again.')
        sys.exit(f'{script} failed:\n' + msg[-2000:])


def remove_quietly(*paths):
    for p in paths:
        try:
            os.remove(p)
        except OSError:
            pass


def cmd_build(a):
    ensure_openpyxl()
    import openpyxl
    M, P = load_monsters(), load_party()
    E = load_encounter(a.enc, M)
    session = re.sub(r'[<>:"/\\|?*]', '', E.get('session') or 'Encounters').strip() or 'Encounters'
    if not E['battles']:
        sys.exit('No battles with monsters in ' + a.enc)
    names = canon_names(E.get('players') or P['default'], P)
    E['players'] = names
    b, day, _ = enc_budgets(E, names, P)
    # validate ids, fill xp strings, collect a slim monster file
    slim = {}
    for bt in E['battles']:
        xp = 0
        for x in bt['monsters']:
            m = resolve(M, x['id']); slim[x['id']] = m; xp += m['xp'] * x['count']
        bt.setdefault('xp', nearest_label(xp, b))
    a.outdir = a.outdir or os.path.dirname(os.path.abspath(a.enc))
    os.makedirs(a.outdir, exist_ok=True)
    xlsx = free_path(os.path.join(a.outdir, f'{session} - CombatTracker.xlsx'))
    work = a.work or os.path.join(HERE, '_work')  # never the system temp (C:)
    os.makedirs(work, exist_ok=True)
    mon_s, enc_s = os.path.join(work, 'monsters.slim.json'), os.path.join(work, 'encounter.json')
    lib_s = write_library(M, work)
    try:  # the work files are removed even when a step fails
        with open(mon_s, 'w', encoding='utf-8') as f:
            json.dump(slim, f, ensure_ascii=False)
        with open(enc_s, 'w', encoding='utf-8') as f:
            json.dump(E, f, ensure_ascii=False, indent=1)
        run_step('build_tracker.py', [a.template, mon_s, enc_s, xlsx, '--library', lib_s], xlsx)
    finally:
        remove_quietly(mon_s, enc_s, lib_s)
    # verify: one row per enemy with matching AC/HP/DC, formulas present
    wb = openpyxl.load_workbook(xlsx)
    problems = []
    sheets = [w for w in wb.worksheets if w.title != 'Monsters']
    for bt, ws in zip(E['battles'], sheets):
        want = []
        for x in bt['monsters']:
            m = slim[x['id']]; t = m['tracker']; base = m.get('trackerName', m['name'])
            for i in range(1, x['count'] + 1):
                want.append((base if x['count'] == 1 else f'{base} {i}', t['ac'], t.get('dc'), t['hp']))
        got = {}
        for row in range(2, ws.max_row + 1):
            c = ws.cell(row, 3).value
            if c is not None:
                got[str(c).strip()] = (ws.cell(row, 4).value, ws.cell(row, 5).value, ws.cell(row, 6).value,
                               ws.cell(row, 2).value, ws.cell(row, 7).value)
        for n, ac, dc, hp in want:
            g = got.get(n)
            if not g:
                problems.append(f'{ws.title}: missing row {n}')
            elif (g[0], g[1], g[2]) != (ac, dc, hp):
                problems.append(f'{ws.title}: {n} has AC/DC/HP {g[:3]}, expected {(ac, dc, hp)}')
            elif not (str(g[3]).startswith('=') and str(g[4]).startswith('=')):
                problems.append(f'{ws.title}: {n} lacks formulas')
        got_lower = {k.lower() for k in got}
        for p in names:
            if p.lower() not in got_lower:
                problems.append(f'{ws.title}: player {p} missing')
    if len(sheets) != len(E['battles']):
        problems.append(f'{len(sheets)} sheets for {len(E["battles"])} battles')
    results = []
    for bt in E['battles']:
        xp, r = battle_report(M, bt['title'], [(x['id'], x['count']) for x in bt['monsters']], b, quiet=True)
        results.append((bt['title'], xp, r))
        print(f"{bt['title']}: {bt['xp']} ({r})")
    session_report(results, b, day)
    print('OK' if not problems else 'PROBLEMS:\n' + '\n'.join(problems))
    print(xlsx)
    return [xlsx]


# ---------- tracker (from an encounter-builder export) ----------
def cmd_tracker(a):
    ensure_openpyxl()
    M, P = load_monsters(), load_party()
    E = load_encounter(a.enc, M)
    if not E['battles']:
        sys.exit('No battles with monsters in ' + a.enc)
    names = canon_names(E.get('players') or P['default'], P)
    E['players'] = names
    session = re.sub(r'[<>:"/\\|?*]', '', E.get('session') or 'Encounter').strip() or 'Encounter'
    out = a.out or free_path(os.path.join(os.path.dirname(os.path.abspath(a.enc)), f'{session} - CombatTracker.xlsx'))
    work = os.path.join(HERE, '_work'); os.makedirs(work, exist_ok=True)
    enc_s = os.path.join(work, 'tracker-encounter.json')
    lib_s = write_library(M, work)
    try:
        with open(enc_s, 'w', encoding='utf-8') as f:
            json.dump(E, f, ensure_ascii=False, indent=1)
        run_step('build_tracker.py', [a.template, lib_s, enc_s, out, '--library', lib_s, '--spare', a.spare], out)
    finally:
        remove_quietly(enc_s, lib_s)
    try:
        b, day, _ = enc_budgets(E, names, P)
        results = []
        for bt in E['battles']:
            xp, r = battle_report(M, bt['title'], [(x['id'], x['count']) for x in bt['monsters']], b, quiet=True)
            results.append((bt['title'], xp, r))
            print(f"{bt['title']}: {nearest_label(xp, b)} ({r})")
        session_report(results, b, day)
    except SystemExit as e:  # the tracker is written; only the XP summary is skipped
        print(f'(no XP summary: {e})')
    print('wrote', out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    f = sp.add_parser('find', help='search the library')
    f.add_argument('--cr', help='e.g. 3 or 1/2-5')
    f.add_argument('--type', help='regex on type, e.g. undead|fiend')
    f.add_argument('--habitat', help='regex, e.g. forest|swamp')
    f.add_argument('--name', help='regex on name or id')
    f.add_argument('--move', help='fly, swim, burrow or climb')
    f.add_argument('--source', help='regex on source, e.g. srd|mm|ravenloft')
    f.add_argument('--text', help='regex on trait/action text, e.g. "Frightened|Grappled"')
    f.add_argument('--limit', type=int, default=40)
    f.set_defaults(fn=cmd_find)
    s = sp.add_parser('show', help='compact statblock')
    s.add_argument('ids', nargs='+'); s.add_argument('--full', action='store_true')
    s.set_defaults(fn=cmd_show)
    b = sp.add_parser('budget', help='XP check')
    b.add_argument('monsters', nargs='*', help='id:count')
    b.add_argument('--party', help='comma-separated names from party.json (default: party.json "default")')
    b.add_argument('--enc', help='check every battle in an encounter.json')
    b.set_defaults(fn=cmd_budget)
    d = sp.add_parser('build', help='make the xlsx tracker and verify it')
    d.add_argument('enc'); d.add_argument('outdir', nargs='?', help='default: the folder of the json')
    d.add_argument('--template', default=TEMPLATE)
    d.add_argument('--work', help='work folder (default: _work next to this script)')
    d.set_defaults(fn=cmd_build)
    t = sp.add_parser('tracker', help='combat tracker only, from an encounter-builder export')
    t.add_argument('enc'); t.add_argument('out', nargs='?')
    t.add_argument('--template', default=TEMPLATE)
    t.add_argument('--spare', type=int, default=12, help='empty rows for NPCs / extra monsters per battle')
    t.set_defaults(fn=cmd_tracker)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
