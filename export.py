# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – kevert export (mixdown) és fejezetenkénti export, hangerő-normalizálással.

A keverés ugyanazzal a keverővel készül, mint a lejátszás (pluginek, panoráma, master, mini-áttűnések),
csak offline, és minden sáv a sztereó buszra kerül."""
import math, os
import numpy as np
from i18n import T
import audio, fx, loudness

BLOCK = 65536

FORMATS = [('wav16', 'WAV 16 bit'), ('wav24', 'WAV 24 bit'), ('wav32f', 'WAV 32 bit float'),
           ('mp3_320', 'MP3 320 kbps'), ('mp3_256', 'MP3 256 kbps'), ('mp3_192', 'MP3 192 kbps'), ('mp3_128', 'MP3 128 kbps')]


class Cancelled(Exception):
    pass


def ext_of(fmt):
    return '.mp3' if fmt.startswith('mp3') else '.wav'


def mp3_available():
    import importlib.util
    try:
        return importlib.util.find_spec('pedalboard') is not None
    except Exception:
        return False


class PeakLimiter:
    """Előretekintő csúcskorlátozó: a kimenet sosem lépi túl a plafont (mintacsúcs), lágy visszaengedéssel."""

    def __init__(self, rate, ceiling_db=-3.0, lookahead_ms=6.0, release_ms=120.0):
        self.c = 10 ** (ceiling_db / 20)
        self.H = max(8, int(rate * 0.002))
        self.K = max(1, int(math.ceil(lookahead_ms / 1000 * rate / self.H)))
        self.rel = math.exp(-self.H / (rate * release_ms / 1000))
        self.hold = np.zeros((0, 2), np.float32)
        self.g = 1.0

    def process(self, x, final=False):
        z = np.concatenate([self.hold, np.asarray(x, np.float32)]) if len(self.hold) else np.asarray(x, np.float32)
        n0 = len(z)
        if final:
            z = np.concatenate([z, np.zeros(((self.K + 1) * self.H, z.shape[1]), np.float32)])
        H, K = self.H, self.K
        nf = len(z) // H
        if nf <= K:
            if final:
                return (z[:n0] * self.g).astype(np.float32)
            self.hold = z
            return np.zeros((0, z.shape[1]), np.float32)
        pk = np.abs(z[:nf * H]).reshape(nf, H, -1).max(axis=(1, 2))
        req = np.minimum(1.0, self.c / np.maximum(pk, 1e-12))
        # előretekintés: a keret és a következő K keret legkisebb igénye
        from numpy.lib.stride_tricks import sliding_window_view
        need = sliding_window_view(np.concatenate([req, np.ones(K)]), K + 1).min(1)[:nf - K]
        gs = np.empty(nf - K)
        g, rel = self.g, self.rel
        for i, t in enumerate(need.tolist()):
            g = t if t < g else t + (g - t) * rel
            gs[i] = g
        prev = np.concatenate([[self.g], gs[:-1]])
        ramp = (np.arange(1, H + 1, dtype=np.float32) / H)[None, :]
        gain = (prev[:, None] + (gs - prev)[:, None] * ramp).reshape(-1)
        m = (nf - K) * H
        y = z[:m] * gain[:, None]
        self.g = float(gs[-1])
        self.hold = z[m:]
        if final:
            y = np.concatenate([y, z[m:] * self.g])[:n0]
            self.hold = np.zeros((0, z.shape[1]), np.float32)
        return np.clip(y, -self.c, self.c).astype(np.float32)


class _Source:
    """A projekt keverése blokkonként egy tartományban (a plugin-késleltetést kiegyenlítve)."""

    def __init__(self, project, a, b, xfade_ms=3.0, prefader=False):
        self.pr = project
        self.a, self.b = int(a), int(b)
        self.mx = audio.Mixer(project, export=True)
        self.mx.xfade_ms = xfade_ms
        self.mx.prefader = prefader
        for t in project.tracks:
            fx.reset_all(t.inserts)
        fx.reset_all(project.master_inserts)
        self.mx.render(self.a, 16, 2)                     # a késleltetés értékének kiszámításához
        self.offset = self.mx.pdc + fx.chain_latency(project.master_inserts)
        for t in project.tracks:
            fx.reset_all(t.inserts)
        fx.reset_all(project.master_inserts)

    def blocks(self):
        pos = self.a
        skip = self.offset                                 # a késleltetett eleje kidobandó
        start = self.a
        while pos < self.b + self.offset:
            n = min(BLOCK, self.b + self.offset - pos)
            y = self.mx.render(pos, n, 2)
            pos += n
            if skip:
                k = min(skip, len(y)); y = y[k:]; skip -= k
            if len(y):
                yield start, y
                start += len(y)


def _room_tone(project, n, ch):
    """n minta szobahang (ha be van állítva), különben csend."""
    rt = getattr(project, 'room_tone', None)
    out = np.zeros((n, 2), np.float32)
    if rt and n > 0:
        af = audio.get_file(rt['path'])
        if af is not None and rt['length'] > 0:
            k = 0
            while k < n:
                m = min(rt['length'], n - k)
                x = af.read(rt['src'], m)
                out[k:k + m] = x[:, :2] if x.shape[1] > 1 else np.repeat(x, 2, 1)
                k += m
            F = min(int(project.rate * 0.02), n // 2)
            if F:
                r = np.linspace(0, 1, F, dtype=np.float32)[:, None]
                out[:F] *= r; out[-F:] *= r[::-1]
    return out


def analyze(project, a, b, progress=None, cancel=None, xfade_ms=3.0):
    """Hangerő-elemzés egy tartományon: loudness.Meter eredménye."""
    src = _Source(project, a, b, xfade_ms)
    m = loudness.Meter(project.rate)
    total = max(1, b - a)
    for s, y in src.blocks():
        if cancel and cancel():
            raise Cancelled()
        m.feed(y)
        if progress:
            progress((s - a + len(y)) / total)
    return m.result()


class _Writer:
    def __init__(self, path, fmt, rate_in, rate_out, channels):
        self.fmt, self.ch = fmt, channels
        self.rs = None
        if rate_out and rate_out != rate_in:
            from pedalboard.io import StreamResampler
            self.rs = StreamResampler(rate_in, rate_out, 2)
        self.rate = rate_out or rate_in
        if fmt.startswith('mp3'):
            from pedalboard.io import AudioFile
            self.f = AudioFile(path, 'w', self.rate, channels, quality=int(fmt.split('_')[1]))
            self.wav = None
        else:
            self.wav = audio.WavWriter(path, self.rate, fmt[3:], channels)
            self.f = None
        self.dither = fmt == 'wav16'
        self.rng = np.random.default_rng(12345)

    def write(self, y):
        if self.rs is not None:
            y = self.rs.process(np.ascontiguousarray(y.T, np.float32)).T
        self._out(y)

    def _out(self, y):
        if not len(y):
            return
        if self.ch == 1:
            y = y.mean(1, keepdims=True)
        if self.dither:                                    # TPDF-zaj a 16 bites kerekítés előtt
            q = 1.0 / 32768
            y = y + (self.rng.random(y.shape) - self.rng.random(y.shape)) * q
        y = np.clip(y, -1.0, 1.0).astype(np.float32)
        if self.f is not None:
            self.f.write(np.ascontiguousarray(y.T))
        else:
            self.wav.write(y if self.ch > 1 else y[:, 0])

    def close(self):
        if self.rs is not None:
            self._out(self.rs.process(None).T)
        if self.f is not None:
            self.f.close()
        else:
            self.wav.close()


def export_range(project, a, b, path, fmt='wav24', rate_out=None, channels=2, target_lufs=None, peak_db=None,
                 head_s=0.0, tail_s=0.0, xfade_ms=3.0, progress=None, cancel=None, stats=None, norm_mode='lufs'):
    """Egy tartomány keverése fájlba. target_lufs: normalizálás célértéke (norm_mode: 'lufs' = integrált hangerő,
    'rms' = RMS dB, a hangoskönyv-kiadók szerint), peak_db: csúcskorlát (előretekintő limiter).
    Visszaadja az elkészült fájl mérési eredményét."""
    total = (b - a) * (2 if target_lufs is not None else 1)
    done = [0]

    def prog(n):
        done[0] += n
        if progress:
            progress(min(1.0, done[0] / max(1, total)))
    gain = 1.0
    if target_lufs is not None:
        res = stats or analyze(project, a, b, progress=lambda f: progress and progress(f / 2), cancel=cancel, xfade_ms=xfade_ms)
        done[0] = b - a
        cur = res['rms'] if norm_mode == 'rms' else res['integrated']
        if cur > -70:
            gain = 10 ** ((target_lufs - cur) / 20)
    lim = PeakLimiter(project.rate, peak_db - 0.3) if peak_db is not None else None
    out_meter = loudness.Meter(project.rate)
    w = _Writer(path, fmt, project.rate, rate_out, channels)
    ok = False
    try:
        def put(y):
            if lim is not None:
                y = lim.process(y)
            w.write(y)
            out_meter.feed(y)
        hn = int(head_s * project.rate)
        if hn:
            put(_room_tone(project, hn, channels))
        src = _Source(project, a, b, xfade_ms)
        for s, y in src.blocks():
            if cancel and cancel():
                raise Cancelled()
            put(y * gain)
            prog(len(y))
        tn = int(tail_s * project.rate)
        if tn:
            put(_room_tone(project, tn, channels))
        if lim is not None:
            y = lim.process(np.zeros((0, 2), np.float32), final=True)
            w.write(y); out_meter.feed(y)
        ok = True
    finally:
        w.close()
        if not ok:
            try:
                os.remove(path)
            except OSError:
                pass
    r = out_meter.result()
    r['gain_db'] = 20 * math.log10(gain) if gain > 0 else 0.0
    return r


TAIL_MAX = 30.0          # a lecsengés leghosszabb ideje (s)
TAIL_HOLD = 2.5          # ennyi folyamatos csend után ér véget a lecsengés (s)
TAIL_FLOOR = 1e-4        # csend: -80 dBFS alatt


def bounce_track(project, ti, path, fmt='24', xfade_ms=3.0, progress=None, cancel=None):
    """Egy sáv aktív szegmensei a pluginláncon át fájlba számolva (fader, panoráma és master nélkül), a lecsengéssel együtt.
    fmt: '16' | '24' | '32f'; 0 dB fölötti csúcsnál magától 32 bit float. Mono lesz, ha a sáv mono és a két oldal egyforma.
    Vissza: dict(path, pos, length, channels, pan_mono, fmt, peak)."""
    import copy, types
    t = copy.copy(project.tracks[ti])
    t.parts = [p.clone() for p in t.parts if not p.silent and p.length > 0]
    if not t.parts:
        raise ValueError(T('A sávon nincs megszólaló szegmens.'))
    t.mute = t.solo = t.inactive = False
    t.out = 'M'
    rate = project.rate
    shim = types.SimpleNamespace(tracks=[t], rate=rate, version=1, master=1.0, master_inserts=[None] * 4)
    mono = t.pan_mono or not any(af is not None and af.channels > 1 for af in (audio.get_file(p.path) for p in t.parts))
    pad = int(rate * (max(0.0, xfade_ms) + 10) / 1000)          # hogy az új szegmens mini-áttűnése ne érjen hozzá a hanghoz
    a = max(0, min(p.pos for p in t.parts) - pad)
    end = max(p.end for p in t.parts)
    tail = int(TAIL_MAX * rate) if fx.has_active(t.inserts) else 0
    raw = path + '.tmp'
    try:
        loud, peak, side, frames = end, 0.0, 0.0, 0
        with open(raw, 'wb') as f:
            for s, y in _Source(shim, a, end + pad + tail, xfade_ms, prefader=True).blocks():
                if cancel and cancel():
                    raise Cancelled()
                f.write(y.astype('<f4').tobytes())
                frames += len(y)
                m = np.abs(y).max(1)
                peak = max(peak, float(m.max()))
                side = max(side, float(np.abs(y[:, 0] - y[:, 1]).max()))
                k = np.flatnonzero(m > TAIL_FLOOR)
                if len(k):
                    loud = max(loud, s + int(k[-1]) + 1)
                if progress:
                    progress(0.9 * min(1.0, (s + len(y) - a) / max(1, end - a)))
                if tail and s + len(y) - loud >= TAIL_HOLD * rate:
                    break
        n = min(frames, loud + pad - a)
        ch = 1 if mono and side < 1e-6 else 2
        if peak >= 1.0:
            fmt = '32f'
        if n * ch * {'16': 2, '24': 3, '32f': 4}[fmt] > 0xFFFFFF00:
            raise ValueError(T('A sáv túl hosszú egyetlen WAV fájlhoz (4 GB).'))
        # a 16 bites kerekítés dithert kap
        w = _Writer(path, 'wav16', rate, None, ch) if fmt == '16' else audio.WavWriter(path, rate, fmt, ch)
        try:
            with open(raw, 'rb') as f:
                done = 0
                while done < n:
                    if cancel and cancel():
                        raise Cancelled()
                    y = np.frombuffer(f.read(min(BLOCK * 4, n - done) * 8), '<f4').reshape(-1, 2)
                    w.write(y if ch == 2 or fmt == '16' else y[:, 0])
                    done += len(y)
                    if progress:
                        progress(0.9 + 0.1 * done / n)
        finally:
            w.close()
    except BaseException:
        if os.path.exists(path):
            os.remove(path)
        raise
    finally:
        fx.reset_all(t.inserts)
        if os.path.exists(raw):
            os.remove(raw)
    return dict(path=path, pos=a, length=n, channels=ch, pan_mono=mono and ch == 2, fmt=fmt, peak=peak)


def chapters(project, end=None):
    """A markerekből fejezetek: [(sorszám, kezdet, vég, név)]. A fejezet a markernél kezdődik, a következőnél ér véget."""
    end = end if end is not None else project_end(project)
    ms = sorted(project.markers.items(), key=lambda kv: kv[1])
    names = getattr(project, 'marker_names', {}) or {}
    out = []
    for i, (n, s) in enumerate(ms):
        e = ms[i + 1][1] if i + 1 < len(ms) else end
        if e > s:
            out.append((n, s, e, names.get(n) or T('%d. fejezet') % (i + 1)))
    return out


def project_end(project):
    e = 0
    for t in project.tracks:
        if getattr(t, 'inactive', False):
            continue
        for p in t.parts:
            if not p.muted and not getattr(p, 'off', False):
                e = max(e, p.end)
    return e


def safe_name(s):
    s = ''.join(c if (c.isalnum() or c in ' _-.') else '_' for c in s).strip()
    return s or 'fejezet'
