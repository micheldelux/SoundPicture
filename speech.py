# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – beszédfelismerés (helyi gépen, faster-whisper) és összevetés a felolvasott szöveggel.

Az eredmény: a szövegtől való eltérések (kihagyott szó / sor, betoldás, ismétlés, eltérő szó) javítandó-jelölőként,
és egy idő → szöveghely térkép, amellyel a szövegablak lejátszás közben követi a felvételt."""
import difflib, os, re, unicodedata
from collections import Counter
import numpy as np
from i18n import T
import audio

MODELS = [('small', 'small – gyors (kb. 0,5 GB)'), ('medium', 'medium – pontosabb (kb. 1,5 GB)'),
          ('large-v3', 'large-v3 – legpontosabb, lassú (kb. 3 GB)')]
FILLERS = {'ö', 'öö', 'ööö', 'hm', 'hmm', 'mm', 'ő', 'őő', 'e', 'ee', 'izé'}
WORD_RE = re.compile(r"\w+(?:[-'’]\w+)*", re.UNICODE)


def available():
    import importlib.util
    try:
        return importlib.util.find_spec('faster_whisper') is not None
    except Exception:
        return False


def model_dir():
    import hkpaths
    d = os.path.join(hkpaths.data_dir(), 'whisper')
    os.makedirs(d, exist_ok=True)
    return d


def norm(w):
    w = unicodedata.normalize('NFC', w.lower())
    return w.replace('’', "'").strip("-'")


def tokenize(text):
    """[(normalizált szó, kezdő karakter, záró karakter)]"""
    return [(norm(m.group(0)), m.start(), m.end()) for m in WORD_RE.finditer(text)]


# ------------------------------------------------------------------ hang előkészítése
def track_audio(project, ti, a, b, sr=16000, progress=None, cancel=None):
    """Egy sáv (aktív szegmensei) monóban, sr mintavétellel – a felismeréshez."""
    t = project.tracks[ti]
    n = b - a
    step = project.rate * 30
    outs = []
    for s in range(a, b, step):
        m = min(step, b - s)
        x = np.zeros(m, np.float32)
        for p in t.parts:
            if p.muted or getattr(p, 'off', False) or p.end <= s or p.pos >= s + m:
                continue
            af = audio.get_file(p.path)
            if af is None:
                continue
            aa, bb = max(p.pos, s), min(p.end, s + m)
            y = af.read(p.src + aa - p.pos, bb - aa)
            x[aa - s:bb - s] += y.mean(1) * p.gain_at(aa)
        outs.append(x)
        if cancel and cancel():
            raise RuntimeError('cancel')
        if progress:
            progress(0.05 * (s - a + m) / max(1, n))
    x = np.concatenate(outs) if outs else np.zeros(0, np.float32)
    if project.rate != sr and len(x):
        try:
            from pedalboard.io import StreamResampler
            r = StreamResampler(project.rate, sr, 1)
            y = np.concatenate([r.process(x[None, :])[0], r.process(None)[0]])
            x = y[:int(round(len(x) * sr / project.rate))]
        except Exception:
            k = np.arange(0, len(x) - 1, project.rate / sr)
            x = np.interp(k, np.arange(len(x)), x).astype(np.float32)
    return x.astype(np.float32)


def transcribe(x, sr=16000, model_size='small', progress=None, cancel=None, log=None):
    """[(kezdet s, vég s, szó)] – a faster-whisper szavankénti időbélyegeivel, magyar nyelven."""
    from faster_whisper import WhisperModel
    if log:
        log(T('Beszédfelismerő modell betöltése (%s)… az első alkalommal letölti az internetről.') % model_size)
    try:
        model = WhisperModel(model_size, device='cpu', compute_type='int8', download_root=model_dir(),
                             cpu_threads=max(1, (os.cpu_count() or 2) - 1))
    except Exception as e:
        raise RuntimeError(T('A beszédfelismerő modell nem tölthető be: %s') % e)
    dur = len(x) / sr
    segs, _info = model.transcribe(x, language='hu', word_timestamps=True, vad_filter=True, beam_size=5,
                                   condition_on_previous_text=False)
    words = []
    for seg in segs:
        for w in (seg.words or []):
            words.append((float(w.start), float(w.end), w.word.strip()))
        if progress:
            progress(0.05 + 0.9 * min(1.0, seg.end / max(dur, 1e-3)))
        if cancel and cancel():
            raise RuntimeError('cancel')
    return words


# ------------------------------------------------------------------ összevetés
def _guess_start(st, tt, k=3):
    """Hol kezdődhet a felvétel a szövegben: a felismert szó-hármasok szavazása."""
    if len(st) < k or len(tt) < k:
        return 0
    idx = {}
    for i in range(len(st) - k + 1):
        idx.setdefault(tuple(st[i:i + k]), []).append(i)
    votes = Counter()
    for j in range(min(len(tt) - k + 1, 400)):
        for i in idx.get(tuple(tt[j:j + k]), [])[:20]:
            votes[(i - j) // 25] += 1
    if not votes:
        return 0
    return max(0, votes.most_common(1)[0][0] * 25)


def align(words, script, t0_samples, rate, chunk=1200):
    """words: [(kezdet s, vég s, szó)] a t0_samples ponttól mérve; script: a teljes szöveg.
    Vissza: (issues, text_map). issues: dict(pos, kind, text, span=[a, b])."""
    stoks = tokenize(script)
    st = [s[0] for s in stoks]
    tw = [(s, e, norm(w)) for s, e, w in words if norm(w)]
    tw = [w for w in tw if w[2]]
    tt = [w[2] for w in tw]
    issues, tmap = [], []
    if not st or not tt:
        return issues, tmap
    sp = _guess_start(st, tt)
    to_s = lambda sec: int(t0_samples + sec * rate)
    j = 0
    last_end = tw[0][0]
    first = True
    while j < len(tt):
        tj = tt[j:j + chunk]
        lo = max(0, sp - 40) if first else sp
        first = False
        hi = min(len(st), sp + int(len(tj) * 1.35) + 200)
        sm = difflib.SequenceMatcher(None, st[lo:hi], tj, autojunk=False)
        ops = sm.get_opcodes()
        # a darab végén lévő illesztetlen szövegrész a következő darabhoz tartozik
        last_eq = max((k for k, o in enumerate(ops) if o[0] == 'equal'), default=None)
        if last_eq is None:
            j += len(tj); continue
        final = j + len(tj) >= len(tt)
        if not final:
            ops = ops[:last_eq + 1]
        for oi, (tag, i1, i2, j1, j2) in enumerate(ops):
            I1, I2, J1, J2 = lo + i1, lo + i2, j + j1, j + j2
            if tag == 'equal':
                for k in range(I2 - I1):
                    tmap.append([to_s(tw[J1 + k][0]), stoks[I1 + k][1]])
                last_end = tw[J2 - 1][1]
                continue
            if tag == 'delete':
                if (oi == 0 and not tmap) or (final and oi == len(ops) - 1):
                    continue                                   # a felvétel előtti / utáni szövegrész
                txt = ' '.join(script[stoks[k][1]:stoks[k][2]] for k in range(I1, min(I2, I1 + 12)))
                issues.append(dict(pos=to_s(last_end), kind='skip', span=[stoks[I1][1], stoks[I2 - 1][2]],
                                   text=T('Kihagyva: „%s”') % (txt + (' …' if I2 - I1 > 12 else ''))))
            elif tag == 'insert':
                spoken = [tw[k][2] for k in range(J1, J2)]
                if all(w in FILLERS for w in spoken):
                    continue
                rep = I1 > 0 and any(w in st[max(0, I1 - 6):I1] for w in spoken)
                at = stoks[I1][1] if I1 < len(stoks) else stoks[-1][2]
                issues.append(dict(pos=to_s(tw[J1][0]), kind='repeat' if rep else 'extra', span=[at, at],
                                   text=(T('Ismétlés: „%s”') if rep else T('Betoldás: „%s”')) % ' '.join(w[2] for w in tw[J1:J2][:12])))
                last_end = tw[J2 - 1][1]
            elif tag == 'replace':
                want = ' '.join(script[stoks[k][1]:stoks[k][2]] for k in range(I1, min(I2, I1 + 12)))
                got = ' '.join(w[2] for w in tw[J1:J2][:12])
                issues.append(dict(pos=to_s(tw[J1][0]), kind='diff', span=[stoks[I1][1], stoks[I2 - 1][2]],
                                   text=T('Eltérés: „%s” – hallható: „%s”') % (want, got)))
                for k in range(min(I2 - I1, J2 - J1)):
                    tmap.append([to_s(tw[J1 + k][0]), stoks[I1 + k][1]])
                last_end = tw[J2 - 1][1]
        consumed = ops[-1][4] if ops else len(tj)
        sp = lo + ops[-1][2] if ops else sp + len(tj)
        j += max(1, consumed)
    tmap.sort()
    return issues, tmap
