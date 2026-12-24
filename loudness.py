# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – hangerőmérés az ITU-R BS.1770-4 / EBU R128 szerint (LUFS), valódi csúcs (dBTP),
RMS és zajszint (hangoskönyv-kiadói ellenőrzéshez). Csak numpy kell hozzá.

A K-szűrés az IIR-szűrők impulzusválaszával, FFT-s konvolúcióval történik (gyors, pontos)."""
import math
import numpy as np

TAPS = 16384


def _biquads(fs):
    """A BS.1770 K-szűrő két lépcsője tetszőleges mintavételre (48 kHz-en pontosan a szabvány együtthatói)."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = math.tan(math.pi * f0 / fs)
    Vh = 10 ** (G / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    s1 = (np.array([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]),
          np.array([1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]))
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = math.tan(math.pi * f0 / fs)
    a0 = 1 + K / Q + K * K
    s2 = (np.array([1.0, -2.0, 1.0]), np.array([1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]))
    return [s1, s2]


_kcache = {}


def k_impulse(fs):
    """A két biquad sorba kötött impulzusválasza (TAPS hosszon)."""
    if fs in _kcache:
        return _kcache[fs]
    x = np.zeros(TAPS); x[0] = 1.0
    for b, a in _biquads(fs):
        x1 = x2 = y1 = y2 = 0.0
        b0, b1, b2 = b; _, a1, a2 = a
        xs = x.tolist(); ys = [0.0] * TAPS
        for i in range(TAPS):
            v = b0 * xs[i] + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x2, x1 = x1, xs[i]; y2, y1 = y1, v
            ys[i] = v
        x = np.array(ys)
    _kcache[fs] = x
    return x


class _Conv:
    """Folyamatos FFT-s konvolúció (overlap-add), csatornánként."""

    def __init__(self, h, ch):
        self.h = h
        self.carry = np.zeros((len(h) - 1, ch))
        self._H = {}

    def process(self, x):
        n = len(x)
        L = len(self.h)
        N = 1 << int(math.ceil(math.log2(n + L - 1)))
        H = self._H.get(N)
        if H is None:
            H = self._H[N] = np.fft.rfft(self.h, N)
        y = np.fft.irfft(np.fft.rfft(x, N, axis=0) * H[:, None], N, axis=0)[:n + L - 1]
        y[:L - 1] += self.carry
        out = y[:n].copy()
        self.carry = y[n:].copy()
        return out


def true_peak(x, ctx=None):
    """4-szeres túlmintavételezett csúcsérték (lineáris), csatornánként egy szám."""
    if len(x) == 0:
        return 0.0
    if ctx is not None and len(ctx):
        x2 = np.concatenate([ctx, x])
        skip = len(ctx)
    else:
        x2, skip = x, 0
    n = len(x2)
    X = np.fft.rfft(x2, axis=0)
    Y = np.zeros((n * 2 + 1, x2.shape[1]), complex)
    Y[:len(X)] = X
    y = np.fft.irfft(Y, n * 4, axis=0) * 4
    return float(np.abs(y[skip * 4:]).max())


class Meter:
    """Folyamatos mérés: blokkokat kap (n, 2) float, és bármikor lekérdezhető."""

    def __init__(self, fs, ch=2):
        self.fs = int(fs)
        self.ch = ch
        self.reset()

    def reset(self):
        self.conv = _Conv(k_impulse(self.fs), self.ch)
        self.step = int(self.fs * 0.1)                # 100 ms-os energiacsomagok
        self.acc = np.zeros(0)                        # a még be nem fejezett 100 ms K-súlyozott négyzetösszege mintánként
        self.e100 = []                                # 100 ms-os energiák (átlagos négyzet, csatornaösszeg)
        self.raw_acc = np.zeros(0)
        self.r100 = []                                # súlyozatlan átlagos négyzet 100 ms-onként (RMS, zajszint)
        self.sum_sq = 0.0
        self.n = 0
        self.peak = 0.0
        self.tpeak = 0.0
        self._ctx = None

    def feed(self, x):
        x = np.asarray(x, np.float64)
        if x.ndim == 1:
            x = x[:, None]
        if x.shape[1] == 1 and self.ch == 2:
            x = np.repeat(x, 2, 1)
        x = x[:, :self.ch]
        if not len(x):
            return
        self.peak = max(self.peak, float(np.abs(x).max()))
        self.tpeak = max(self.tpeak, true_peak(x, self._ctx))
        self._ctx = x[-16:]
        self.sum_sq += float((x * x).sum())
        self.n += len(x)
        y = self.conv.process(x)
        e = (y * y).sum(1)                            # csatornák összege (L, R súlya 1)
        self.acc = np.concatenate([self.acc, e])
        r = (x * x).mean(1)
        self.raw_acc = np.concatenate([self.raw_acc, r])
        k = len(self.acc) // self.step
        if k:
            blk = self.acc[:k * self.step].reshape(k, self.step).mean(1)
            self.e100.extend(blk.tolist())
            self.acc = self.acc[k * self.step:]
            rb = self.raw_acc[:k * self.step].reshape(k, self.step).mean(1)
            self.r100.extend(rb.tolist())
            self.raw_acc = self.raw_acc[k * self.step:]

    @staticmethod
    def _lufs(ms):
        return -0.691 + 10 * math.log10(ms) if ms > 0 else -math.inf

    def momentary(self):
        e = self.e100[-4:]
        return self._lufs(sum(e) / len(e)) if len(e) == 4 else -math.inf

    def short_term(self):
        e = self.e100[-30:]
        return self._lufs(sum(e) / len(e)) if len(e) >= 4 else -math.inf

    def integrated(self):
        e = np.array(self.e100)
        if len(e) < 4:
            return -math.inf
        blocks = np.convolve(e, np.ones(4) / 4, 'valid')          # 400 ms-os blokkok 75% átfedéssel
        z = blocks[blocks > 10 ** ((-70 + 0.691) / 10)]           # abszolút kapu: -70 LUFS
        if not len(z):
            return -math.inf
        rel = self._lufs(z.mean()) - 10                           # relatív kapu: -10 LU
        z = z[z > 10 ** ((rel + 0.691) / 10)]
        return self._lufs(z.mean()) if len(z) else -math.inf

    def lra(self):
        e = np.array(self.e100)
        if len(e) < 30:
            return 0.0
        st = np.convolve(e, np.ones(30) / 30, 'valid')[::10]       # 3 s-os rövid távú értékek
        st = st[st > 10 ** ((-70 + 0.691) / 10)]
        if not len(st):
            return 0.0
        rel = self._lufs(st.mean()) - 20
        st = st[st > 10 ** ((rel + 0.691) / 10)]
        if len(st) < 2:
            return 0.0
        v = np.array([self._lufs(s) for s in st])
        return float(np.percentile(v, 95) - np.percentile(v, 10))

    def rms_db(self):
        if not self.n:
            return -math.inf
        ms = self.sum_sq / (self.n * self.ch)
        return 10 * math.log10(ms) if ms > 0 else -math.inf

    def noise_floor_db(self):
        """A leghalkabb fél másodperc RMS-e (a tiszta digitális csendet kihagyva)."""
        r = np.array(self.r100)
        if len(r) < 5:
            return -math.inf
        w = np.convolve(r, np.ones(5) / 5, 'valid')
        w = w[w > 1e-12]
        return 10 * math.log10(float(w.min())) if len(w) else -math.inf

    def digital_silence(self):
        r = np.array(self.r100)
        return bool(len(r) and (r <= 1e-14).any())

    def result(self):
        db = lambda v: 20 * math.log10(v) if v > 0 else -math.inf
        return dict(integrated=self.integrated(), lra=self.lra(), rms=self.rms_db(), peak=db(self.peak),
                    true_peak=db(self.tpeak), noise=self.noise_floor_db(), seconds=self.n / self.fs,
                    digital_silence=self.digital_silence())


# Hangoskönyv-kiadói előírások (pl. ACX / Audible): RMS -23…-18 dB, csúcs legfeljebb -3 dB, zajszint legfeljebb -60 dB
SPECS = {
    'acx': dict(rms=(-23.0, -18.0), peak=-3.0, noise=-60.0),
}


def check(res, spec='acx'):
    """[(megnevezés, érték szövegként, megfelel-e)]"""
    s = SPECS[spec]
    f = lambda v: '−∞' if v == -math.inf else '%.1f' % v
    return [('RMS', f(res['rms']) + ' dB', s['rms'][0] <= res['rms'] <= s['rms'][1]),
            ('peak', f(res['true_peak']) + ' dBTP', res['true_peak'] <= s['peak']),
            ('noise', f(res['noise']) + ' dB', res['noise'] <= s['noise'])]
