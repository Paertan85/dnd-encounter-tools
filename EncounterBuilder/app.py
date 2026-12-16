"""Encounter Builder as a desktop app: encounter-builder.html in its own window, with an "Excel tracker" button
that writes the Excel combat tracker directly (no export / drag onto a .bat).
Start it with "Encounter Builder.exe" (made by build_exe.bat), "Encounter Builder.bat" in this folder, or: python app.py
The same program started as "Combat Tracker.exe" (or with --tracker) is the Combat Tracker (combat-tracker.html):
a separate program with its own window, address and saved state. It opens encounter .json files.
Needs pywebview and openpyxl (kept in _lib next to this script; packed inside the exe)."""
import argparse, contextlib, io, json, os, shutil, socket, sys, threading

FROZEN = getattr(sys, 'frozen', False)
# ROOT: the tools folder with encounter-builder.html; the exe sits there, this script one level below it
ROOT = os.path.dirname(os.path.abspath(sys.executable)) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'EncounterBuilder')  # data: monsters.json, party.json, template, _work
DATA = os.path.join(HERE, '_appdata')          # settings and the browser's saved state (not on C: if the tools aren't)
SETTINGS = os.path.join(DATA, 'settings.json')
TRACKER_MODE = '--tracker' in sys.argv or (FROZEN and 'tracker' in os.path.basename(sys.executable).lower())
APP_NAME = 'Combat Tracker' if TRACKER_MODE else 'Encounter Builder'
PAGE = 'combat-tracker.html' if TRACKER_MODE else 'encounter-builder.html'
PORT = 42919 if TRACKER_MODE else 42917        # fixed: the page's saved state (localStorage) belongs to this address
CTRL_PORT = PORT + 1                           # a second start asks the program that is already open to come forward
STORAGE = os.path.join(DATA, 'tracker-webview' if TRACKER_MODE else 'webview')   # each program its own browser data
if FROZEN:
    # a windowed exe has no console: send output and errors to a log file instead of nowhere
    os.makedirs(DATA, exist_ok=True)
    sys.stdout = sys.stderr = open(os.path.join(DATA, 'tracker.log' if TRACKER_MODE else 'app.log'), 'w', encoding='utf-8', buffering=1)
else:
    sys.path.insert(0, os.path.join(HERE, '_lib'))
    sys.path.insert(0, HERE)

import webview  # noqa: E402
import encounter  # noqa: E402


def load_settings():
    try:
        with open(SETTINGS, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(s):
    os.makedirs(DATA, exist_ok=True)
    with open(SETTINGS, 'w', encoding='utf-8') as f:
        json.dump(s, f, ensure_ascii=False, indent=1)


def safe_name(text, default):
    return ''.join(c for c in str(text or '') if c not in '<>:"/\\|?*').strip() or default


# Kept off the Api object on purpose. pywebview runs whatever dotted name the page sends ("a.b.c") by walking
# getattr from the Api object, underscore names included, so anything stored on it is reachable from page
# script: the window leads to its modules and os, and the allow-list could be added to. At module level they
# are only in the methods' __globals__, a dict, which getattr can't walk into.
_window = None            # this program's one window
_lock = threading.Lock()  # one build at a time (stdout is redirected for the whole process)
_made = set()             # files this app wrote; only these can be opened from the page
_geo = {}                 # the window's state ('state', 'shown'); for the tracker also its position and size
_pending = []             # encounter files to open in the tracker once its page has loaded
_loaded = threading.Event()


def _on_screen(x, y):
    try:
        return any(s.x <= x < s.x + s.width and s.y <= y < s.y + s.height for s in webview.screens)
    except Exception:
        return False


def _moved(x, y):
    if x > -30000 and _geo.get('state') != 'min':  # a minimized window sits at -32000
        _geo.update(x=x, y=y)


def _resized(w, h):
    if _geo.get('state') == 'normal' and w > 200 and h > 150:
        _geo.update(width=w, height=h)


def _state(s):
    def handler():
        if s != 'min':
            _geo['shown'] = s       # what to go back to after minimizing
        _geo['state'] = s
    return handler


def _tracker_closed():
    st = load_settings()
    st['tracker'] = {k: _geo[k] for k in ('x', 'y', 'width', 'height') if k in _geo}
    st['tracker']['maximized'] = _geo.get('shown') == 'max'
    st.pop('tracker_open', None)   # from when the tracker was a window of the Encounter Builder
    save_settings(st)


def to_front():
    """Bring the window back from minimized (to maximized again if it was) and in front of the others."""
    if _geo.get('state') == 'min':
        _window.restore()
        if _geo.get('shown') == 'max':
            _window.maximize()
    _window.show()
    _window.on_top = True   # to the front, then a normal window again
    _window.on_top = False


def make_window():
    """The Encounter Builder, or the Combat Tracker where it was last time (on its own screen)."""
    global _window
    # given as a file, so the built-in server serves the tools folder (the page and EncounterBuilder/*.json)
    url = os.path.join(ROOT, PAGE)
    if TRACKER_MODE:
        st = load_settings().get('tracker') or {}
        kw = {'width': st.get('width') or 1400, 'height': st.get('height') or 800, 'min_size': (700, 400)}
        if 'x' in st and 'y' in st and _on_screen(st['x'] + 60, st['y'] + 30):  # that screen is still connected
            kw.update(x=st['x'], y=st['y'])
        _geo.update(st)
        _geo['state'] = _geo['shown'] = 'max' if st.get('maximized') else 'normal'
        # js_api: the tracker gets the library from Python too (private files and my-monsters.json included)
        _window = webview.create_window(APP_NAME, url, js_api=Api(), maximized=bool(st.get('maximized')), text_select=True, **kw)
        _window.events.moved += _moved
        _window.events.resized += _resized
        _window.events.closed += _tracker_closed
        _window.events.loaded += _page_loaded
    else:
        _geo['state'] = _geo['shown'] = 'normal'
        _window = webview.create_window(APP_NAME, url, js_api=Api(), width=1500, height=950, min_size=(900, 600),
                                        text_select=True)
    _window.events.maximized += _state('max')
    _window.events.minimized += _state('min')
    _window.events.restored += _state('normal')


def _page_loaded():
    _loaded.set()
    while _pending:
        open_in_tracker(_pending.pop(0))


def open_in_tracker(path):
    """Hand an encounter .json (dropped on Combat Tracker.exe) to the tracker page, which asks what to make of it."""
    if not _loaded.is_set():
        _pending.append(path)
        return
    try:
        if os.path.getsize(path) > 5_000_000:
            raise ValueError('too big for an encounter file')
        with open(path, encoding='utf-8-sig') as f:
            text = f.read()
    except (OSError, ValueError, UnicodeDecodeError) as e:
        message(f'Could not read {path}:\n{e}')
        return
    _window.evaluate_js(f'openEncounterText({json.dumps(text)}, {json.dumps(os.path.basename(path))})')


def _listen(srv):
    """Another start of this program while it is open: come to the front (and open the file it was given) instead."""
    while True:
        try:
            c, _ = srv.accept()
            with c:
                c.settimeout(2)
                data = b''
                while len(data) < 8192:
                    chunk = c.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            cmd, _, arg = data.decode('utf-8', 'ignore').partition('\n')
            if cmd == 'front' and _window is not None:
                to_front()
                if arg and TRACKER_MODE:
                    open_in_tracker(arg)
        except Exception:
            import traceback
            traceback.print_exc()


def hand_off(path=''):
    """Ask the copy of this program that is already open to come forward. False: none of ours is listening."""
    try:
        with socket.create_connection(('127.0.0.1', CTRL_PORT), timeout=2) as s:
            s.sendall(('front\n' + path).encode('utf-8'))
        return True
    except OSError:
        return False


def _startup(srv):
    if srv is not None:
        threading.Thread(target=_listen, args=(srv,), daemon=True).start()


def start_tracker(path=''):
    """Start the Combat Tracker as its own program (an open one comes to the front instead), with an encounter
    file to open, the same way as a file dropped on Combat Tracker.exe."""
    import subprocess
    if FROZEN:
        exe = os.path.join(ROOT, 'Combat Tracker.exe')
        cmd = [exe] if os.path.exists(exe) else [sys.executable, '--tracker']
    else:
        cmd = [sys.executable, os.path.abspath(__file__), '--tracker']
    if path:
        cmd.append(path)
    # a onefile exe starting another one: without this the new one would reuse this one's unpacked files
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    subprocess.Popen(cmd, cwd=ROOT, env=env, close_fds=True)


MY_MONSTERS = 'my-monsters.json'


def my_monsters_path():
    """Where ✎ Edit saves your own monsters: my-monsters.json in a private folder. An existing one is kept where it is;
    a new one goes in the Statblocks Files folder if there is one (it survives deleting the clone), else in private."""
    for d in encounter.PRIVATE_DIRS:
        p = os.path.join(d, MY_MONSTERS)
        if os.path.exists(p):
            return p
    outside = encounter.PRIVATE_DIRS[-1]
    return os.path.join(outside if os.path.isdir(outside) else encounter.PRIVATE_DIRS[0], MY_MONSTERS)


def pick_folder(start):
    r = _window.create_file_dialog(webview.FileDialog.FOLDER, directory=start or '')
    return (r[0] if isinstance(r, (list, tuple)) else r) if r else None


class Api:
    """Called from the page as window.pywebview.api.<name>(...); each call returns a plain dict.
    Holds no state: see _window above."""

    def monsters(self):
        """The monster library as text: the SRD monsters.json plus the monster files in the private folders
        (see encounter.PRIVATE_DIRS). The pages ask for it here because the built-in server only serves the tools folder."""
        try:
            used = []
            text = json.dumps(encounter.load_monsters(used=used), ensure_ascii=False)
            extra = len([p for p in used if p != encounter.SRD_PATH])
            return {'ok': True, 'text': text, 'path': 'monsters.json' + (f' + {extra} private file{"s" * (extra != 1)}' if extra else '')}
        except Exception as e:  # noqa: BLE001 - the page shows the error and falls back to monsters.json
            return {'ok': False, 'error': str(e)}

    def spells(self):
        """The spell list as text: the SRD spells.json plus the spell files in the private folders (any .json with
        a "spells" list, e.g. spells-ddb.json from import_spells.py --ddb). For the same id a private spell wins."""
        try:
            with open(os.path.join(HERE, 'spells.json'), encoding='utf-8-sig') as f:
                data = json.load(f)
            by_id = {s['id']: s for s in data['spells']}
            extra = 0
            for path in encounter.monster_files()[1:]:
                try:
                    with open(path, encoding='utf-8-sig') as f:
                        d = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(d, dict) and isinstance(d.get('spells'), list):
                    by_id.update({s['id']: s for s in d['spells'] if isinstance(s, dict) and 'id' in s})
                    extra += 1
            data['spells'] = sorted(by_id.values(), key=lambda s: s['name'].lower())
            return {'ok': True, 'text': json.dumps(data, ensure_ascii=False), 'files': extra}
        except Exception as e:  # noqa: BLE001 - the page falls back to fetching spells.json
            return {'ok': False, 'error': str(e)}

    def save_my_monster(self, mid, entry):
        """✎ Edit in the Encounter Builder: save one of your own monsters in my-monsters.json (entry None: delete it).
        The file is a normal private monster file, so the tools read it with the rest of the library."""
        mid = str(mid or '').strip()
        if not mid or mid.startswith('_') or len(mid) > 120:
            return {'ok': False, 'error': 'Not a valid monster id.'}
        if entry is not None:
            if not (isinstance(entry, dict) and entry.get('name') and isinstance(entry.get('sections'), list)):
                return {'ok': False, 'error': 'That is not a monster.'}
            if len(json.dumps(entry)) > 500_000:
                return {'ok': False, 'error': 'That monster is too big to save.'}
        path = my_monsters_path()
        try:
            data = {}
            if os.path.exists(path):
                with open(path, encoding='utf-8-sig') as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    return {'ok': False, 'error': f'{path} is not a monster file. Move it away, then save again.'}
            if entry is None:
                data.pop(mid, None)
            else:
                data[mid] = entry
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)   # all or nothing: a crash never leaves half a file
        except (OSError, ValueError) as e:
            return {'ok': False, 'error': f'Could not save {path}: {e}'}
        return {'ok': True, 'path': path}

    def build(self, enc):
        """Build '<session> - CombatTracker.xlsx' in a folder the user picks."""
        if not isinstance(enc, dict) or not enc.get('battles'):
            return {'ok': False, 'report': 'Add some monsters first.'}
        st = load_settings()
        folder = pick_folder(st.get('outdir') or os.path.expanduser('~\\Documents'))
        if not folder:
            return {'cancelled': True}
        st['outdir'] = folder
        save_settings(st)
        work = os.path.join(HERE, '_work')
        os.makedirs(work, exist_ok=True)
        enc_path = os.path.join(work, 'app-encounter.json')
        buf, files, ok = io.StringIO(), None, False
        with _lock:
            try:
                with open(enc_path, 'w', encoding='utf-8') as f:
                    json.dump(enc, f, ensure_ascii=False, indent=1)
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    files = encounter.cmd_build(argparse.Namespace(enc=enc_path, outdir=folder,
                                                                    template=encounter.TEMPLATE, work=None))
                ok = True
            except SystemExit as e:
                if e.code not in (None, 0):
                    buf.write(('\n' if buf.getvalue() else '') + str(e.code))
            except Exception as e:  # never leave the page waiting
                buf.write(f'\nUnexpected error: {e!r}')
            finally:
                encounter.remove_quietly(enc_path)
        report = buf.getvalue().strip()
        if not ok:
            return {'ok': False, 'report': report}
        files = [os.path.abspath(p) for p in files]
        _made.update(files)
        _made.add(os.path.abspath(folder))
        # drop the report lines that only name the written files ("path" or "wrote path"): the page shows buttons
        lines = [ln for ln in report.splitlines()
                 if os.path.abspath(ln.strip().removeprefix('wrote ').strip()) not in files]
        return {'ok': 'PROBLEMS' not in report, 'report': '\n'.join(lines), 'folder': os.path.abspath(folder),
                'files': [{'path': p, 'name': os.path.basename(p)} for p in files]}

    def open_tracker(self, enc_text=None):
        """Start the Combat Tracker (its own program), or bring it to the front. With enc_text (the encounter as
        JSON text) it gets the encounter too and asks which battles to make sheets of. The two programs keep
        separate saved state, so it goes over as a file in _appdata."""
        if not os.path.exists(os.path.join(ROOT, 'combat-tracker.html')):
            return {'ok': False, 'error': 'combat-tracker.html is missing next to encounter-builder.html.'}
        path = ''
        try:
            if enc_text:
                if not isinstance(enc_text, str) or len(enc_text) > 5_000_000:
                    return {'ok': False, 'error': 'That encounter is too big to send to the Combat Tracker.'}
                os.makedirs(DATA, exist_ok=True)
                path = os.path.join(DATA, 'to-tracker.encounter.json')
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(enc_text)
            start_tracker(path)
        except OSError as e:
            return {'ok': False, 'error': f'Could not start the Combat Tracker: {e}'}
        return {'ok': True}

    def open_path(self, path):
        """Open a built file or its folder in Windows (Explorer, Excel)."""
        p = os.path.abspath(str(path))
        if p not in _made or not os.path.exists(p):
            return {'ok': False}
        os.startfile(p)
        return {'ok': True}

    def save_encounter(self, text, name):
        """Native Save dialog for "Export JSON…"."""
        st = load_settings()
        r = _window.create_file_dialog(webview.FileDialog.SAVE, directory=st.get('encdir') or st.get('outdir') or '',
                                            save_filename=safe_name(name, 'encounter.encounter.json'),
                                            file_types=('Encounter JSON (*.json)',))
        path = (r[0] if isinstance(r, (list, tuple)) else r) if r else None
        if not path:
            return {'cancelled': True}
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
        except OSError as e:
            return {'ok': False, 'error': f'Could not save {path}: {e.strerror}'}
        st['encdir'] = os.path.dirname(path)
        save_settings(st)
        return {'ok': True, 'path': path}


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False


def message(text):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40)


def build_dropped(enc_path, show=True):
    """An encounter .json dropped on the exe (or given on the command line): build the Excel tracker
    next to it, like make_tracker.bat, and show the summary."""
    buf, ok = io.StringIO(), False
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            encounter.cmd_build(argparse.Namespace(enc=enc_path, outdir=None, template=encounter.TEMPLATE, work=None))
        ok = 'PROBLEMS' not in buf.getvalue()
    except SystemExit as e:
        if e.code not in (None, 0):
            buf.write(('\n' if buf.getvalue() else '') + str(e.code))
    except Exception as e:  # a broken file: say so in the message box
        buf.write(('\n' if buf.getvalue() else '') + f'Unexpected error: {e!r}')
    report = buf.getvalue().strip()
    print(report)
    if show:
        message(('Done.\n\n' if ok else 'Something went wrong:\n\n') + report)
    return ok


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if args and not TRACKER_MODE:   # an encounter .json dropped on Encounter Builder.exe: build its files
        sys.exit(0 if build_dropped(args[0], show='--no-dialog' not in sys.argv) else 1)
    path = os.path.abspath(args[0]) if args else ''   # dropped on Combat Tracker.exe: open it there
    missing = [p for p in (os.path.join(ROOT, PAGE), encounter.SRD_PATH) if not os.path.exists(p)]
    if missing:
        message('Missing:\n' + '\n'.join(missing) + '\n\nPut "%s" in the tools folder, next to '
                '%s and the EncounterBuilder folder.' % (os.path.basename(sys.executable), PAGE))
        return
    # The control port is the lock: only one copy gets it, even when two start at once (a double-click on the
    # slow one-file exe). A second start hands its file to the open one, which comes to the front, and stops.
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        srv.bind(('127.0.0.1', CTRL_PORT))
        srv.listen(4)
    except OSError:
        srv.close()
        if not hand_off(path):
            message('%s is already open (or another program uses port %d).' % (APP_NAME, CTRL_PORT))
        return
    if not port_free(PORT):
        srv.close()
        message('Another program uses port %d, so %s can\'t start. Close it and try again.' % (PORT, APP_NAME))
        return
    make_window()
    if path:
        open_in_tracker(path)   # waits for the page
    os.makedirs(DATA, exist_ok=True)
    # Empty the browser's file cache so edits to the page and the monster JSON files show up
    # on the next start. Local Storage (encounters, settings) lives elsewhere and is kept.
    for c in ('Cache', 'Code Cache'):
        shutil.rmtree(os.path.join(STORAGE, 'EBWebView', 'Default', c), ignore_errors=True)
    webview.start(_startup, (srv,), http_server=True, http_port=PORT, private_mode=False, storage_path=STORAGE,
                  debug='--debug' in sys.argv)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        message(APP_NAME + ' could not start:\n\n' + traceback.format_exc(limit=3)
                + ('\nDetails: ' + os.path.join(DATA, 'tracker.log' if TRACKER_MODE else 'app.log') if FROZEN else ''))
