# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture ↔ Hangoskönyv-felolvasó híd.

Ezt a szkriptet a SoundPicture a Hangoskönyv-felolvasó SAJÁT Pythonjával (venv) futtatja, így a felolvasó
hangmotorjait (Piper, XTTS v2, VoxCPM), a magyar szövegnormalizálót és a kiejtési szótárat használja,
a SoundPicture Pythonjától függetlenül.

Használat:  python hangkep_tts.py <feladat.json>
A feladat:
  felolvaso_dir  – a felolvasó mappája (benne a core\\ mappa)
  mode           – 'doc' (szöveg → egy WAV, mondatokkal) vagy 'one' (egy mondat újra, adott maggal)
  text           – a felolvasandó szöveg (doc) vagy a mondat (one)
  settings       – a felolvasó beállításai (motor, piper_modell, piper_tempo, referencia, …)
  rate           – a kimeneti mintavétel (a SoundPicture-projekté)
  out            – a kimeneti WAV útvonala
  seed           – (one) a változat sorszáma
  kiejtes        – (nem kötelező) kiejtési szótár (kiejtes.csv)
  pause_sentence, pause_paragraph – szünetek másodpercben
Kimenet a stdout-on soronként:  PROG <kész> <összes> <szöveg>  |  ERR <üzenet>  |  DONE <eredmény.json>"""
import json, os, sys, hashlib, traceback


def out(*a):
    print(*a, flush=True)


def main():
    job = json.load(open(sys.argv[1], encoding='utf-8'))
    sys.path.insert(0, job['felolvaso_dir'])
    import numpy as np
    import soundfile as sf
    from core import normalize_hu, szoveg
    from core.motorok import motor_letrehoz, MOTOROK
    from core.felolvaso import _csend_levag, _atmintaz

    b = dict(job['settings'])
    rate = int(job['rate'])
    m = motor_letrehoz(b['motor'])
    maxk = MOTOROK[b['motor']].max_karakter
    kiejtes = normalize_hu.kiejtes_betolt(job.get('kiejtes'))
    norm = lambda t: normalize_hu.normalizal(t, kiejtes)
    cache = job.get('cache')
    if cache:
        os.makedirs(cache, exist_ok=True)
    loaded = [False]

    def synth(text, seed):
        key = hashlib.sha1(('%s\n%s\n%d' % (m.azonosito(b), text, seed)).encode('utf-8')).hexdigest()[:24]
        cf = os.path.join(cache, key + '.wav') if cache else None
        if cf and os.path.exists(cf):
            w, sr = sf.read(cf, dtype='float32')
        else:
            if not loaded[0]:
                out('PROG', 0, 1, 'A hangmotor betöltése…')
                m.betolt(b)
                loaded[0] = True
            w, sr = m.szintetizal(text, seed)
            if cf:
                sf.write(cf, w, sr, subtype='FLOAT')
        if w.ndim > 1:
            w = w.mean(1)
        return _csend_levag(_atmintaz(np.asarray(w, np.float32), sr, rate), rate)

    if job['mode'] == 'one':
        w = synth(norm(job['text']) if not job.get('normalized') else job['text'], int(job.get('seed', 1)))
        sf.write(job['out'], w, rate, subtype='PCM_24')
        res = dict(length=len(w))
        rp = job['out'] + '.json'
        json.dump(res, open(rp, 'w', encoding='utf-8'))
        out('DONE', rp)
        return

    # 'doc': bekezdések (sorok) → mondatok; a mondatok helye az eredeti szövegben arányosan becsülve
    text = job['text'].replace(' ', '\n').replace(' ', ' ').replace('\r\n', '\n')
    items = []
    pos = 0
    for line in text.split('\n'):
        start = pos
        pos += len(line) + 1
        par = line.strip()
        if not par:
            continue
        off = start + (len(line) - len(line.lstrip()))
        n = norm(par)
        sents = []
        for s in szoveg.mondatokra(n):
            sents += szoveg.darabol(s, maxk)
        cum = 0
        for k, s in enumerate(sents):
            i = n.find(s, cum)
            if i < 0:
                i = cum
            a = off + int(round(i / max(1, len(n)) * len(par)))
            e = off + int(round(min(len(n), i + len(s)) / max(1, len(n)) * len(par)))
            cum = i + len(s)
            items.append(dict(norm=s, char=[a, max(a + 1, e)], par_end=(k == len(sents) - 1)))
    if not items:
        out('ERR', 'Nincs felolvasható szöveg.')
        sys.exit(1)
    ps, pp = float(job.get('pause_sentence', 0.45)), float(job.get('pause_paragraph', 1.0))
    parts, cur = [], 0
    seed = int(job.get('seed', 1))
    for k, it in enumerate(items):
        out('PROG', k, len(items), it['norm'][:60])
        w = synth(it['norm'], seed)
        it['start'], it['length'], it['seed'] = cur, len(w), seed
        parts.append(w)
        cur += len(w)
        gap = int(rate * (pp if it['par_end'] else ps))
        if k < len(items) - 1:
            parts.append(np.zeros(gap, np.float32))
            cur += gap
    wav = np.concatenate(parts)
    sf.write(job['out'], wav, rate, subtype='PCM_24')
    rp = job['out'] + '.json'
    json.dump(dict(length=len(wav), sentences=items), open(rp, 'w', encoding='utf-8'), ensure_ascii=False)
    out('PROG', len(items), len(items), 'kész')
    out('DONE', rp)


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        out('ERR', '%s: %s' % (type(e).__name__, e))
        for ln in traceback.format_exc().splitlines()[-6:]:
            out('TRACE', ln)
        sys.exit(1)
