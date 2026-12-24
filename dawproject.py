# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – DAWproject (.dawproject) beolvasása és írása.

Nyílt projekt-cserformátum (Bitwig, PreSonus; Cubase / Nuendo 14.0.20-tól Pro és Artist, Studio One, Bitwig).
Átjön: hangsávok (név, hangerő, panoráma, némítás), hangklipek (hely, forrás-eltolás, hossz, fade-ek),
markerek. A klipek nyújtása (warp) és az automatizáció nem; MIDI sem."""
import os, re, zipfile
import xml.etree.ElementTree as ET
from i18n import T


class DawError(Exception):
    pass


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


# ------------------------------------------------------------------ beolvasás
def load_dawproject(path, log=None):
    try:
        z = zipfile.ZipFile(path)
        root = ET.fromstring(z.read('project.xml'))
    except Exception as e:
        raise DawError(T('Ez nem olvasható DAWproject fájl: %s') % e)
    bpm = 120.0
    tr = root.find('Transport')
    if tr is not None and tr.find('Tempo') is not None:
        bpm = _f(tr.find('Tempo').get('value'), 120.0) or 120.0
    spb = 60.0 / bpm                                         # másodperc / ütés
    unit_s = lambda u: spb if (u or 'beats') == 'beats' else 1.0
    tracks, order = {}, []

    def walk_struct(el):
        for t in el.findall('Track'):
            ch = t.find('Channel')
            ctype = t.get('contentType', '')
            info = dict(name=t.get('name', ''), audio='audio' in ctype, vol=1.0, pan=0.0, mute=False)
            if ch is not None:
                v = ch.find('Volume'); p = ch.find('Pan'); m = ch.find('Mute')
                if v is not None:
                    info['vol'] = _f(v.get('value'), 1.0) if v.get('unit', 'linear') == 'linear' else 10 ** (_f(v.get('value')) / 20)
                if p is not None:
                    pv = _f(p.get('value'), 0.5)
                    info['pan'] = pv * 2 - 1 if p.get('unit', 'normalized') == 'normalized' else max(-1, min(1, pv))
                if m is not None:
                    info['mute'] = m.get('value') == 'true'
                if ch.get('role') == 'master':
                    info['audio'] = False
            tracks[t.get('id')] = info
            order.append(t.get('id'))
            walk_struct(t)
    st = root.find('Structure')
    if st is not None:
        walk_struct(st)
    base = os.path.dirname(os.path.abspath(path))
    media = os.path.splitext(os.path.abspath(path))[0] + '_media'
    names = set(z.namelist())
    missing, rates, extracted = [], [], {}

    def file_of(fr):
        p = fr.get('path', '')
        if fr.get('external') == 'true':
            c = p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))
            if not os.path.isfile(c):
                alt = os.path.join(base, os.path.basename(p.replace('\\', '/')))
                c = alt if os.path.isfile(alt) else c
            if not os.path.isfile(c) and c not in missing:
                missing.append(c)
            return c
        if p in extracted:
            return extracted[p]
        if p in names:
            os.makedirs(media, exist_ok=True)
            out = os.path.join(media, os.path.basename(p))
            if not os.path.isfile(out) or os.path.getsize(out) != z.getinfo(p).file_size:
                with z.open(p) as src, open(out, 'wb') as dst:
                    while True:
                        b = src.read(1 << 20)
                        if not b:
                            break
                        dst.write(b)
            extracted[p] = out
            return out
        missing.append(p)
        return os.path.join(media, os.path.basename(p))

    clips_by = {tid: [] for tid in order}
    markers = []

    def warp_map(warps, t):
        """Warp-pontok: klip-idő → forrás-másodperc (lineárisan)."""
        if not warps:
            return t
        warps = sorted(warps)
        if t <= warps[0][0]:
            (a, b), (c, d) = warps[0], warps[1] if len(warps) > 1 else (warps[0][0] + 1, warps[0][1] + 1)
        elif t >= warps[-1][0]:
            (a, b), (c, d) = warps[-2] if len(warps) > 1 else (warps[-1][0] - 1, warps[-1][1] - 1), warps[-1]
        else:
            k = max(i for i, w in enumerate(warps) if w[0] <= t)
            (a, b), (c, d) = warps[k], warps[k + 1]
        return b + (d - b) * (t - a) / (c - a) if c != a else b

    def add_clip(tid, clip, lane_unit, off_s):
        u = unit_s(lane_unit)
        pos = off_s + _f(clip.get('time')) * u
        dur = _f(clip.get('duration')) * u
        cu = clip.get('contentTimeUnit') or lane_unit
        ps = _f(clip.get('playStart'))
        fu = unit_s(clip.get('fadeTimeUnit') or lane_unit)
        fin, fout = _f(clip.get('fadeInTime')) * fu, _f(clip.get('fadeOutTime')) * fu
        enabled = clip.get('enable') != 'false'
        for content in clip:
            if content.tag == 'Warps':
                audio = content.find('Audio')
                if audio is None:
                    continue
                wu = content.get('timeUnit') or cu
                cs = unit_s(content.get('contentTimeUnit') or 'seconds')
                wp = [(_f(w.get('time')) * unit_s(wu), _f(w.get('contentTime')) * cs) for w in content.findall('Warp')]
                src = warp_map(wp, ps * unit_s(cu))
                end = warp_map(wp, ps * unit_s(cu) + dur)
                stretch = (end - src) / dur if dur > 0 else 1.0
                _emit(tid, audio, pos, dur, src, fin, fout, enabled, clip.get('name'), stretch)
            elif content.tag == 'Audio':
                src = ps * unit_s(cu if cu else 'seconds')
                _emit(tid, content, pos, dur, src, fin, fout, enabled, clip.get('name'), 1.0)
            elif content.tag == 'Clips':                      # beágyazott klipek (konténer)
                for c in content.findall('Clip'):
                    add_clip(tid, c, content.get('timeUnit') or cu, pos - ps * unit_s(cu))

    def _emit(tid, audio, pos, dur, src, fin, fout, enabled, name, stretch):
        fr = audio.find('File')
        if fr is None:
            return
        f = file_of(fr)
        sr = int(_f(audio.get('sampleRate'), 0)) or None
        if sr:
            rates.append(sr)
        clips_by.setdefault(tid, []).append(dict(file=f, pos=pos, dur=dur, src=src, fin=fin, fout=fout, enabled=enabled,
                                                 name=name or os.path.splitext(os.path.basename(f))[0], stretch=stretch))

    def walk_lanes(el, unit, tid):
        unit = el.get('timeUnit') or unit
        tid = el.get('track') or tid
        for c in el:
            if c.tag == 'Lanes':
                walk_lanes(c, unit, tid)
            elif c.tag == 'Clips':
                u2 = c.get('timeUnit') or unit
                t2 = c.get('track') or tid
                for clip in c.findall('Clip'):
                    add_clip(t2, clip, u2, 0.0)
            elif c.tag in ('Markers', 'markers'):
                for m in c.findall('Marker'):
                    markers.append((_f(m.get('time')) * unit_s(c.get('timeUnit') or unit), m.get('name') or ''))
    arr = root.find('Arrangement')
    if arr is not None:
        for c in arr:
            if c.tag == 'Lanes':
                walk_lanes(c, 'beats', None)
            elif c.tag in ('Markers', 'markers'):
                for m in c.findall('Marker'):
                    markers.append((_f(m.get('time')) * unit_s(c.get('timeUnit') or 'beats'), m.get('name') or ''))
    import audio as _audio
    rate = None
    for c in (c for v in clips_by.values() for c in v):
        af = _audio.get_file(c['file']) if os.path.isfile(c['file']) else None
        if af is not None:
            rate = af.rate; break
    rate = rate or (rates[0] if rates else 48000)
    out_tracks = []
    warped = 0
    for tid in [t for t in order if t in clips_by] + [t for t in clips_by if t not in order]:
        cl = clips_by.get(tid) or []
        info = tracks.get(tid, dict(name='', vol=1.0, pan=0.0, mute=False, audio=True))
        if not cl and not info.get('audio'):
            continue
        clips = []
        for c in cl:
            if abs(c['stretch'] - 1.0) > 0.002:
                warped += 1
            L = int(round(c['dur'] * rate))
            if L <= 0:
                continue
            d = dict(name=(c['name'] or '')[:23], path=c['file'], position=int(round(c['pos'] * rate)),
                     source_start=max(0, int(round(c['src'] * rate))), length=L, gain_start=1.0, gain_end=1.0,
                     muted=not c['enabled'])
            clips.append(d)
            fi, fo = int(round(c['fin'] * rate)), int(round(c['fout'] * rate))
            if fi >= L - 2 and fi > 0:                       # a teljes klip felúszás / leúszás
                d['gain_start'] = 0.0; fi = 0
            if fo >= L - 2 and fo > 0:
                d['gain_end'] = 0.0; fo = 0
            if fi > 0 or fo > 0:
                from aafimport import _apply_fades
                _apply_fades(clips, d['position'], L, fi, fo)
        out_tracks.append(dict(track=len(out_tracks) + 1, name=info['name'], clips=clips, vol=info['vol'], pan=info['pan'],
                               mute=info['mute']))
    return dict(version='DAWPROJECT', name=os.path.splitext(os.path.basename(path))[0], sample_rate=rate, tracks=out_tracks,
                missing=missing, tempo=bpm, warped=warped,
                markers=[(int(round(t * rate)), n) for t, n in sorted(markers)],
                files=sorted({c['path'] for t in out_tracks for c in t['clips']}))


# ------------------------------------------------------------------ írás
def save_dawproject(project, path, embed=False, progress=None):
    """A SoundPicture-projekt DAWproject-ként (ütésben mért idővonal, warp-pontokkal, ahogy a Cubase is írja)."""
    import audio as _audio
    pr = project
    rate = pr.rate
    bpm = float(getattr(pr, 'tempo', 120.0) or 120.0)
    spb = 60.0 / bpm
    beats = lambda samples: samples / rate / spb
    ids = [0]

    def nid():
        ids[0] += 1
        return 'id%d' % ids[0]

    def sub(parent, tag, **kw):
        e = ET.SubElement(parent, tag)
        for k, v in kw.items():
            if v is not None:
                e.set(k, v if isinstance(v, str) else (('true' if v else 'false') if isinstance(v, bool) else repr(float(v)) if isinstance(v, float) else str(v)))
        return e
    root = ET.Element('Project', version='1.0')
    sub(root, 'Application', name='SoundPicture', version='1')
    tr = sub(root, 'Transport')
    sub(tr, 'Tempo', id=nid(), unit='bpm', value=bpm, min=20.0, max=999.0, name='Tempo')
    num, den = getattr(pr, 'meter', (4, 4)) if isinstance(getattr(pr, 'meter', None), (tuple, list)) else (4, 4)
    sub(tr, 'TimeSignature', id=nid(), numerator=int(num), denominator=int(den))
    st = sub(root, 'Structure')
    master_ch = nid()
    tids = []
    tracks = [t for t in pr.tracks if not getattr(t, 'inactive', False)]     # az inaktív (bounce-olt) eredetik nem kellenek
    for ti, t in enumerate(tracks):
        tid = nid()
        tids.append(tid)
        te = sub(st, 'Track', id=tid, name=t.name or ('Audio %d' % (ti + 1)), contentType='audio', loaded=True)
        ch = sub(te, 'Channel', id=nid(), role='regular', audioChannels=2, destination=master_ch, solo=bool(t.solo))
        sub(ch, 'Mute', id=nid(), value=bool(t.mute), name='Mute')
        sub(ch, 'Pan', id=nid(), unit='normalized', value=(float(t.pan) + 1) / 2, min=0.0, max=1.0, name='Pan')
        sub(ch, 'Volume', id=nid(), unit='linear', value=float(t.gain), min=0.0, max=2.0, name='Volume')
    mt = sub(st, 'Track', id=nid(), name='Master', contentType='audio notes', loaded=True)
    mch = sub(mt, 'Channel', id=master_ch, role='master', audioChannels=2)
    sub(mch, 'Volume', id=nid(), unit='linear', value=float(pr.master), min=0.0, max=2.0, name='Volume')
    arr = sub(root, 'Arrangement', id=nid())
    lanes = sub(arr, 'Lanes', id=nid(), timeUnit='beats')
    zfiles = {}
    skipped = 0
    for ti, t in enumerate(tracks):
        clips = sub(lanes, 'Clips', id=nid(), track=tids[ti])
        for p in sorted(t.parts, key=lambda q: q.pos):
            if getattr(p, 'off', False) or p.length <= 0:
                continue
            af = _audio.get_file(p.path) if p.path and os.path.isfile(p.path) else None
            sr = af.rate if af else rate
            nch = af.channels if af else 1
            dur_s = (af.frames / sr) if af else (p.src + p.length) / rate
            if embed and af is not None:
                arc = 'audio/' + os.path.basename(p.path)
                k = 2
                while arc in zfiles and zfiles[arc] != p.path:
                    arc = 'audio/%d_%s' % (k, os.path.basename(p.path)); k += 1
                zfiles[arc] = p.path
                fpath, ext = arc, False
            else:
                fpath, ext = os.path.abspath(p.path), True
            fi = fo = None
            if p.g0 == 0 and p.g1 > 0:
                fi = beats(p.length)
            if p.g1 == 0 and p.g0 > 0:
                fo = beats(p.length)
            if (p.g0 not in (0, 1) or p.g1 not in (0, 1)) and not (p.g0 == p.g1 == 1):
                skipped += 1
            c = sub(clips, 'Clip', time=beats(p.pos), duration=beats(p.length), playStart=0.0, contentTimeUnit='beats',
                    name=p.name, enable=None if not p.muted else False,
                    fadeTimeUnit='beats' if (fi or fo) else None, fadeInTime=fi, fadeOutTime=fo)
            w = sub(c, 'Warps', id=nid(), timeUnit='beats', contentTimeUnit='seconds')
            a = sub(w, 'Audio', id=nid(), algorithm='raw', channels=int(nch), sampleRate=int(sr), duration=float(dur_s))
            sub(a, 'File', path=fpath, external=ext)
            sub(w, 'Warp', time=0.0, contentTime=p.src / rate)
            sub(w, 'Warp', time=beats(p.length), contentTime=(p.src + p.length) / rate)
    if pr.markers:
        mk = sub(arr, 'Markers', id=nid(), timeUnit='beats')
        names = getattr(pr, 'marker_names', {}) or {}
        for n, s in sorted(pr.markers.items(), key=lambda kv: kv[1]):
            sub(mk, 'Marker', time=beats(s), name=names.get(n) or str(n))
    ET.indent(root) if hasattr(ET, 'indent') else None
    xml = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(root, encoding='utf-8')
    meta = ET.Element('MetaData')
    ET.SubElement(meta, 'Title').text = os.path.splitext(os.path.basename(path))[0]
    mxml = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + ET.tostring(meta, encoding='utf-8')
    tmp = path + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('project.xml', xml)
        z.writestr('metadata.xml', mxml)
        for i, (arc, src) in enumerate(zfiles.items()):
            z.write(src, arc, compress_type=zipfile.ZIP_STORED)
            if progress:
                progress((i + 1) / max(1, len(zfiles)))
    os.replace(tmp, path)
    return dict(clips=sum(1 for _ in re.finditer(b'<Clip ', xml)), files=len(zfiles), gain_lost=skipped)
