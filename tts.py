# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – gépi felolvasás a meglévő Hangoskönyv-felolvasó hangmotorjaival (Piper, XTTS v2, VoxCPM).

A felolvasó saját Pythonja (venv) futtatja a hangkep_tts.py hídszkriptet, így a SoundPicture Pythonjának
nem kell a hangmotorokat tartalmaznia (a motorok Python 3.11–3.13-at igényelnek)."""
import glob, json, os, subprocess, sys, threading
from i18n import T
import hkpaths

DEFAULT_DIRS = [os.path.join(os.path.expanduser('~'), 'Hangoskonyv-felolvaso', 'Hangoskonyv')]

ENGINES = [('piper', 'Piper – gyors, ingyenes (MIT licenc), gépiesebb'),
           ('xtts', 'XTTS v2 – legtermészetesebb, hangklónozás (csak nem kereskedelmi célra)'),
           ('voxcpm', 'VoxCPM2 magyar – kísérleti (Apache-2.0)')]


def python_of(d):
    for p in (os.path.join(d, 'venv', 'Scripts', 'python.exe'), os.path.join(d, 'venv', 'bin', 'python')):
        if os.path.isfile(p):
            return p
    return None


def valid(d):
    return bool(d) and os.path.isfile(os.path.join(d, 'core', 'motorok.py')) and python_of(d) is not None


def find(settings):
    d = str(settings.value('tts/dir', '') or '')
    if valid(d):
        return d
    for d in DEFAULT_DIRS:
        if valid(d):
            return d
    return None


def bridge_script():
    p = os.path.join(hkpaths.RES_DIR, 'hangkep_tts.py')
    if not os.path.isfile(p):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hangkep_tts.py')
    return p


def voices(d):
    return sorted(glob.glob(os.path.join(d, 'hangok', 'piper', '*.onnx')))


_eng_cache = {}


def engines_available(d):
    """Mely hangmotorok vannak telepítve a felolvasó környezetében."""
    if d in _eng_cache:
        return _eng_cache[d]
    py = python_of(d)
    code = ("import importlib.util as u, json; "
            "print(json.dumps({k: bool(u.find_spec(m)) for k, m in (('piper','piper'),('xtts','TTS'),('voxcpm','voxcpm'))}))")
    try:
        r = subprocess.run([py, '-I', '-c', code], capture_output=True, text=True, timeout=60, **_noconsole())
        res = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        res = {'piper': True, 'xtts': False, 'voxcpm': False}
    _eng_cache[d] = res
    return res


def _noconsole():
    if sys.platform == 'win32':
        return dict(creationflags=0x08000000)          # CREATE_NO_WINDOW
    return {}


def run(d, job, progress=None, cancel=None):
    """A hídszkript futtatása. Vissza: az eredmény (dict). progress(f, szöveg)."""
    os.makedirs(os.path.dirname(job['out']), exist_ok=True)
    job = dict(job, felolvaso_dir=d)
    jp = job['out'] + '.job.json'
    json.dump(job, open(jp, 'w', encoding='utf-8'), ensure_ascii=False)
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    p = subprocess.Popen([python_of(d), '-I', bridge_script(), jp], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding='utf-8', errors='replace', cwd=d, env=env, **_noconsole())
    err, done, trace = None, None, []
    killer = None
    if cancel:
        def watch():
            import time
            while p.poll() is None:
                if cancel():
                    p.kill(); return
                time.sleep(0.2)
        killer = threading.Thread(target=watch, daemon=True); killer.start()
    for line in p.stdout:
        line = line.rstrip('\n')
        if line.startswith('PROG '):
            parts = line.split(' ', 3)
            try:
                k, n = int(parts[1]), int(parts[2])
                if progress:
                    progress(k / max(1, n), parts[3] if len(parts) > 3 else '')
            except ValueError:
                pass
        elif line.startswith('ERR '):
            err = line[4:]
        elif line.startswith('DONE '):
            done = line[5:]
        elif line.strip():
            trace.append(line)
    p.wait()
    try:
        os.remove(jp)
    except OSError:
        pass
    if cancel and cancel():
        raise RuntimeError('cancel')
    if err or not done:
        raise RuntimeError((err or T('A felolvasó leállt.')) + ('\n\n' + '\n'.join(trace[-8:]) if trace else ''))
    res = json.load(open(done, encoding='utf-8'))
    try:
        os.remove(done)
    except OSError:
        pass
    return res
