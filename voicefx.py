# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – beszédhang-eszközök: hangszín- és hangerő-illesztés (javítófelvétel az eredetihez),
szájcsattanás-javítás, levegővételek megkeresése és halkítása.

A hangszín-illesztés és a csattanásjavítás új WAV-ot ír (az eredeti fájl érintetlen marad, Ctrl+Z visszahozza);
a levegővétel-halkítás roncsolásmentes: a szegmens darabjainak hangerejével dolgozik."""
import math
import numpy as np
import audio

# ------------------------------------------------------------------ közös
MARGIN_S = 2.0            # az új fájlban ennyi anyag marad a szegmens előtt / után (későbbi vágáshoz)


def read_region(path, start, n):
    af = audio.get_file(path)
    if af is None:
        raise RuntimeError('missing file: %s' % path)
    a = max(0, start)
    b = min(af.frames, start + n)
    x = af.read(a, max(0, b - a)).astype(np.float32)
    return x, a, af.rate


def _frames_rms(x, hop):
    n = len(x) // hop
    if n == 0:
        return np.zeros(0)
    m = x[:n * hop].reshape(n, hop, -1) if x.ndim > 1 else x[:n * hop].reshape(n, hop)
    return np.sqrt((m.astype(np.float64) ** 2).mean(axis=tuple(range(1, m.ndim))) + 1e-20)


def _fftconv(x, h):
    """Hosszú jel konvolúciója FIR-rel (csatornánként), a lineáris fázis késleltetését kiegyenlítve."""
    L = len(h)
    n = len(x)
    N = 1 << int(math.ceil(math.log2(min(n, 1 << 20) + L)))
    step = N - L + 1
    H = np.fft.rfft(h, N)
    out = np.zeros((n + L - 1, x.shape[1]), np.float64)
    for s in range(0, n, step):
        seg = x[s:s + step]
        y = np.fft.irfft(np.fft.rfft(seg, N, axis=0) * H[:, None], N, axis=0)[:len(seg) + L - 1]
        out[s:s + len(y)] += y
    d = (L - 1) // 2
    return out[d:d + n].astype(np.float32)


# ------------------------------------------------------------------ hangszín-illesztés
BANDS = np.array([60 * 2 ** (k / 6) for k in range(0, 50) if 60 * 2 ** (k / 6) <= 18000])


def speech_profile(chunks, rate):
    """Beszédes részek átlagos spektruma (1/6 oktávos sávokban, dB) és beszéd-RMS-e.
    chunks: [(numpy jel (n, ch))]. A csendes részeket (szünetek) kihagyja."""
    nfft, hop = 4096, 2048
    win = np.hanning(nfft)
    freqs = np.fft.rfftfreq(nfft, 1 / rate)
    acc = np.zeros(len(freqs)); cnt = 0
    energies = []
    frames = []
    for x in chunks:
        m = x.mean(1) if x.ndim > 1 else x
        for s in range(0, len(m) - nfft, hop):
            f = m[s:s + nfft]
            e = float(np.sqrt((f * f).mean()) + 1e-12)
            energies.append(e); frames.append((f, e))
    if not frames:
        return None
    top = np.percentile(energies, 90)
    gate = top * 10 ** (-20 / 20)                      # a legerősebb részekhez képest −20 dB fölött: beszéd
    sp_e = []
    for f, e in frames:
        if e >= gate:
            acc += np.abs(np.fft.rfft(f * win)) ** 2
            cnt += 1
            sp_e.append(e)
    if not cnt:
        return None
    ps = acc / cnt
    bands = []
    for c in BANDS:
        lo, hi = c / 2 ** (1 / 12), c * 2 ** (1 / 12)
        sel = (freqs >= lo) & (freqs < hi)
        bands.append(10 * math.log10(ps[sel].mean() + 1e-20) if sel.any() else -200.0)
    return dict(bands=np.array(bands), rms_db=20 * math.log10(math.sqrt(np.mean(np.square(sp_e))) + 1e-12), rate=rate)


def match_filter(ref, tgt, rate, amount=1.0, max_db=10.0, taps=4096):
    """FIR-szűrő, amely a cél (javítás) hangszínét a referenciáéhoz igazítja (simított különbség)."""
    diff = ref['bands'] - tgt['bands']
    diff -= np.median(diff[(BANDS > 200) & (BANDS < 5000)])          # a hangerőt külön kezeljük
    k = np.ones_like(diff)
    k[BANDS < 90] = 0.4; k[BANDS > 12000] = 0.5                       # szélein óvatosabban
    diff = np.clip(diff * k, -max_db, max_db)
    sm = np.convolve(np.pad(diff, 2, mode='edge'), np.ones(5) / 5, 'valid')     # simítás
    sm *= amount
    freqs = np.fft.rfftfreq(taps, 1 / rate)
    lf = np.log2(np.maximum(freqs, 1.0))
    g_db = np.interp(lf, np.log2(BANDS), sm, left=sm[0], right=sm[-1])
    mag = 10 ** (g_db / 20)
    h = np.fft.irfft(mag, taps)
    h = np.roll(h, taps // 2) * np.hanning(taps)
    return h.astype(np.float64), sm


def apply_match(path, src, length, ref, out_path, amount=1.0, loud=True, max_db=10.0):
    """A szegmens hangja (MARGIN_S ráhagyással) a referenciához illesztve új WAV-ba. Vissza: (új src, info)."""
    af = audio.get_file(path)
    m = int(MARGIN_S * af.rate)
    x, a, rate = read_region(path, src - m, length + 2 * m)
    seg_off = src - a
    tgt = speech_profile([x[seg_off:seg_off + length]], rate)
    if tgt is None:
        raise RuntimeError('no speech')
    h, curve = match_filter(ref, tgt, rate, amount, max_db)
    y = _fftconv(x, h)
    gain_db = 0.0
    if loud:
        after = speech_profile([y[seg_off:seg_off + length]], rate)
        if after is not None:
            gain_db = max(-12.0, min(12.0, (ref['rms_db'] - after['rms_db']) * amount))
            y *= 10 ** (gain_db / 20)
    w = audio.WavWriter(out_path, rate, '32f', y.shape[1])
    w.write(y if y.shape[1] > 1 else y[:, 0]); w.close()
    return seg_off, dict(gain_db=gain_db, curve=curve)


# ------------------------------------------------------------------ szájcsattanások
def find_clicks(x, rate, sensitivity=0.5):
    """Rövid, éles kattanások helyei (minta). sensitivity 0..1 (nagyobb = többet talál)."""
    m = x.mean(1) if x.ndim > 1 else x
    if len(m) < rate // 10:
        return []
    # felüláteresztő (kb. 2,5 kHz fölött): első különbség kétszer
    hp = np.diff(np.diff(m, prepend=m[0]), prepend=0.0)
    a = np.abs(hp)
    hop = max(1, rate // 1000)                           # 1 ms
    n = len(a) // hop
    env = a[:n * hop].reshape(n, hop).max(1)
    # helyi alapszint: 41 ms-os csúszó medián közelítése (25. percentilis blokkonként)
    W = 41
    pad = np.pad(env, W // 2, mode='edge')
    from numpy.lib.stride_tricks import sliding_window_view
    base = np.percentile(sliding_window_view(pad, W), 50, axis=1)
    thr = 4.0 + (1 - sensitivity) * 8.0                  # 4…12-szeres kiugrás
    floor = np.percentile(env, 30) * 2 + 1e-5
    hit = (env > thr * np.maximum(base, floor))
    out, i = [], 0
    while i < n:
        if hit[i]:
            j = i
            while j < n and hit[j]:
                j += 1
            if j - i <= 4:                               # legfeljebb ~4 ms: csattanás (hosszabb = mássalhangzó)
                c = (i + j) // 2 * hop + hop // 2
                out.append(c)
            i = j
        else:
            i += 1
    return out


def repair_clicks(x, rate, clicks, width_ms=2.5, passes=3):
    """A kattanás magas frekvenciás részének kisimítása (a hang alapja megmarad); ha kell, szélesebb ablakkal újra."""
    y = x.astype(np.float32)
    left = list(clicks)
    for k in range(passes):
        if not left:
            break
        y = _repair_once(y, rate, left, width_ms * (1 + 0.6 * k))
        found = find_clicks(y, rate, 0.5)
        tol = int(rate * 0.004)
        left = [c for c in left if any(abs(c - f) <= tol for f in found)]
    return y


def _repair_once(x, rate, clicks, width_ms):
    y = x.astype(np.float32).copy()
    w = int(rate * width_ms / 1000)
    if w < 4:
        return y
    win = np.hanning(2 * w + 1).astype(np.float32)
    for c in clicks:
        a, b = c - w, c + w + 1
        if a < 2 or b > len(y) - 2:
            continue
        seg = y[a:b]
        # aluláteresztett változat: 1 ms-os mozgóátlag
        k = max(3, rate // 1000)
        ker = np.ones(k, np.float32) / k
        smooth = np.stack([np.convolve(y[a - k:b + k, ch], ker, 'same')[k:-k] for ch in range(y.shape[1])], 1)
        y[a:b] = seg * (1 - win[:, None]) + smooth * win[:, None]
    return y


# ------------------------------------------------------------------ levegővételek
def find_breaths(x, rate, min_s=0.12, max_s=1.4):
    """Levegővételek: zajszerű, a beszédnél jóval halkabb, de a zajszintnél hangosabb szakaszok. [(kezdet, vég)]"""
    m = x.mean(1) if x.ndim > 1 else x
    hop = rate // 100                                     # 10 ms
    nf = len(m) // hop
    if nf < 20:
        return []
    fr = m[:nf * hop].reshape(nf, hop).astype(np.float64)
    rms = np.sqrt((fr ** 2).mean(1) + 1e-20)
    db = 20 * np.log10(rms)
    speech = np.percentile(db, 90)
    noise = np.percentile(db, 8)
    zc = (np.abs(np.diff(np.sign(fr), axis=1)) > 0).mean(1)       # nullátmenet-arány
    # spektrális laposság 20 ms-os ablakon
    nfft = 2 * hop
    flat = np.zeros(nf)
    win = np.hanning(nfft)
    for i in range(0, nf - 1):
        s = np.abs(np.fft.rfft(m[i * hop:i * hop + nfft] * win))[2:] ** 2 + 1e-20
        flat[i] = math.exp(np.mean(np.log(s))) / np.mean(s)
    cand = (db < speech - 14) & (db > noise + 6) & ((flat > 0.18) | (zc > 0.25))
    out, i = [], 0
    while i < nf:
        if cand[i]:
            j = i
            while j < nf and cand[j]:
                j += 1
            L = (j - i) / 100
            if min_s <= L <= max_s:
                out.append((i * hop, j * hop))
            i = j
        else:
            i += 1
    return out


def duck_breath(project, ti, part, a, b, gain, ramp_ms=15):
    """[a, b) (idővonal) halkítása gain-szorzóval a szegmens darabolásával és hangerejével (roncsolásmentes)."""
    r = int(project.rate * ramp_ms / 1000)
    a0, b0 = max(part.pos, a - r), min(part.end, b + r)
    if b0 - a0 < 3 * r:
        return 0
    pts = [a0, a0 + r, b0 - r, b0]
    pieces = []
    cur = part
    for at in pts:
        if cur.pos < at < cur.end:
            nxt = project.split(ti, cur, at)
            pieces.append(cur); cur = nxt
    pieces.append(cur)
    k = 0
    for p in pieces:
        if p.pos == a0 and p.end == a0 + r:
            p.g1 *= gain; k += 1                          # lehalkítás
        elif p.pos == a0 + r and p.end == b0 - r:
            p.g0 *= gain; p.g1 *= gain; k += 1
        elif p.pos == b0 - r and p.end == b0:
            p.g0 *= gain; k += 1                          # vissza
    return k
