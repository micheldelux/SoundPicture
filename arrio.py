# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – Soundscape .ARR olvasás és AAF-export (az arr2aaf.py olvasójával és AAF-írójával)."""
import os, struct
from i18n import T
import arr2aaf as A

AUDIO_EXT = ('.wav', '.bwf', '.aif', '.aiff')


def _find(stored, arr_dir):
    """Hangfájl megkeresése: a tárolt teljes útvonal, majd név szerint az ARR mappájában és alatta."""
    if stored and os.path.isfile(stored):
        return os.path.abspath(stored)
    name = stored.replace('/', '\\').split('\\')[-1]
    return A.find_wav(name, arr_dir, os.path.dirname(stored.replace('\\', '/')))


def load_arr(path, log=print):
    """ARR -> {'sample_rate', 'tracks': [{'track', 'clips': [... 'path' ...]}], 'missing': [...]}"""
    m = A.parse(path)
    if m['version'] == 'AFFV2.8':
        b = open(path, 'rb').read()
        for t in m['tracks']:
            for c in t['clips']:
                o = A.REC0 + A.REC_SIZE * c['record'] + 0x44
                if o + 4 <= len(b):
                    c['flags'] = struct.unpack_from('<I', b, o)[0]
    arr_dir = os.path.dirname(os.path.abspath(path))
    resolved, missing = {}, []
    if m['version'] in ('AFFV2.1', 'AFFV2.2'):
        idmap = {}
        for r, _, fs in os.walk(arr_dir):
            for f in fs:
                if f.lower().endswith(('.tak1a', '.atak1a')):
                    k = A.tak_id(os.path.join(r, f))
                    if k:
                        idmap.setdefault(k, os.path.join(r, f))
        outdir = os.path.splitext(os.path.abspath(path))[0] + '_wav'
        for fid in m['files']:
            key = fid[3:]
            if key in idmap:
                tk = idmap[key]
                w = os.path.join(outdir, os.path.splitext(os.path.basename(tk))[0] + '.wav')
                if not os.path.isfile(w):
                    os.makedirs(outdir, exist_ok=True)
                    log('TAK -> WAV: ' + os.path.basename(tk))
                    A.tak_to_wav(tk, w)
                resolved[fid] = w
    for t in m['tracks']:
        for c in t['clips']:
            f = c['file']
            if f is None:
                c['path'] = None; continue
            if f not in resolved:
                resolved[f] = None if f.startswith('id:') else _find(f, arr_dir)
            c['path'] = resolved[f]
            if c['path'] is None and f not in missing:
                missing.append(f)
    m['missing'] = missing
    return m


# ======================================================================================
# Sztereó fájlok a Soundscape / AAF felé: a Soundscape mono sávokkal dolgozik, ezért a sztereó
# fájlok bal és jobb csatornája külön mono fájlba kerül, a sztereó sáv pedig két mono sáv lesz.
MONO_DIR = 'SoundPicture_mono'


def _channels(path):
    import audio
    af = audio.get_file(path) if path else None
    return af.channels if af is not None else 1


def mono_pair(path, log=None):
    """A sztereó fájl két mono változata (bal, jobb) a fájl melletti SoundPicture_mono mappában.
    Már meglévő, frissebb példányt nem ír újra. A formátum (16/24 bit, 32 bit float) megmarad."""
    import audio
    af = audio.get_file(path)
    d = os.path.join(os.path.dirname(os.path.abspath(path)), MONO_DIR)
    base = os.path.splitext(os.path.basename(path))[0]
    outs = [os.path.join(d, '%s_%s.wav' % (base, c)) for c in 'LR']
    mt = os.path.getmtime(path)
    if all(os.path.isfile(o) and os.path.getmtime(o) >= mt for o in outs):
        return outs
    os.makedirs(d, exist_ok=True)
    fmt = '32f' if af.float else {2: '16', 3: '24'}.get(af.width, '24')
    if log:
        log(T('Sztereó fájl szétbontása két mono fájlra: %s') % os.path.basename(path))
    tmp = [o + '.tmp' for o in outs]
    ws = [audio.WavWriter(t, af.rate, fmt) for t in tmp]
    try:
        step = 1 << 20
        for s0 in range(0, af.frames, step):
            x = af.read(s0, min(step, af.frames - s0))
            ws[0].write(x[:, 0]); ws[1].write(x[:, 1])
    finally:
        for w in ws:
            w.close()
    for t, o in zip(tmp, outs):
        os.replace(t, o)
        audio.forget(o)
    return outs


def mono_tracks(project, log=None):
    """A projekt sávjai Soundscape-kompatibilis (mono) formában, a rejtett/némított szegmensek nélkül:
    [(sáv neve, [Part-szerű tuple-ök], pan)] – a sztereó sávokból (vagy sztereó fájlt tartalmazó sávokból) két sáv lesz."""
    out, split = [], 0
    for t in project.tracks:
        parts = [p for p in t.parts if not t.inactive and p.path and not p.muted and not p.off and p.length > 0]
        st = [p for p in parts if _channels(p.path) >= 2]
        if not st:
            out.append((t.name, [(p.name, p.path, p.pos, p.src, max(1, p.length), p.g0, p.g1, p.flags) for p in parts], None))
            continue
        split += 1
        sides = ([], [])
        for p in parts:
            if _channels(p.path) >= 2:
                pair = mono_pair(p.path, log)
                for c in range(2):
                    nm = (p.name[:21].rstrip() + (' L', ' R')[c])
                    sides[c].append((nm, pair[c], p.pos, p.src, max(1, p.length), p.g0, p.g1, p.flags))
            else:                                     # mono szegmens a sztereó sávon: mindkét oldalra (középre szól)
                for c in range(2):
                    sides[c].append((p.name, p.path, p.pos, p.src, max(1, p.length), p.g0, p.g1, p.flags))
        out.append((t.name + ' L', sides[0], -1.0))
        out.append((t.name + ' R', sides[1], 1.0))
    return out, split


def export_aaf(project, out_path, log=None):
    """A SoundPicture projektjéből AAF az arr2aaf.build_aaf-fal (sávok, szegmensek, hangerő, fade)."""
    files, tracks = [], []
    mt, project.last_split = mono_tracks(project, log)         # az AAF-író mono fájlokat vár: a sztereó sáv két mono sáv lesz
    for ti, (_nm, parts, _pan) in enumerate(mt):
        clips = []
        for name, path, pos, src, ln, g0, g1, _fl in sorted(parts, key=lambda c: c[2]):
            if path not in files:
                files.append(path)
            clips.append({'name': name, 'position': pos, 'source_start': src, 'length': ln,
                          'gain_start': g0, 'gain_end': g1, 'file': path, 'file_index': files.index(path)})
        if clips:
            tracks.append({'track': ti + 1, 'clips': clips})
    if not tracks:
        raise ValueError(T('Nincs exportálható szegmens.'))
    model = {'version': 'Hangkep', 'sample_rate': project.rate, 'folder': '',
             'files': [os.path.basename(f) for f in files], 'tracks': tracks}
    wav = {}
    for i, f in enumerate(files):
        summary, nsamp, rate, ch = A.wav_info(f)
        wav[i] = (summary, nsamp, A.path_to_url(f))
    root = A.build_aaf(model, A._template_bytes(), wav)
    A.write_cfb(root, out_path)
    return out_path


# ======================================================================================
# ARR (AFFV2.8, Soundscape 7.x) írása
_TAIL = bytes.fromhex('0044ac0000190000000400000004000000e02e0000000000000000000001000000000000000000000000000000000000000000000000000000e8030000e8030000000000000000000044ac00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000')
_SLOT = 0x30
_NSLOT = 256


def _rec_template():
    r = bytearray(A.REC_SIZE)
    struct.pack_into('<I', r, 0x44, 64)
    struct.pack_into('<I', r, 0x64, 0xFFFF0003)
    struct.pack_into('<I', r, 0x6C, 0xFF00FFFF)
    struct.pack_into('<I', r, 0x70, 0xFF00FFFF)
    return r


def _winpath(p):
    p = os.path.abspath(p) if not (len(p) > 1 and p[1] == ':') else p
    return p.replace('/', '\\')


def write_arr(tracks, rate, out_path, file_order=None, stored_path=None):
    """tracks: [[(név, hangfájl, pozíció, forráskezdet, hossz, g0, g1[, jelzők]), ...], ...] sávonként (max. 256 sáv).
    A hangfájloknak és az ARR-nek ugyanazon a meghajtón kell lenniük, teljes útvonallal."""
    import struct as S
    if len(tracks) > _NSLOT:
        raise ValueError(T('Legfeljebb %d sáv menthető ARR-be.') % _NSLOT)
    files = list(file_order or [])
    for tr in tracks:
        for c in tr:
            if c[1] not in files:
                files.append(c[1])
    files = [_winpath(f) for f in files]
    arr_full = stored_path or _winpath(out_path)
    # könyvtárfa (mélységi bejárás sorrendjében, mint a Soundscape)
    allp = files + [arr_full]
    tree = {}
    for f in allp:
        parts = f.split('\\')
        node = tree
        for d in parts[:-1]:
            node = node.setdefault(d, {})
    strings = bytearray()

    def addstr(s):
        o = len(strings); strings.extend(s.encode('cp1252', 'replace') + b'\0'); return o
    dirs, dir_index = [], {}
    file_entries = {}

    def walk(node, path, parent):
        for name in node:
            full = (path + '\\' + name) if path else name
            o = addstr(name)
            dir_index[full] = len(dirs)
            dirs.append((0 if parent == 0xFFFFFFFF else 1, parent, o))
            for i, f in enumerate(allp):
                if f.rsplit('\\', 1)[0] == full and i not in file_entries:
                    file_entries[i] = (2, dir_index[full], addstr(f.rsplit('\\', 1)[1]))
            walk(node[name], full, dir_index[full])
    walk(tree, '', 0xFFFFFFFF)
    fent = [file_entries[i] for i in range(len(allp))]
    fidx = {f: i for i, f in enumerate(files)}
    # rekordok
    recs, heads, slots = [], [0xFFFFFFFF] * _NSLOT, {}
    tpl = _rec_template()
    for ti, tr in enumerate(tracks):
        clips = sorted(tr, key=lambda c: c[2])
        if not clips:
            continue
        heads[ti] = len(recs)
        slots[ti] = True
        for k, c in enumerate(clips):
            name, f, pos, src, ln, g0, g1 = c[:7]
            r = bytearray(tpl)
            nm = name.encode('cp1252', 'replace')[:23]
            r[4:4 + len(nm)] = nm
            S.pack_into('<I', r, 0x00, int(pos))
            S.pack_into('<I', r, 0x48, ti + 1)
            if len(c) > 7:
                S.pack_into('<I', r, 0x44, c[7])
            S.pack_into('<I', r, 0x50, max(0, min(65535, int(round(g0 * A.UNITY)))))
            S.pack_into('<I', r, 0x54, max(0, min(65535, int(round(g1 * A.UNITY)))))
            S.pack_into('<I', r, 0x58, fidx[_winpath(f)])
            S.pack_into('<I', r, 0x5C, int(src))
            S.pack_into('<I', r, 0x60, int(ln))
            S.pack_into('<I', r, 0x7C, len(recs) + 1 if k < len(clips) - 1 else 0xFFFFFFFF)
            recs.append(bytes(r))
    out = bytearray(b'AFFV2.8\0')
    out += S.pack('<I', len(recs))
    for k in range(_NSLOT):
        e = bytearray(_SLOT)
        if k in slots:
            S.pack_into('<II', e, 32, k + 1, 0); S.pack_into('<I', e, 40, 3)
        out += e
    assert len(out) == A.HEAD0
    out += S.pack('<%dI' % _NSLOT, *heads)
    assert len(out) == A.REC0
    for r in recs:
        out += r
    out += S.pack('<III', 0, 0xFFFFFFFF, len(files)) + b'\0' * (8 * len(files))
    out += S.pack('<I', len(dirs))
    for d in dirs:
        out += S.pack('<III', *d)
    out += S.pack('<I', len(fent) + 1)
    for e in fent:
        out += S.pack('<III', *e)
    out += S.pack('<II', 2, 0)
    out += S.pack('<II', len(strings), len(strings) + 1) + strings
    tail = bytearray(_TAIL)
    S.pack_into('<I', tail, 1, rate); S.pack_into('<I', tail, 73, rate)
    out += tail
    tmp = out_path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(out)
    os.replace(tmp, out_path)
    return len(recs)


def save_arr(project, out_path, log=None):
    """ARR mentése. A sztereó sávok két mono sávként (… L / … R) kerülnek bele; a darabszám a project.last_split-ben."""
    mt, project.last_split = mono_tracks(project, log)
    tracks = [parts for _nm, parts, _pan in mt]
    while tracks and not tracks[-1]:
        tracks.pop()
    if len(tracks) > _NSLOT:
        raise ValueError(T('A sztereó sávok két mono sávvá bontásával %d sáv lenne; a Soundscape legfeljebb %d sávot kezel.') % (len(tracks), _NSLOT))
    return write_arr(tracks, project.rate, out_path)
