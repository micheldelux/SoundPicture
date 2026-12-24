# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – Soundscape (Sydec) DAT-mentés (BUF V1.8) felismerése és kibontása.

A DAT-ról S/PDIF-en bitpontosan felvett sztereó jelből (bal + jobb csatorna) kinyeri a take-eket
WAV-ba, és visszafejti az arrangementet. A „Soundscape DAT-átalakító” böngészős eszköz Python-változata.
A bemenet bármilyen bitmélységű lehet, ha a lánc bitpontos volt (16 bites tartalom).
"""
import os, re, struct
from i18n import T
import numpy as np

RAMP0 = -32767
P18 = 66050          # BUFV1.8: a fejléc-példányok távolsága mintában


class DatError(Exception):
    pass


# ---------- bájt-segédek
def _u16(b, o):
    return b[o] | (b[o + 1] << 8)


def _u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def _hw32(b, o):                       # felső 16 bites szó elöl
    return (_u16(b, o) << 16) + _u16(b, o + 2)


def _bcd(x):
    return (x >> 4) * 10 + (x & 15)


def _date(b):
    return '%d-%02d-%02d %02d:%02d:%02d' % (1900 + b[2], _bcd(b[1]), _bcd(b[0]), _bcd(b[3]), _bcd(b[4]), _bcd(b[5]))


def as_int16(audio_file, ch=0, chunk=1 << 22):
    """Egy csatorna 16 bites egészként (a SoundPicture AudioFile-jából). 16 bites WAV-nál másolás nélkül."""
    af = audio_file
    if af.width == 2 and not af.float:
        return af.mm[:, ch]
    out = np.empty(af.frames, np.int16)
    for s in range(0, af.frames, chunk):
        x = af.read(s, min(chunk, af.frames - s))[:, ch]
        out[s:s + len(x)] = np.clip(np.round(x * 32768.0), -32768, 32767).astype(np.int16)
    return out


def find_preamble(L, R, start=0, limit=None):
    """A mentés előjátékának (fűrészjel) kezdete, vagy None. Gyors, darabolt keresés."""
    n = min(len(L), len(R)) if limit is None else min(len(L), len(R), limit)
    step = 1 << 22
    s = max(1, start)
    while s + 4 < n:
        e = min(n - 4, s + step)
        cand = np.nonzero(np.asarray(L[s:e]) == RAMP0)[0] + s
        for i in cand:
            if L[i + 1] == -32766 and L[i + 2] == -32765 and L[i + 3] == -32764 and R[i] == ~L[i]:
                return int(i) - 1
        s = e
    return None


def decode(L, R, capture_rate=44100):
    """A JavaScript SSCore.decode pontos megfelelője. L, R: int16 tömbök."""
    n = min(len(L), len(R))
    st = find_preamble(L, R)
    if st is None:
        raise DatError(T('Nem találom a mentés előjátékát (fűrészjel). Bitpontos a felvétel, és a bal/jobb csatorna a helyén van?'))
    Lw = np.asarray(L[st:min(n, st + 500000)])
    bp = [int(q) for q in np.nonzero((Lw[:-1] == 0x5542) & (Lw[1:] == 0x5646))[0][:4]]
    if len(bp) >= 4 and bp[1] - bp[0] == bp[2] - bp[1] == bp[3] - bp[2]:
        j = bp[0] + 4 * (bp[1] - bp[0]) - 61
    elif len(bp) >= 4 and bp[1] - bp[0] == P18 and all(0 <= bp[i + 1] - bp[i] - P18 <= 8 for i in range(3)):
        # néhány extra nulla minta egy példány előtt (pl. 66 052): a sáv az utolsó példány után P − 61-nél ér véget
        j = bp[3] + P18 - 61
    else:
        j = 1
        while st + j < n:
            if R[st + j] != ~L[st + j]:
                seg_l = np.asarray(L[st + j:min(n, st + j + 16)]); seg_r = np.asarray(R[st + j:min(n, st + j + 16)])
                if np.count_nonzero(seg_r != ~seg_l) >= 12:
                    break
            j += 1
    data0 = st + j
    Lh = np.array(L[st:data0], dtype=np.int16)
    Rh = np.asarray(R[st:data0])
    glitches = [int(q) for q in np.nonzero(Rh[1:] != ~Lh[1:])[0] + 1]

    def find_bufv():
        b = Lh.tobytes()
        return [m.start() // 2 for m in re.finditer(b'BUFV', b) if m.start() % 2 == 0]
    pos = find_bufv()
    P = pos[1] - pos[0] if len(pos) >= 2 else 0
    gset = set(glitches); fixed = 0
    for i in glitches:
        if not P or i < pos[0] - 64:
            continue
        c = [Lh[q] for q in (i + m * P for m in (-3, -2, -1, 1, 2, 3)) if 0 <= q < len(Lh) and q not in gset]
        if c:
            vals, cnt = np.unique(c, return_counts=True)
            Lh[i] = vals[np.argmax(cnt)]; fixed += 1
    pos = find_bufv()
    hdr = Lh.tobytes()
    if len(pos) >= 2:
        dist = [q - p for p, q in zip(pos, pos[1:])]
        v18 = b'BUFV1.8\0' in hdr
        # a példányok tartalmának összevetése: ha egyeznek, és csak a köztük lévő nullás rés hosszabb pár mintával, az nem csúszás
        w = min(dist) - 60
        mism = []
        for q in pos[1:]:
            if q - 40 + w > len(Lh):
                continue
            mism.append(int(np.count_nonzero(Lh[q - 40:q - 40 + w] != Lh[pos[0] - 40:pos[0] - 40 + w])))
        gap_only = (v18 and dist[0] == P18 and all(0 <= d - P18 <= 8 for d in dist)
                    and len(mism) == len(dist) and all(m <= 4 for m in mism))
        if not gap_only and (len(set(dist)) > 1 or (v18 and dist[0] != P18)):
            raise DatError(T(('A felvétel nem bitpontos: a fejléc példányai elcsúsztak (távolságok: %s). A hangkártya órajele '
                           'valószínűleg nem a DAT digitális kimenetéről járt. Állítsd a hangkártya órajelét a digitális bemenetre (S/PDIF / AES), és vedd fel újra.'))
                           % ', '.join(map(str, dist)))
    k = hdr.find(b'BUFV')
    if k < 0:
        raise DatError(T('Nincs „BUFV” azonosító a fejlécben – ismeretlen mentésformátum.'))
    version = hdr[k:hdr.index(b'\0', k)].decode('latin1')
    if version != 'BUFV1.8':
        raise DatError(T('Ez a szalag „%s” formátumú; csak a BUFV1.8-at ismerem.') % version)
    copy0 = k - 19
    arr_name = hdr[k - 13:k].split(b'\0')[0].decode('latin1').strip()
    if not arr_name:
        raise DatError(T('Nem találom az arrange fájlnevét a fejlécben.'))
    backup_date = _date(hdr[copy0:copy0 + 6])
    sm = re.search(rb'\x02\x00\x01\x00\x04\x00([ -~]{1,64}?)\x00', hdr)
    session = sm.group(1).decode('latin1').strip() if sm else ''
    body = hdr[copy0:]

    def table(o):
        v = []
        while o + 4 <= len(body):
            x = _hw32(body, o)
            if x == 0:
                break
            v.append(x); o += 4
        return v
    srt = lambda a: all(a[i - 1] <= a[i] for i in range(1, len(a)))
    toff, A, B = -1, None, None
    for off in range(4, len(body) - 1100):
        if _hw32(body, off) == 0 or _hw32(body, off - 4) != 0:
            continue
        tA = table(off); endA = off + 4 * len(tA)
        if not tA or tA[-1] >= 2 ** 28 or not srt(tA) or endA > off + 1020:
            continue
        if any(body[endA:off + 1024]):
            continue
        tB = table(off + 1024)
        if tB and tB[-1] < 2 ** 28 and srt(tB) and tA[-1] <= tB[0]:
            toff, A, B = off, tA, tB
            break
    if toff < 0:
        raise DatError(T('Nem találom a take-hossz táblákat.'))
    lens = A + B; N = len(lens)
    okr = {32000, 44100, 48000}
    roff = -1
    for off in range(0, toff):
        if all(_u16(body, off + 2 * i) in okr for i in range(N)):
            roff = off; break
    if roff < 0:
        raise DatError(T('Nem találom a mintavételi frekvencia táblát.'))
    rates = [_u16(body, roff + 2 * i) for i in range(N)]
    doff = roff - 8 * N
    noff, best = -1, -1
    for gap in range(9):
        c = doff - 13 * N - gap
        if c < 0:
            break
        ok, score = True, 0
        for i in range(N):
            r = body[c + 13 * i:c + 13 * i + 13]
            if not (r[0] > 32 and r[0] != 0x7f and all(x >= 32 or x == 0 for x in r)):
                ok = False; break
            if r[12] in (0, 32):
                score += 1
        if ok and score > best:
            noff, best = c, score
    if noff < 0:
        raise DatError(T('Nem találom a take-nevek tábláját.'))
    names = [body[noff + 13 * i:noff + 13 * i + 13].split(b'\0')[0].decode('latin1').rstrip() for i in range(N)]
    dates = [_date(body[doff + 8 * i:doff + 8 * i + 6]) for i in range(N)]

    place, tL, tR = [], 0, 0
    for i in range(N):
        if i < len(A):
            place.append(('L', tL)); tL += lens[i]
        else:
            place.append(('R', tR)); tR += lens[i]
    warnings = []
    if glitches:
        warnings.append(T('%d hibás minta a fejlécsávban (DAT-kiesés); %d pótolva a fejléc másik példányából.') % (len(glitches), fixed))
    avail, need = n - data0, max(tL, tR)
    if need > avail:
        warnings.append(T('A felvétel rövidebb a mentésnél: %d minta (%.1f s) hiányzik; a csonka take-ek jelölve.') % (need - avail, (need - avail) / 44100))
    used, takes = {}, []
    for i, nm in enumerate(names):
        base = re.sub(r'[^0-9A-Za-z_\-]', '_', nm) or 'take'
        used[base] = used.get(base, 0) + 1
        fname = '%02d_%s%s.wav' % (i + 1, base, ('_%d' % used[base]) if used[base] > 1 else '')
        ch, off = place[i]
        src = L if ch == 'L' else R
        a = data0 + off
        b = min(a + lens[i], n)
        takes.append(dict(index=i + 1, name=nm, recorded=dates[i], sample_rate=rates[i], length_samples=lens[i],
                          dat_channel=ch, dat_offset=off, file=fname if b > a else None,
                          complete=(b - a) == lens[i], src=(src, a, b)))
    # arrangement: 36 bájtos part-rekordok + 64 virtuális sáv lánckezdő táblája
    hoff = k + len(version) + 1 + 4 - copy0
    pstart = hoff + 128
    prun = min(1024, (len(body) - pstart) // 36)
    heads = [_u16(body, hoff + 2 * i) for i in range(64)]
    tracks = []
    for vt, h in enumerate(heads):
        if h == 0xFFFF:
            continue
        clips, seen, i = [], set(), h
        while i != 0xFFFF and i < prun and i not in seen:
            seen.add(i)
            o = pstart + 36 * i
            r = dict(pos=_u32(body, o), out=body[o + 4], g0=_u16(body, o + 6), g1=_u16(body, o + 8),
                     name=body[o + 11:o + 24].split(b'\0')[0].decode('latin1').strip(), tid=_u16(body, o + 24),
                     off=_u32(body, o + 26), len=_u32(body, o + 30), next=_u16(body, o + 34))
            valid = r['tid'] < N and r['off'] + r['len'] <= lens[r['tid']]
            clips.append(dict(record=i, name=r['name'], position=r['pos'], source_start=r['off'], length=r['len'],
                              output=r['out'], gain_start=r['g0'] / 32768, gain_end=r['g1'] / 32768,
                              take=r['tid'] if valid else None))
            i = r['next']
        if clips:
            tracks.append(dict(track=vt + 1, clips=clips))
    bad = sum(1 for t in tracks for c in t['clips'] if c['take'] is None)
    if bad:
        warnings.append(T('%d part érvénytelen take-hivatkozással (kimaradnak).') % bad)
    return dict(version=version, backup_date=backup_date, arrange_file=arr_name, session_name=session,
                capture_rate=capture_rate, data_start_sample=data0, takes=takes, tracks=tracks,
                nparts=sum(len(t['clips']) for t in tracks), warnings=warnings, sample_rate=rates[0], header=body)


def decode_any(L, R, rate):
    """Mindkét csatornasorrendet kipróbálja (felcserélt bal/jobb)."""
    try:
        return decode(L, R, rate), False
    except DatError as e1:
        try:
            return decode(R, L, rate), True
        except DatError:
            raise e1


def folder_name(res):
    s = res['session_name'] or os.path.splitext(res['arrange_file'])[0]
    s = re.sub(r'[^0-9A-Za-z_\- ]', '', s).strip()
    return re.sub(r'\s+', '_', s) or os.path.splitext(res['arrange_file'])[0]


def _write_wav16(path, x, rate):
    x = np.asarray(x, dtype='<i2')
    with open(path, 'wb') as f:
        n = len(x) * 2
        f.write(b'RIFF' + struct.pack('<I', 36 + n) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate * 2, 2, 16))
        f.write(b'data' + struct.pack('<I', n))
        f.write(x.tobytes())


def extract(res, out_dir, log=None):
    """A take-ek kiírása WAV-ba (16 bit mono) és SoundPicture-projektmodell készítése.
    Visszaad: {'sample_rate', 'tracks': [{'track', 'pan', 'clips': [... 'path' ...]}], 'missing': []}"""
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    for t in res['takes']:
        if not t['file']:
            continue
        p = os.path.join(out_dir, t['file'])
        src, a, b = t['src']
        if log:
            log(T('Take kiírása: %s') % t['file'])
        _write_wav16(p, src[a:b], t['sample_rate'])
        paths[t['index'] - 1] = p
    # jelentés a régi eszközzel azonos formában
    with open(os.path.join(out_dir, 'takes.csv'), 'w', encoding='utf-8') as f:
        f.write('index;name;recorded;sample_rate;length_samples;channel;file;complete\n')
        for t in res['takes']:
            f.write('%d;%s;%s;%d;%d;%s;%s;%s\n' % (t['index'], t['name'], t['recorded'], t['sample_rate'], t['length_samples'],
                                                   t['dat_channel'], t['file'], t['complete']))
    with open(os.path.join(out_dir, 'header_copy1.bin'), 'wb') as f:
        f.write(res['header'])
    tracks = []
    for t in res['tracks']:
        clips = []
        for c in t['clips']:
            if c['take'] is None or c['take'] not in paths:
                continue
            clips.append(dict(name=c['name'], path=paths[c['take']], position=c['position'], source_start=c['source_start'],
                              length=c['length'], gain_start=c['gain_start'], gain_end=c['gain_end'], output=c['output']))
        if clips:
            outs = [c['output'] for c in clips]
            odd = sum(1 for o in outs if o % 2 == 1)
            pan = -1.0 if odd == len(outs) else 1.0 if odd == 0 else 0.0     # páratlan kimenet = bal, páros = jobb
            tracks.append(dict(track=t['track'], clips=clips, pan=pan))
    return dict(version=res['version'], sample_rate=res['sample_rate'], tracks=tracks, missing=[], folder=out_dir,
                arrange_file=res['arrange_file'], session_name=res['session_name'], backup_date=res['backup_date'])
