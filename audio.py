# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – hangfájlok (memóriába leképezve), hullámforma-csúcsok és a lejátszó motor."""
import os, struct, threading, hashlib, math
from i18n import T
import numpy as np

PEAK_BLOCK = 256
AUDIO_EXT = ('.wav', '.bwf', '.aif', '.aiff', '.aifc')


class AudioFile:
    """WAV olvasása memóriatérképpel (16/24/32 bit egész, 32 bit lebegőpontos), mono vagy több csatorna."""

    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            h = f.read(12)
            if h[:4] == b'FORM' and h[8:12] in (b'AIFF', b'AIFC'):
                self._aiff(f, h[8:12] == b'AIFC'); return
            if h[:4] not in (b'RIFF', b'RF64') or h[8:12] != b'WAVE':
                raise ValueError(T('Nem WAV fájl: ') + path)
            fmt = None; ds64 = None
            while True:
                ch = f.read(8)
                if len(ch) < 8:
                    raise ValueError(T('Nincs hanganyag: ') + path)
                cid, sz = ch[:4], struct.unpack('<I', ch[4:])[0]
                if cid == b'ds64':
                    d = f.read(sz); ds64 = struct.unpack_from('<QQ', d, 0)[1]; continue
                if cid == b'fmt ':
                    d = f.read(sz + (sz & 1)); fmt = struct.unpack_from('<HHIIHH', d, 0)
                    if fmt[0] == 0xFFFE and len(d) >= 26:
                        fmt = (struct.unpack_from('<H', d, 24)[0],) + fmt[1:]
                    continue
                if cid == b'data':
                    if sz == 0xFFFFFFFF and ds64:
                        sz = ds64
                    self.offset = f.tell(); size = sz
                    break
                f.seek(sz + (sz & 1), 1)
        tag, self.channels, self.rate, _, align, bits = fmt
        self.bits, self.float = bits, (tag == 3)
        self.width = align // self.channels
        fsize = os.path.getsize(path)
        size = min(size, fsize - self.offset)
        self.frames = size // align
        if self.width == 3:
            self.mm = np.memmap(path, np.uint8, 'r', self.offset, self.frames * align).reshape(self.frames, self.channels, 3)
        else:
            dt = {2: '<i2', 4: '<f4' if self.float else '<i4', 1: 'u1', 8: '<f8'}[self.width]
            self.mm = np.memmap(path, dt, 'r', self.offset, self.frames * self.channels).reshape(self.frames, self.channels)

    def _aiff(self, f, aifc):
        """AIFF / AIFC (NONE, sowt, fl32) olvasása – Pro Tools / Mac exportokhoz."""
        comm = ssnd = None
        comp = b'NONE'
        while True:
            ch = f.read(8)
            if len(ch) < 8:
                break
            cid, sz = ch[:4], struct.unpack('>I', ch[4:])[0]
            if cid == b'COMM':
                d = f.read(sz + (sz & 1))
                nch, nfr, bits = struct.unpack_from('>hIh', d, 0)
                b = d[8:18]
                exp = ((b[0] & 0x7f) << 8) | b[1]; mant = int.from_bytes(b[2:10], 'big')
                rate = int(round(mant * 2.0 ** (exp - 16383 - 63)))
                if aifc and len(d) >= 22:
                    comp = d[18:22]
                comm = (nch, nfr, bits, rate)
                continue
            if cid == b'SSND':
                off, _bs = struct.unpack('>II', f.read(8))
                ssnd = f.tell() + off
                break
            f.seek(sz + (sz & 1), 1)
        if not comm or ssnd is None:
            raise ValueError(T('Hiányos AIFF: ') + self.path)
        nch, nfr, bits, rate = comm
        self.channels, self.rate, self.bits = nch, rate, bits
        self.float = comp in (b'fl32', b'FL32')
        little = comp == b'sowt'
        self.width = (bits + 7) // 8
        self.offset = ssnd
        avail = (os.path.getsize(self.path) - ssnd) // (self.width * nch)
        self.frames = min(nfr, avail)
        e = '<' if little else '>'
        if self.width == 3:
            raw = np.memmap(self.path, np.uint8, 'r', ssnd, self.frames * nch * 3).reshape(self.frames, nch, 3)
            self.mm = raw if little else raw[..., ::-1]
        else:
            dt = {2: e + 'i2', 4: e + ('f4' if self.float else 'i4'), 1: 'i1'}[self.width]
            self.mm = np.memmap(self.path, dt, 'r', ssnd, self.frames * nch).reshape(self.frames, nch)
        self.aiff8 = self.width == 1

    def read(self, start, n):
        """n mintakeret float32-ben (n, csatorna); a fájlon kívül csend."""
        out = np.zeros((n, self.channels), np.float32)
        a, b = max(start, 0), min(start + n, self.frames)
        if b <= a:
            return out
        x = self.mm[a:b]
        if self.width == 3:
            x = x.astype(np.int32)
            v = (x[..., 0] | (x[..., 1] << 8) | (x[..., 2] << 16))
            v = np.where(v & 0x800000, v - 0x1000000, v)
            out[a - start:b - start] = v * (1.0 / 8388608)
        elif self.width == 2:
            out[a - start:b - start] = x * (1.0 / 32768)
        elif self.width == 1:
            if getattr(self, 'aiff8', False):
                out[a - start:b - start] = x.astype(np.float32) / 128
            else:
                out[a - start:b - start] = (x.astype(np.float32) - 128) / 128
        elif self.float:
            out[a - start:b - start] = x
        else:
            out[a - start:b - start] = x * (1.0 / 2147483648)
        return out


_files, _lock = {}, threading.Lock()


def key(path):
    """Egységes kulcs egy fájlhoz (Windowson a / és \\ meg a kis/nagybetű nem számít)."""
    return os.path.normcase(os.path.abspath(path)) if path else path


def get_file(path):
    with _lock:
        k = key(path)
        f = _files.get(k)
        if f is None and path and os.path.isfile(path):
            try:
                f = _files[k] = AudioFile(path)
            except Exception as e:
                print(T('Hiba a fájl megnyitásakor:'), path, e)
                _files[k] = None
        return f


def release_file(path):
    """A memóriatérkép elengedése (Windowson enélkül a fájl nem törölhető)."""
    import gc
    with _lock:
        f = _files.pop(key(path), None)
    _peaks.pop(key(path), None)
    _peaks_lr.pop(key(path), None)
    if f is not None:
        f.mm = None                     # az utolsó hivatkozás eltűnésekor a numpy lezárja a leképezést
        del f
    gc.collect()


def to_recycle_bin(path):
    """Windowson a Lomtárba helyez (visszaállítható), máshol töröl."""
    if os.name != 'nt':
        os.remove(path); return
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR), ('pTo', wintypes.LPCWSTR),
                    ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL), ('hNameMappings', ctypes.c_void_p),
                    ('lpszProgressTitle', wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3                                         # FO_DELETE
    op.pFrom = os.path.abspath(path) + '\0'             # dupla nullával zárva
    op.fFlags = 0x40 | 0x10 | 0x4 | 0x400               # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if r != 0 or op.fAnyOperationsAborted:
        raise OSError(T('Lomtárba helyezés sikertelen (kód %d)') % r)


def cache_dir():
    import hkpaths
    d = os.path.join(hkpaths.data_dir(), 'peaks')
    os.makedirs(d, exist_ok=True)
    return d


_peaks = {}
_peaks_lr = {}


def _blockpk(x):
    """(min, max) PEAK_BLOCK mintánként egy egycsatornás jelre."""
    nb = (len(x) + PEAK_BLOCK - 1) // PEAK_BLOCK
    pk = np.zeros((nb, 2), np.float32)
    m = len(x) // PEAK_BLOCK * PEAK_BLOCK
    if m:
        y = x[:m].reshape(-1, PEAK_BLOCK)
        pk[:m // PEAK_BLOCK, 0] = y.min(1); pk[:m // PEAK_BLOCK, 1] = y.max(1)
    if m < len(x):
        pk[-1] = (x[m:].min(), x[m:].max())
    return pk


def peaks(path):
    """(min, max) blokkonként, a csatornák átlagából. Lemezen gyorsítótárazva.
    Sztereó fájlnál a bal és jobb csatorna külön is elkészül (peaks_lr) a kétsávos kirajzoláshoz."""
    k = key(path)
    if k in _peaks:
        return _peaks[k]
    af = get_file(path)
    if af is None:
        return None
    st = os.stat(path)
    h = hashlib.md5(('%s|%d|%d' % (k, st.st_size, int(st.st_mtime))).encode()).hexdigest()
    cp = os.path.join(cache_dir(), h + '.npy')
    cl = os.path.join(cache_dir(), h + '_lr.npy')
    stereo = af.channels >= 2
    if os.path.isfile(cp) and (not stereo or os.path.isfile(cl)):
        try:
            pk = np.load(cp)
            if stereo:
                _peaks_lr[k] = np.load(cl)
            _peaks[k] = pk; return pk
        except Exception:
            pass
    nb = (af.frames + PEAK_BLOCK - 1) // PEAK_BLOCK
    pk = np.zeros((nb, 2), np.float32)
    lr = np.zeros((nb, 4), np.float32) if stereo else None
    step = PEAK_BLOCK * 4096
    for s in range(0, af.frames, step):
        xx = af.read(s, min(step, af.frames - s))
        blk = s // PEAK_BLOCK
        y = _blockpk(xx.mean(axis=1))
        pk[blk:blk + len(y)] = y
        if stereo:
            lr[blk:blk + len(y), 0:2] = _blockpk(xx[:, 0])
            lr[blk:blk + len(y), 2:4] = _blockpk(xx[:, 1])
    try:
        np.save(cp, pk)
        if stereo:
            np.save(cl, lr)
    except Exception:
        pass
    if stereo:
        _peaks_lr[k] = lr
    _peaks[k] = pk
    return pk


def cached_peaks(path):
    """A már kiszámolt hullámforma (rajzoláshoz), vagy None."""
    return _peaks.get(key(path)) if path else None


def cached_peaks_lr(path):
    """Sztereó fájlnál a bal és jobb csatorna hullámformája: (n, 4) = Lmin, Lmax, Rmin, Rmax; különben None."""
    return _peaks_lr.get(key(path)) if path else None


def forget(path):
    """Egy újraírt fájl gyorsítótárainak törlése."""
    with _lock:
        _files.pop(key(path), None)
    _peaks.pop(key(path), None)


def any_solo(project):
    """Van-e szólózott sáv (az inaktív sávok nem számítanak)."""
    return any(t.solo and not getattr(t, 'inactive', False) for t in project.tracks)


class Mixer:
    """A projekt keverése a hangkártya kimeneteire.
    Minden sáv vagy a Master buszra megy (panorámával, master faderrel), vagy közvetlenül egy kimenetre / kimenetpárra.
    A jel útja: szegmens (hangerő, fade) -> pluginek -> fader -> panoráma -> kimenet (mint a Cubase-ben)."""

    def __init__(self, project, export=False):
        self.master_out = (0, 1)        # a Master busz fizikai kimenetpárja (0-tól számozva)
        self.export = export            # kevert export: minden sáv a sztereó buszra (a közvetlen kimenetesek is)
        self.prefader = False           # bounce: a sáv jele a pluginek után, a fader és a panoráma előtt
        self.xfade_ms = 3.0             # automatikus mini-áttűnés a vágásoknál (0 = ki)
        self.meter_q = None             # élő hangerőmérő: ide kerülnek a master busz blokkjai (collections.deque)
        self.set_project(project)

    def set_project(self, project):
        self.project = project
        self._ver = -1
        self._items = []
        self.levels = {}        # sáv -> csúcsszint (a kijelző olvassa és nullázza)

    def outputs_used(self):
        s = set(self.master_out)
        for t in self.project.tracks:
            o = getattr(t, 'out', 'M')
            if o != 'M' and t.parts and not getattr(t, 'inactive', False):
                s.update(o)
        return sorted(s)

    def _rebuild(self):
        pr = self.project
        solo = any_solo(pr)
        items = []
        self._bal = {}          # sáv -> (a sztereó jel (bal, jobb) erősítése faderrel együtt, a mono anyag szintje a pluginek előtt)
        for ti, t in enumerate(pr.tracks):
            if getattr(t, 'inactive', False) or t.mute or (solo and not t.solo):
                continue
            out = getattr(t, 'out', 'M')
            if out == 'M' or len(out) == 2:
                th = (max(-1.0, min(1.0, t.pan)) + 1) * math.pi / 4     # állandó teljesítményű panoráma
                pan = (math.cos(th), math.sin(th))
            else:
                pan = (1.0, 0.0)
            if self.export and out != 'M':
                out = 'M'
                if len(getattr(t, 'out', 'M')) == 1:
                    pan = (0.7071, 0.7071)
            g = t.gain
            if self.prefader:
                pan, g = (1.0, 1.0), 1.0
            pan = (pan[0] * g, pan[1] * g)
            act = sorted([p for p in t.parts if not (p.muted or getattr(p, 'off', False) or p.length <= 0)], key=lambda p: p.pos)
            # Mono sávnál a panoráma a plugin sztereó kimenetén is állandó teljesítményű (közép = -3 dB),
            # sztereó anyagnál balansz (közép = 0 dB).
            mono = getattr(t, 'pan_mono', False)
            if not mono and (self.prefader or any(s is not None for s in t.inserts)):
                mono = not any(af is not None and af.channels > 1 for af in map(get_file, {p.path for p in act}))
            if mono or self.prefader:
                bal = pan
            else:
                bal = tuple(min(g, v * 1.4142) for v in pan)
            self._bal[ti] = (bal, 1.0 if mono or (out != 'M' and len(out) == 1) else 0.7071)
            F = int(pr.rate * self.xfade_ms / 1000)
            for k, p in enumerate(act):
                fi = fo = F
                if F:
                    q = act[k - 1] if k else None             # összefüggő darab (vágás ugyanabban a fájlban): nincs áttűnés
                    if q is not None and q.end == p.pos and q.path == p.path and q.src + q.length == p.src:
                        fi = 0
                    r = act[k + 1] if k + 1 < len(act) else None
                    if r is not None and r.pos == p.end and r.path == p.path and p.src + p.length == r.src:
                        fo = 0
                    fi, fo = min(fi, p.length // 2), min(fo, p.length // 2)
                items.append((p.pos, p.end, p.src, p.path, p.g0, p.g1, p.length, pan, ti, out, fi, fo))
        items.sort(key=lambda i: i[0])
        self._items = items
        self._starts = np.array([i[0] for i in items], np.int64)
        self._maxlen = max([i[6] for i in items] + [0])
        self._ver = pr.version

    def render(self, start, n, width=2):
        """(n, width) tömb; az oszlop a fizikai kimenet sorszáma.
        Az insert-plugines sávok saját sztereó buszon mennek át a pluginláncon (a fader és a panoráma utána jön)."""
        import fx
        if self._ver != self.project.version:
            self._rebuild()
        pr = self.project
        out = np.zeros((n, width), np.float32)
        bus = np.zeros((n, 2), np.float32)
        fx_tracks = {ti: t for ti, t in enumerate(pr.tracks)
                     if not getattr(t, 'inactive', False) and (self.prefader or fx.has_active(t.inserts))}
        tbuf = {ti: np.zeros((n, 2), np.float32) for ti in fx_tracks}
        # plugin-késleltetés kiegyenlítése: minden sáv annyit késik, mint a leglassabb pluginlánc
        lat = {ti: fx.chain_latency(t.inserts) for ti, t in fx_tracks.items()}
        maxlat = max(lat.values(), default=0)
        self.pdc = maxlat
        if self._items:
            end = start + n
            lo = int(np.searchsorted(self._starts, start - self._maxlen - maxlat))
            hi = int(np.searchsorted(self._starts, end))
            for pos, pend, src, path, g0, g1, ln, pan, ti, dest, fi, fo in self._items[lo:hi]:
                dl = maxlat - lat.get(ti, 0)
                s0, e0 = start - dl, end - dl
                if pend <= s0 or pos >= e0:
                    continue
                af = get_file(path)
                if af is None:
                    continue
                a, b = max(pos, s0), min(pend, e0)
                x = af.read(src + (a - pos), b - a)
                if g0 != g1 or ((fi and a - pos < fi) or (fo and pend - b < fo)):
                    t = np.arange(a - pos, b - pos, dtype=np.float32)
                    g = g0 + (g1 - g0) * t / ln if g0 != g1 else np.full(len(t), g0, np.float32)
                    if fi and a - pos < fi:
                        g = g * np.minimum(1.0, (t + 0.5) / fi)
                    if fo and pend - b < fo:
                        g = g * np.minimum(1.0, (ln - t - 0.5) / fo)
                    g = g.astype(np.float32)
                else:
                    g = np.float32(g0)
                a, b = a + dl, b + dl                   # vissza a kimeneti időbe
                gg = g[:, None] if isinstance(g, np.ndarray) else g
                if ti in tbuf:                      # plugines sáv: a saját buszára, fader és panoráma nélkül
                    tbuf[ti][a - start:b - start] += x[:, :2] * gg if af.channels > 1 else x * gg * np.float32(self._bal[ti][1])
                    continue
                if af.channels == 1:
                    y = x[:, 0] * g
                    st = np.stack([y * pan[0], y * pan[1]], 1)
                else:
                    st = x[:, :2] * gg * np.array(self._bal[ti][0], np.float32)
                lv = float(np.abs(st).max()) if len(st) else 0.0
                if lv > self.levels.get(ti, 0.0):
                    self.levels[ti] = lv
                self._route(out, bus, st, a - start, b - start, dest, width, af.channels > 1)
        # plugines sávok: lánc, majd útvonal – akkor is, ha épp nincs hang (zengés lecsengése)
        solo = any_solo(pr)
        for ti, t in fx_tracks.items():
            if t.mute or (solo and not t.solo):
                continue
            y = fx.run_chain(t.inserts, tbuf[ti], pr.rate) * np.array(self._bal[ti][0], np.float32)
            dest = 'M' if self.export else getattr(t, 'out', 'M')
            lv = float(np.abs(y).max()) if len(y) else 0.0
            if lv > self.levels.get(ti, 0.0):
                self.levels[ti] = lv
            self._route(out, bus, y, 0, n, dest, width, True)
        if fx.has_active(pr.master_inserts):
            bus = fx.run_chain(pr.master_inserts, bus, pr.rate)
        bus *= pr.master
        if self.export:
            return bus
        if self.meter_q is not None:
            self.meter_q.append(bus.copy())
        self.master_level = max(getattr(self, 'master_level', 0.0), float(np.abs(bus).max()))
        for k in (0, 1):
            if self.master_out[k] < width:
                out[:, self.master_out[k]] += bus[:, k]
        return out

    @staticmethod
    def _route(out, bus, st, a, b, dest, width, stereo):
        if dest == 'M':
            bus[a:b] += st
        elif len(dest) == 1:
            if dest[0] < width:
                out[a:b, dest[0]] += (st[:, 0] + st[:, 1]) if stereo else st[:, 0]
        else:
            for k in (0, 1):
                if dest[k] < width:
                    out[a:b, dest[k]] += st[:, k]


class Engine:
    """Lejátszás és bemenetfigyelés a hangkártyán (sounddevice / PortAudio, Windowson ASIO).
    ASIO-nál csak a használt kimeneteket és a kiválasztott bemeneteket nyitja meg (channel selectors)."""

    def __init__(self, project):
        self.mixer = Mixer(project)
        self.pos = 0
        self.playing = False
        self.loop = False
        self.stream = None
        self.device = None
        self.inputs = []            # kiválasztott fizikai bemenetek (0-tól)
        self.blocksize = 0          # 0 = a meghajtó alapértéke
        self.error = None
        self.in_levels = {}
        self.out_cols = [0, 1]
        self.in_cols = []
        self.recorder = Recorder()
        self._cfg = None
        # talkback: a rendező mikrofonja a színész fejhallgatójába, ha áll a felvétel
        self.tb_enabled = False     # automatikus talkback be
        self.tb_input = None        # fizikai bemenet (0-tól)
        self.tb_outs = ()           # fizikai kimenet(ek), pl. (2, 3) a fejhallgató-kimenet
        self.tb_gain = 1.0
        self.tb_play = False        # lejátszás közben is szóljon (felvétel alatt soha)
        self.tb_ptt = False         # nyomva tartott gomb: mindig szól
        self._tb_g = 0.0            # simított erősítés (kattanásmentes be- és kikapcsolás)
        self.tb_level = 0.0

    @property
    def master_level(self):
        return self.mixer.__dict__.get('master_level', 0.0)

    @master_level.setter
    def master_level(self, v):
        self.mixer.master_level = v

    def set_project(self, project):
        self.stop()
        self.mixer.set_project(project)
        self.pos = 0

    def _mix(self, outdata, frames):
        if not self.playing:
            outdata.fill(0); return
        pr = self.mixer.project
        if self.loop and pr.loc_r > pr.loc_l and self.pos >= pr.loc_r:
            self.pos = pr.loc_l
        try:
            x = self.mixer.render(self.pos, frames, max(self.out_cols) + 1)
        except Exception as e:
            self.error = str(e); outdata.fill(0); return
        np.clip(x, -1, 1, out=x)
        outdata[:] = x[:, self.out_cols]
        self.pos += frames

    def _callback_out(self, outdata, frames, time_info, status):
        self._mix(outdata, frames)

    def tb_active(self):
        if self.tb_input is None or not self.tb_outs:
            return False
        if self.tb_ptt:
            return True
        if not self.tb_enabled:
            return False
        if self.playing and self.recorder.state != 'idle':
            return False                                   # felvétel alatt némít
        return (not self.playing) or self.tb_play

    def _talkback(self, indata, outdata, frames):
        target = self.tb_gain if self.tb_active() else 0.0
        g0 = self._tb_g
        if g0 == 0.0 and target == 0.0:
            return
        k = self.in_col(self.tb_input)
        if k is None:
            return
        ramp = np.linspace(g0, target, frames, dtype=np.float32) if g0 != target else np.float32(target)
        self._tb_g = target
        sig = indata[:, k] * ramp
        self.tb_level = max(self.tb_level, float(np.abs(sig).max()) if frames else 0.0)
        for o in self.tb_outs:
            if o in self.out_cols:
                c = self.out_cols.index(o)
                outdata[:, c] = np.clip(outdata[:, c] + sig, -1, 1)

    def _callback_duplex(self, indata, outdata, frames, time_info, status):
        for k, ch in enumerate(self.in_cols):
            v = float(np.abs(indata[:, k]).max()) if frames else 0.0
            if v > self.in_levels.get(ch, 0.0):
                self.in_levels[ch] = v
        if self.playing and self.recorder.state != 'idle':
            try:
                self.recorder.process(indata, self.pos)
            except Exception as e:
                self.error = str(e)
        self._mix(outdata, frames)
        try:
            self._talkback(indata, outdata, frames)
        except Exception:
            pass

    def latency_samples(self):
        """Bemeneti + kimeneti késleltetés mintában (a felvétel helyének kompenzálásához)."""
        if self.stream is None:
            return 0
        lat = self.stream.latency
        if isinstance(lat, (tuple, list)):
            lat = sum(lat)
        return int(round(lat * self.mixer.project.rate))

    def in_col(self, ch):
        """A fizikai bemenet oszlopa az indata-ban."""
        return self.in_cols.index(ch) if ch in self.in_cols else None

    def config_key(self):
        return (self.device, tuple(self.mixer.outputs_used()), tuple(self.inputs), self.blocksize, self.mixer.project.rate,
                self.tb_input, tuple(self.tb_outs))

    def open(self):
        import sounddevice as sd
        self.close()
        info = sd.query_devices(self.device if self.device is not None else sd.default.device[1])
        dev = self.device
        asio = sd.query_hostapis(info['hostapi'])['name'] == 'ASIO'
        outs = sorted(set(self.mixer.outputs_used()) | set(self.tb_outs))
        outs = [c for c in outs if c < info['max_output_channels']] or [0, 1]
        ins = list(self.inputs)
        if self.tb_input is not None and self.tb_input not in ins:
            ins.append(self.tb_input)
        ins = sorted(c for c in ins if c < info['max_input_channels'])
        kw = dict(samplerate=self.mixer.project.rate, dtype='float32', device=dev,
                  blocksize=self.blocksize or 0, latency='low' if asio else 'high')
        if asio:
            self.out_cols = outs
            out_set = sd.AsioSettings(channel_selectors=outs)
            if ins:
                self.in_cols = ins
                self.stream = sd.Stream(channels=(len(ins), len(outs)), callback=self._callback_duplex,
                                        extra_settings=(sd.AsioSettings(channel_selectors=ins), out_set), **kw)
            else:
                self.in_cols = []
                self.stream = sd.OutputStream(channels=len(outs), callback=self._callback_out, extra_settings=out_set, **kw)
        else:
            nout = max(outs) + 1
            self.out_cols = list(range(nout))
            if ins:
                nin = max(ins) + 1
                self.in_cols = list(range(nin))
                self.stream = sd.Stream(channels=(nin, nout), callback=self._callback_duplex, **kw)
            else:
                self.in_cols = []
                self.stream = sd.OutputStream(channels=nout, callback=self._callback_out, **kw)
        self.stream.start()
        self._cfg = self.config_key()

    def ensure_open(self):
        if self.stream is None or self._cfg != self.config_key():
            self.open()

    def close(self):
        if self.stream is not None:
            try:
                self.stream.stop(); self.stream.close()
            except Exception:
                pass
            self.stream = None
            self._cfg = None

    def play(self):
        self.error = None
        self.ensure_open()
        self.playing = True

    def stop(self):
        self.playing = False


def list_devices():
    import sounddevice as sd
    apis = sd.query_hostapis()
    out = []
    for i, d in enumerate(sd.query_devices()):
        if d['max_output_channels'] >= 2:
            out.append((i, '%s  [%s]' % (d['name'], apis[d['hostapi']]['name'])))
    return out


def device_info(dev):
    import sounddevice as sd
    d = sd.query_devices(dev)
    return dict(name=d['name'], api=sd.query_hostapis(d['hostapi'])['name'], ins=d['max_input_channels'],
                outs=d['max_output_channels'], rate=d['default_samplerate'])


_names_cache = {}


def channel_names(dev):
    """Az ASIO-meghajtó saját csatornanevei (pl. 'MON L', 'Analog 1'); ha nem elérhető: 'Be 1', 'Ki 1'…"""
    if dev in _names_cache:
        return _names_cache[dev]
    info = device_info(dev)
    ins = [T('Be %d') % (i + 1) for i in range(info['ins'])]
    outs = [T('Ki %d') % (i + 1) for i in range(info['outs'])]
    if info['api'] == 'ASIO':
        try:
            import ctypes, sounddevice as sd
            lib = ctypes.CDLL(sd._libname)
            name = ctypes.c_char_p()
            fi, fo = lib.PaAsio_GetInputChannelName, lib.PaAsio_GetOutputChannelName
            for f in (fi, fo):
                f.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)]; f.restype = ctypes.c_int
            for i in range(info['ins']):
                if fi(dev, i, ctypes.byref(name)) == 0 and name.value:
                    ins[i] = '%d: %s' % (i + 1, name.value.decode('latin1', 'replace'))
            for i in range(info['outs']):
                if fo(dev, i, ctypes.byref(name)) == 0 and name.value:
                    outs[i] = '%d: %s' % (i + 1, name.value.decode('latin1', 'replace'))
        except Exception as e:
            print(T('ASIO csatornanevek nem olvashatók:'), e)
    _names_cache[dev] = (ins, outs)
    return ins, outs


# ======================================================================================
# Felvétel
RATES = (44100, 48000, 88200, 96000, 176400, 192000)
FORMATS = (('16', '16 bit'), ('24', '24 bit'), ('32f', '32 bit float'))


class WavWriter:
    """Mono WAV írása folyamatosan; a fejlécet bezáráskor frissíti. 16/24 bit egész vagy 32 bit lebegőpontos."""

    def __init__(self, path, rate, fmt='24', channels=1):
        self.path, self.rate, self.fmt, self.ch = path, rate, fmt, channels
        self.width = {'16': 2, '24': 3, '32f': 4}[fmt]
        self.f = open(path, 'wb')
        self.frames = 0
        self._header()

    def _header(self):
        tag = 3 if self.fmt == '32f' else 1
        bits = self.width * 8
        data = self.frames * self.width * self.ch
        fmt = struct.pack('<HHIIHH', tag, self.ch, self.rate, self.rate * self.width * self.ch, self.width * self.ch, bits)
        hdr = b'RIFF' + struct.pack('<I', 4 + 8 + len(fmt) + 8 + data) + b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt
        hdr += b'data' + struct.pack('<I', data)
        self.f.seek(0); self.f.write(hdr); self.f.seek(0, 2)
        self.hlen = len(hdr)

    def write(self, x):
        x = np.ascontiguousarray(x, np.float32)       # sztereónál soronként váltakozó (bal, jobb) minták
        if self.fmt == '32f':
            b = x.astype('<f4').tobytes()
        elif self.fmt == '16':
            b = (np.clip(x, -1, 1 - 1 / 32768) * 32768).round().astype('<i2').tobytes()
        else:
            v = (np.clip(x, -1, 1 - 1 / 8388608) * 8388608).round().astype('<i4')
            b = v.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
        self.f.write(b)
        self.frames += len(x) if x.ndim == 1 else x.shape[0]

    def close(self):
        self._header()
        if self.frames * self.width * self.ch % 2:
            self.f.write(b'\0')
        self.f.close()


class Recorder:
    """A felvétel vezérlése. A hangkártya-szál process()-t hív minden blokkra; az írás külön szálon fut.
    Állapotok: 'idle' → 'wait' (Auto Punch In-re vár) → 'rec' → 'done'."""

    def __init__(self):
        import queue
        self.state = 'idle'
        self.q = queue.Queue()
        self.takes = []          # [dict(ti, col, writer, path, name)]
        self.punch_in = None     # idővonal-pozíció, ahol a felvétel indul (None: azonnal)
        self.punch_out = None    # ahol leáll (None: Stop-ig)
        self.comp = 0            # latencia-kompenzáció mintában
        self.start_pos = None
        self.written = 0
        self.thread = None
        self.error = None

    def prepare(self, takes, rate, fmt, punch_in=None, punch_out=None, comp=0):
        """takes: [(sáv, oszlop az indata-ban – sztereó sávnál (bal, jobb) –, fájl útvonal, név)]. A UI-szálon hívandó."""
        self.takes = []
        for ti, col, path, name in takes:
            nch = len(col) if isinstance(col, (tuple, list)) else 1
            if nch > 1:
                col = list(col)
            self.takes.append(dict(ti=ti, col=col, nch=nch, path=path, name=name, writer=WavWriter(path, rate, fmt, nch),
                                   pk=np.zeros((4096, 2 * nch), np.float32), npk=0, rest=np.zeros((0, nch), np.float32)))
        self.punch_in, self.punch_out, self.comp = punch_in, punch_out, int(comp)
        self.start_pos = None
        self.written = 0
        self.error = None
        self.thread = threading.Thread(target=self._writer, daemon=True)
        self.thread.start()
        self.state = 'wait' if punch_in is not None else 'rec_now'

    def _writer(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            try:
                for t in self.takes:
                    x = item[:, t['col']]
                    t['writer'].write(x)
                    self._peaks(t, x)
            except Exception as e:
                self.error = str(e)

    @staticmethod
    def _peaks(t, x):
        """Élő hullámforma: PEAK_BLOCK mintánként min/max (sztereónál csatornánként), a felvétel közbeni kirajzoláshoz."""
        x = x.reshape(len(x), -1)
        x = np.concatenate([t['rest'], x]) if len(t['rest']) else x
        m = len(x) // PEAK_BLOCK * PEAK_BLOCK
        t['rest'] = x[m:].copy()
        if not m:
            return
        nch = x.shape[1]
        y = x[:m].reshape(-1, PEAK_BLOCK, nch)
        k = len(y)
        pk, n = t['pk'], t['npk']
        if n + k > len(pk):
            big = np.zeros((max(len(pk) * 2, n + k), pk.shape[1]), np.float32)
            big[:n] = pk[:n]
            pk = big
        pk[n:n + k, 0::2] = y.min(1); pk[n:n + k, 1::2] = y.max(1)
        t['pk'] = pk
        t['npk'] = n + k

    def process(self, indata, pos):
        """indata[i] az idővonal pos + i - comp pontjához tartozik."""
        st = self.state
        if st in ('idle', 'done'):
            return
        n = len(indata)
        t0 = pos - self.comp                 # az indata első mintájának idővonal-pozíciója
        a = 0
        if st == 'rec_now':
            self.start_pos = max(0, t0)
            a = 0 if t0 >= 0 else min(n, -t0)
            self.state = st = 'rec'
        elif st == 'wait':
            if t0 + n <= self.punch_in:
                return
            a = max(0, self.punch_in - t0)
            self.start_pos = t0 + a
            self.state = st = 'rec'
        b = n
        if self.punch_out is not None and t0 + n >= self.punch_out:
            b = max(a, self.punch_out - t0)
            self.state = 'done'
        if b > a:
            self.q.put(indata[a:b].copy())
            self.written += b - a

    def finish(self):
        """Leállítás és lezárás (UI-szál). Visszaadja: [(sáv, útvonal, név, kezdőpozíció, hossz)]."""
        self.state = 'done'
        if self.thread is not None:
            self.q.put(None); self.thread.join(); self.thread = None
        out = []
        for t in self.takes:
            w = t['writer']; w.close()
            if w.frames == 0 or self.start_pos is None:
                try:
                    os.remove(t['path'])
                except OSError:
                    pass
                continue
            out.append((t['ti'], t['path'], t['name'], self.start_pos, w.frames))
        self.takes = []
        self.state = 'idle'
        return out

    @property
    def active(self):
        return self.state in ('wait', 'rec_now', 'rec')
