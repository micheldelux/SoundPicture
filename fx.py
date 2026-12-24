# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – plugin-insertek (VST3 és beépített effektek) és időnyújtás (Rubber Band).
Mindkettő a pedalboard csomagra épül (pip install pedalboard)."""
import base64, os, threading
from i18n import T
import numpy as np

try:
    import pedalboard as _pb
except Exception as _e:          # a program e nélkül is fut, csak plugin és időnyújtás nincs
    _pb = None
    IMPORT_ERROR = str(_e)
else:
    IMPORT_ERROR = None

N_INSERTS = 4

# beépített effektek: azonosító -> (felirat, osztály neve, paraméterek: (attribútum, felirat, min, max, alap, egység))
BUILTIN = {
    'gain': (T('Hangerő'), 'Gain', [('gain_db', T('Erősítés'), -40, 24, 0, 'dB')]),
    'hpf': (T('Mélyvágó (HPF)'), 'HighpassFilter', [('cutoff_frequency_hz', T('Vágás'), 20, 1000, 80, 'Hz')]),
    'lpf': (T('Magasvágó (LPF)'), 'LowpassFilter', [('cutoff_frequency_hz', T('Vágás'), 1000, 20000, 12000, 'Hz')]),
    'peak': (T('EQ sáv'), 'PeakFilter', [('cutoff_frequency_hz', T('Frekvencia'), 40, 16000, 1000, 'Hz'),
                                      ('gain_db', T('Erősítés'), -18, 18, 0, 'dB'), ('q', 'Q', 0.2, 10, 1.0, '')]),
    'lowshelf': (T('Mély polc'), 'LowShelfFilter', [('cutoff_frequency_hz', T('Frekvencia'), 40, 1000, 150, 'Hz'),
                                                ('gain_db', T('Erősítés'), -18, 18, 0, 'dB'), ('q', 'Q', 0.3, 3, 0.707, '')]),
    'highshelf': (T('Magas polc'), 'HighShelfFilter', [('cutoff_frequency_hz', T('Frekvencia'), 1000, 16000, 6000, 'Hz'),
                                                   ('gain_db', T('Erősítés'), -18, 18, 0, 'dB'), ('q', 'Q', 0.3, 3, 0.707, '')]),
    'comp': (T('Kompresszor'), 'Compressor', [('threshold_db', T('Küszöb'), -60, 0, -18, 'dB'), ('ratio', T('Arány'), 1, 20, 3, ':1'),
                                           ('attack_ms', 'Attack', 0.1, 100, 5, 'ms'), ('release_ms', 'Release', 5, 1000, 120, 'ms')]),
    'gate': (T('Zajzár'), 'NoiseGate', [('threshold_db', T('Küszöb'), -90, 0, -50, 'dB'), ('ratio', T('Arány'), 1, 20, 10, ':1'),
                                     ('attack_ms', 'Attack', 0.1, 50, 1, 'ms'), ('release_ms', 'Release', 5, 1000, 100, 'ms')]),
    'limiter': ('Limiter', 'Limiter', [('threshold_db', T('Küszöb'), -30, 0, -1, 'dB'), ('release_ms', 'Release', 5, 1000, 100, 'ms')]),
    'reverb': (T('Zengető'), 'Reverb', [('room_size', T('Teremméret'), 0, 1, 0.4, ''), ('damping', T('Csillapítás'), 0, 1, 0.5, ''),
                                     ('wet_level', T('Zengett'), 0, 1, 0.25, ''), ('dry_level', T('Száraz'), 0, 1, 0.8, ''),
                                     ('width', T('Szélesség'), 0, 1, 1.0, '')]),
    'delay': (T('Késleltetés'), 'Delay', [('delay_seconds', T('Idő'), 0.01, 2, 0.3, 's'), ('feedback', T('Visszacsatolás'), 0, 0.95, 0.3, ''),
                                       ('mix', T('Arány'), 0, 1, 0.3, '')]),
}


def available():
    return _pb is not None


class Slot:
    """Egy insert-hely: VST3 plugin vagy beépített effekt."""

    def __init__(self, kind, ident, name=None, params=None, state=None, bypass=False):
        self.kind = kind            # 'vst3' | 'builtin'
        self.ident = ident          # VST3: (fájl, pluginnév); beépített: azonosító
        self.name = name or (BUILTIN[ident][0] if kind == 'builtin' else os.path.basename(ident[0]))
        self.params = dict(params or {})
        self.state = state          # VST3: raw_state (bytes)
        self.bypass = bypass
        self.plugin = None
        self.error = None
        self.lock = threading.Lock()

    def __deepcopy__(self, memo):          # a visszavonás nem másolja a betöltött plugint
        return self

    def load(self):
        if _pb is None:
            self.error = T('pedalboard nincs telepítve'); return False
        try:
            if self.kind == 'builtin':
                label, cls, ps = BUILTIN[self.ident]
                p = getattr(_pb, cls)()
                for attr, _, lo, hi, dflt, _u in ps:
                    setattr(p, attr, float(self.params.get(attr, dflt)))
            else:
                path, pname = self.ident
                p = _pb.VST3Plugin(path, plugin_name=pname) if pname else _pb.VST3Plugin(path)
                if self.state:
                    try:
                        p.raw_state = self.state
                    except Exception:
                        pass
                self.name = pname or getattr(p, 'name', self.name)
            self.plugin = p
            self.error = None
            return True
        except Exception as e:
            self.plugin = None
            self.error = str(e)
            return False

    def set_param(self, attr, val):
        self.params[attr] = val
        if self.plugin is not None:
            setattr(self.plugin, attr, float(val))

    def snapshot_state(self):
        if self.kind == 'vst3' and self.plugin is not None:
            try:
                self.state = bytes(self.plugin.raw_state)
            except Exception:
                pass

    def process(self, x, rate):
        """x: (n, 2) float32 -> (n, 2) float32. A hangkártya-szálon fut."""
        p = self.plugin
        if p is None or self.bypass:
            return x
        with self.lock:
            y = p.process(np.ascontiguousarray(x.T), rate, reset=False)
        y = np.asarray(y, np.float32)
        if y.ndim == 1:
            y = np.stack([y, y])
        if y.shape[0] == 1:
            y = np.vstack([y, y])
        y = y[:2].T
        if len(y) < len(x):                    # a plugin késleltetése miatt rövidebb blokk
            y = np.vstack([np.zeros((len(x) - len(y), 2), np.float32), y])
        return y[:len(x)]

    def to_json(self):
        self.snapshot_state()
        return dict(kind=self.kind, ident=list(self.ident) if self.kind == 'vst3' else self.ident, name=self.name,
                    params=self.params, bypass=self.bypass,
                    state=base64.b64encode(self.state).decode('ascii') if self.state else None)

    @classmethod
    def from_json(cls, d):
        ident = tuple(d['ident']) if d['kind'] == 'vst3' else d['ident']
        st = base64.b64decode(d['state']) if d.get('state') else None
        s = cls(d['kind'], ident, d.get('name'), d.get('params'), st, d.get('bypass', False))
        s.load()
        return s


def run_chain(slots, x, rate):
    for s in slots:
        if s is not None:
            x = s.process(x, rate)
    return x


def chain_latency(slots):
    """A pluginlánc által jelzett késleltetés mintában (a beépített effekteké 0)."""
    n = 0
    for s in slots:
        if s is not None and s.plugin is not None and not s.bypass:
            try:
                n += int(getattr(s.plugin, 'reported_latency_samples', 0) or 0)
            except Exception:
                pass
    return n


def reset_all(slots):
    for s in slots:
        if s is not None and s.plugin is not None:
            try:
                with s.lock:
                    s.plugin.reset()
            except Exception:
                pass


def has_active(slots):
    return any(s is not None and s.plugin is not None and not s.bypass for s in slots)


# ---------- VST3 keresés
DEFAULT_DIRS = [r'C:\Program Files\Common Files\VST3']


def scan_vst3(dirs):
    """A .vst3 fájlok/csomagok listája (betöltés nélkül, gyors)."""
    out = []
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        for root, subdirs, files in os.walk(d):
            for name in list(subdirs) + files:
                if name.lower().endswith('.vst3'):
                    out.append(os.path.join(root, name))
                    if name in subdirs:
                        subdirs.remove(name)      # a csomag belsejébe nem megyünk
    return sorted(set(out), key=lambda p: os.path.basename(p).lower())


def plugin_names(path):
    """Egy .vst3 fájlban lévő pluginek (shell pluginoknál több is lehet)."""
    if _pb is None:
        return []
    try:
        return list(_pb.VST3Plugin.get_plugin_names_for_file(path))
    except Exception:
        return []


# ---------- időnyújtás
def time_stretch(x, rate, new_len):
    """x: (n, ch) float32 -> (new_len, ch), hangmagasság megtartásával (Rubber Band, kiváló minőség)."""
    if _pb is None:
        raise RuntimeError(T('Az időnyújtáshoz a pedalboard csomag kell (pip install pedalboard).'))
    n = len(x)
    factor = n / float(new_len)            # >1: gyorsabb (rövidebb), <1: lassabb (hosszabb)
    y = _pb.time_stretch(np.ascontiguousarray(x.T.astype(np.float32)), float(rate), stretch_factor=factor,
                         high_quality=True, transient_mode='crisp')
    y = np.asarray(y, np.float32).T
    if len(y) >= new_len:
        return y[:new_len]
    return np.vstack([y, np.zeros((new_len - len(y), y.shape[1]), np.float32)])


# ---------- VST3: paraméterek közvetlenül (gyors, a SoundPicture saját ablakához)
def raw_params(plugin):
    """[(név, objektum)] – a plugin automatizálható paraméterei (0–1 közötti nyers értékkel)."""
    try:
        return [(p.name, p) for p in plugin._parameters]
    except Exception:
        return []


# ---------- Windows: a plugin saját ablakának javítása (címsor, képernyőre hozás)
def fix_editor_window(timeout=4.0):
    """Háttérszálon: megkeresi a plugin-szerkesztő ablakát (JUCE), ad neki rendes címsort, ha nincs,
    és ha a képernyőn kívülre (pl. a címsora fölé) nyílt, a látható területre teszi – így mozgatható."""
    if os.name != 'nt':
        return
    import ctypes, time
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    pid = os.getpid()
    GWL_STYLE = -16
    WS_CAPTION, WS_SYSMENU, WS_MINIMIZEBOX, WS_CHILD = 0x00C00000, 0x00080000, 0x00020000, 0x40000000
    SWP_NOSIZE, SWP_NOZORDER, SWP_FRAMECHANGED, SWP_NOMOVE = 0x1, 0x4, 0x20, 0x2
    get_long = getattr(user32, 'GetWindowLongPtrW', user32.GetWindowLongW)
    set_long = getattr(user32, 'SetWindowLongPtrW', user32.SetWindowLongW)
    get_long.restype = ctypes.c_ssize_t; get_long.argtypes = [wintypes.HWND, ctypes.c_int]
    set_long.restype = ctypes.c_ssize_t; set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT), ('dwFlags', wintypes.DWORD)]
    done = set()

    def visit(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value != pid or not user32.IsWindowVisible(hwnd) or hwnd in done:
            return True
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if not buf.value.upper().startswith('JUCE'):
            return True
        done.add(hwnd)
        st = get_long(hwnd, GWL_STYLE)
        if not st & WS_CHILD and (st & WS_CAPTION) != WS_CAPTION:
            set_long(hwnd, GWL_STYLE, st | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
        r = wintypes.RECT(); user32.GetWindowRect(hwnd, ctypes.byref(r))
        mon = user32.MonitorFromWindow(hwnd, 2)              # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            w = mi.rcWork
            if r.top < w.top or r.left < w.left or r.top > w.bottom - 40 or r.left > w.right - 80:
                user32.SetWindowPos(hwnd, 0, w.left + 80, w.top + 80, 0, 0, SWP_NOSIZE | SWP_NOZORDER)
        return True
    cb = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(visit)

    def run():
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                user32.EnumWindows(cb, 0)
            except Exception:
                return
            time.sleep(0.25)
    threading.Thread(target=run, daemon=True).start()
