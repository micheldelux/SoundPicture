# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – AAF beolvasása (Nuendo, Cubase, Pro Tools, Soundscape, Media Composer stb. exportjai).

A kompozíció hangsávjait, a klipeket (pozíció, forrás-eltolás, hossz), a klip-hangerőt / fade-eket
(hangerő-paraméter pontjai, SourceClip fade-hosszak) és a crossfade-eket (Transition) olvassa.
A hangfájlokat a hivatkozott útvonalon keresi, onnan név szerint az AAF mappájában és alatta;
a beágyazott (embedded) hanganyagot WAV-ba bontja ki az AAF mellé."""
import os, re, struct
from i18n import T
from urllib.parse import unquote
import arr2aaf as A

# AAF osztálykódok (a tárolási CLSID 8. bájtja): csak segítség, a felismerés főleg a tulajdonságokon alapul
C_SEQUENCE, C_FILLER, C_OPGROUP, C_SOURCECLIP, C_TRANSITION = 0x0f, 0x09, 0x0a, 0x11, 0x17
C_COMPMOB, C_MASTERMOB, C_SOURCEMOB = 0x35, 0x36, 0x37
PAN_PARAM = bytes.fromhex('222396e4')       # ParameterDef_Pan eleje – ezt nem vesszük hangerőnek


class AafError(Exception):
    pass


class Obj:
    """Egy AAF-objektum: tulajdonságok és a gyerek-objektumok tulajdonság-azonosító szerint."""
    _re = re.compile(r'^(.*)-([0-9a-fA-F]+)(\{([0-9a-fA-F]+)\})?$')

    def __init__(self, node):
        self.node = node
        self.cls = node.clsid[7] if node.clsid and len(node.clsid) >= 8 and node.clsid[6] == 0 else None
        self.p = {}
        self.kids = {}
        self.streams = {}
        for c in node.children:
            if c.name == 'properties':
                self.p = {pid: v for pid, _, v in A.props(c.data)}
                continue
            if c.name.endswith(' index'):
                continue
            m = self._re.match(c.name)
            if not m:
                continue
            pid = int(m.group(2), 16)
            if c.typ == 2:
                self.streams[pid] = c.data
                continue
            idx = int(m.group(4), 16) if m.group(4) else 0
            self.kids.setdefault(pid, []).append((idx, c))
        for pid in self.kids:
            self.kids[pid] = [Obj(c) for _, c in sorted(self.kids[pid], key=lambda t: t[0])]

    def one(self, pid):
        k = self.kids.get(pid)
        return k[0] if k else None

    def many(self, pid):
        return self.kids.get(pid, [])

    def i64(self, pid, d=0):
        v = self.p.get(pid)
        if v is None:
            return d
        return struct.unpack('<q', v[:8])[0] if len(v) >= 8 else struct.unpack('<i', v[:4])[0]

    def u32(self, pid, d=0):
        v = self.p.get(pid)
        return struct.unpack('<I', v[:4])[0] if v and len(v) >= 4 else d

    def rat(self, pid, d=None):
        v = self.p.get(pid)
        if not v or len(v) < 8:
            return d
        n, de = struct.unpack('<ii', v[-8:])
        return (n, de) if de else d

    def text(self, pid):
        v = self.p.get(pid)
        return v.decode('utf-16le', 'replace').split('\0')[0] if v else ''


def _url_to_path(url):
    u = url.strip()
    if u.lower().startswith('file:'):
        u = u[5:]
        u = re.sub(r'^//localhost', '', u, flags=re.I)
        u = u.lstrip('/') if re.match(r'^/+[A-Za-z]:', u) else ('/' + u.lstrip('/'))
    return unquote(u)


class AafReader:
    def __init__(self, path, log=None):
        self.path = path
        self.log = log or (lambda s: None)
        root = A.load_nodes(path)
        hdr = next((c for c in root.children if c.name.startswith('Header')), None)
        if hdr is None:
            raise AafError(T('Ez nem AAF fájl (nincs Header).'))
        self.header = Obj(hdr)
        content = self.header.one(0x3b03)
        if content is None:
            raise AafError(T('Az AAF-ben nincs tartalom (ContentStorage).'))
        self.mobs = {}
        for m in content.many(0x1901):
            mid = m.p.get(0x4401)
            if mid:
                self.mobs[mid] = m
        self.essence = {}
        for e in content.many(0x1902):
            mid = e.p.get(0x2701)
            if mid:
                self.essence[mid] = e
        self.files = {}           # forrás-mob azonosító -> (útvonal, mintavétel) vagy None
        self.missing = []
        self.search_dirs = [os.path.dirname(os.path.abspath(path))]

    # ---------- mobok
    def comp_mobs(self):
        comps = [m for m in self.mobs.values() if m.cls == C_COMPMOB]
        if not comps:                              # tartalék: akire senki nem hivatkozik
            referenced = set()
            for m in self.mobs.values():
                self._collect_refs(m, referenced)
            comps = [m for mid, m in self.mobs.items() if mid not in referenced and not m.one(0x4701)]
        return comps

    def _collect_refs(self, o, acc):
        if 0x1101 in o.p:
            acc.add(o.p[0x1101])
        for lst in o.kids.values():
            for k in lst:
                self._collect_refs(k, acc)

    @staticmethod
    def slot_rate(slot):
        r = slot.rat(0x4b01)
        return r[0] / r[1] if r else None

    # ---------- idővonal kiértékelése
    def eval_segment(self, seg, pos, out, gain=None):
        """seg az idővonal 'pos' egységénél kezdődik. A klipeket (pos, hossz, forrás-hivatkozás, hangerőpontok) az out-ba gyűjti."""
        if seg is None:
            return 0
        ln = seg.i64(0x0202)
        if 0x1001 in seg.kids or seg.cls == C_SEQUENCE:              # Sequence
            cur = pos
            comps = seg.many(0x1001)
            for i, c in enumerate(comps):
                if 0x1801 in c.kids or 0x1802 in c.p or c.cls == C_TRANSITION:     # Transition: átfedés
                    tl = c.i64(0x0202)
                    cur -= tl
                    out.append(('xfade', cur, tl))
                    continue
                cl = self.eval_segment(c, cur, out, gain)
                cur += cl
            return ln or (cur - pos)
        if 0x0b02 in seg.kids or seg.cls == C_OPGROUP:               # OperationGroup (pl. hangerő)
            g = self._gain_points(seg) or gain
            ins = seg.many(0x0b02)
            if ins:
                self.eval_segment(ins[0], pos, out, g)
            return ln
        if 0x1101 in seg.p:                                          # SourceClip
            mid = seg.p[0x1101]
            if mid.strip(b'\0'):
                out.append(('clip', pos, ln, mid, seg.u32(0x1102, 1), seg.i64(0x1201), gain,
                            seg.i64(0x1202, 0) if 0x1202 in seg.p else 0, seg.i64(0x1204, 0) if 0x1204 in seg.p else 0))
            return ln
        return ln                                                    # Filler és minden más: csak idő telik

    def _gain_points(self, op):
        for par in op.many(0x0b03):
            pdef = par.p.get(0x4c01, b'')
            if pdef[:4] == PAN_PARAM:
                continue
            if 0x4d01 in par.p:                                      # ConstantValue
                r = par.rat(0x4d01)
                if r:
                    return [(0.0, r[0] / r[1]), (1.0, r[0] / r[1])]
            pts = []
            for cp in par.many(0x4e02):                              # VaryingValue pontjai
                v, t = cp.rat(0x1a02), cp.rat(0x1a03)
                if v and t:
                    pts.append((t[0] / t[1], v[0] / v[1]))
            if pts:
                pts.sort()
                if pts[0][0] > 0:
                    pts.insert(0, (0.0, pts[0][1]))
                if pts[-1][0] < 1:
                    pts.append((1.0, pts[-1][1]))
                return pts
        return None

    # ---------- forrás feloldása fájlig
    def resolve(self, mid, slot_id, start, rate_in, depth=0):
        """(fájl, forrás-eltolás mintában, fájl-mintavétel) vagy None. start: a hivatkozó idővonal egységében."""
        m = self.mobs.get(mid)
        if m is None or depth > 12:
            return None
        desc = m.one(0x4701)
        slots = m.many(0x4403)
        slot = next((s for s in slots if s.u32(0x4801) == slot_id), slots[0] if slots else None)
        srate = self.slot_rate(slot) if slot else None
        if desc is not None and (desc.many(0x2f01) or mid in self.essence):
            f = self._file_for(mid, m, desc)
            if f is None:
                return None
            path, frate = f
            units = srate or rate_in or frate
            return path, int(round(start * frate / units)), frate
        if slot is None:
            return None
        seg = slot.one(0x4803)
        # a slot szegmensében megkeressük, melyik klip fedi a 'start' pontot
        items = []
        self.eval_segment(seg, 0, items)
        for it in items:
            if it[0] != 'clip':
                continue
            _, p, ln, smid, sslot, sstart, _g, _fi, _fo = it
            if p <= start < p + max(ln, 1) or (ln == 0 and p == start):
                return self.resolve(smid, sslot, sstart + (start - p), srate, depth + 1)
        if items:
            it = next(i for i in items if i[0] == 'clip')
            return self.resolve(it[3], it[4], it[5] + start, srate, depth + 1)
        return None

    def _file_for(self, mid, mob, desc):
        if mid in self.files:
            return self.files[mid]
        rate = desc.rat(0x3001)
        frate = int(round(rate[0] / rate[1])) if rate else None
        res = None
        for loc in desc.many(0x2f01):
            url = loc.text(0x4001)
            if not url:
                continue
            p = _url_to_path(url)
            found = p if os.path.isfile(p) else self._search(os.path.basename(p.replace('\\', '/')))
            if found:
                res = found; break
        if res is None and mid in self.essence:
            res = self._extract_embedded(mid, mob, desc)
        if res is None:
            locs = desc.many(0x2f01)
            stored = _url_to_path(locs[0].text(0x4001)) if locs else None
            name = stored or mob.text(0x4402) or '?'
            if name not in self.missing:
                self.missing.append(name)
            if not stored:
                self.files[mid] = None
                return None
            # hiányzó fájl: a szegmens a tárolt útvonallal megmarad (a SoundPicture „hiányzó fájl”-ként mutatja)
            self.files[mid] = (stored, frate or 48000)
            return self.files[mid]
        self.search_dirs.append(os.path.dirname(res))
        if frate is None:
            import audio
            af = audio.get_file(res)
            frate = af.rate if af else 48000
        self.files[mid] = (os.path.abspath(res), frate)
        return self.files[mid]

    def _search(self, name):
        low = name.lower()
        for d in list(dict.fromkeys(self.search_dirs)):
            for r, _, fs in os.walk(d):
                for f in fs:
                    if f.lower() == low:
                        return os.path.join(r, f)
        return None

    def _extract_embedded(self, mid, mob, desc):
        """Beágyazott hanganyag kiírása WAV-ba az AAF melletti <név>_media mappába."""
        e = self.essence[mid]
        data = e.streams.get(0x2702)
        if not data:
            return None
        ch, rate, bits, big = 1, 48000, 16, False
        summ = desc.p.get(0x3801) or desc.p.get(0x3901)
        if summ and summ[:4] == b'RIFF':
            i = summ.find(b'fmt ')
            if i >= 0:
                _tag, ch, rate, _br, _al, bits = struct.unpack_from('<HHIIHH', summ, i + 8)
        elif summ and summ[:4] == b'FORM':
            i = summ.find(b'COMM')
            if i >= 0:
                ch, _n, bits = struct.unpack_from('>hIh', summ, i + 8)
                rate = int(_ext80(summ[i + 16:i + 26])); big = True
        else:                                                     # PCMDescriptor (SoundDescriptor tulajdonságai)
            r = desc.rat(0x3d03)
            if r:
                rate = int(round(r[0] / r[1]))
            ch = desc.u32(0x3d07, 1) or 1
            bits = desc.u32(0x3d01, 16) or 16
        if data[:4] == b'RIFF':                                   # teljes WAV-fájl van beágyazva
            raw = data; hdr = b''
        else:
            w = bits // 8
            if big:                                               # AIFC nagy-endián -> kis-endián
                import numpy as np
                b = np.frombuffer(data[:len(data) // w * w], np.uint8).reshape(-1, w)[:, ::-1]
                data = b.tobytes()
            hdr = (b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' +
                   struct.pack('<IHHIIHH', 16, 1, ch, rate, rate * ch * w, ch * w, bits) + b'data' + struct.pack('<I', len(data)))
            raw = data
        outdir = os.path.splitext(os.path.abspath(self.path))[0] + '_media'
        os.makedirs(outdir, exist_ok=True)
        nm = re.sub(r'[^0-9A-Za-z_\- ]', '_', mob.text(0x4402) or 'media').strip() or 'media'
        p = os.path.join(outdir, nm + '.wav'); k = 2
        while os.path.exists(p):
            p = os.path.join(outdir, '%s_%d.wav' % (nm, k)); k += 1
        with open(p, 'wb') as f:
            f.write(hdr); f.write(raw)
        self.log(T('Beágyazott hang kibontva: %s') % os.path.basename(p))
        return p

    # ---------- a teljes kompozíció
    def read(self):
        comps = self.comp_mobs()
        if not comps:
            raise AafError(T('Nincs kompozíció az AAF-ben.'))
        best = None
        for comp in comps:
            tracks = []
            for slot in comp.many(0x4403):
                er = self.slot_rate(slot)
                if not er or er < 8000 and not self._is_audio_slot(slot):
                    continue
                items = []
                self.eval_segment(slot.one(0x4803), 0, items)
                if any(i[0] == 'clip' for i in items):
                    tracks.append((slot.u32(0x4804, slot.u32(0x4801)), er, slot.text(0x4802), items))
            n = sum(len(t[3]) for t in tracks)
            if best is None or n > best[1]:
                best = ((comp, tracks), n)
        if best is None or not best[0][1]:
            raise AafError(T('A kompozícióban nincs hangsáv.'))
        comp, tracks = best[0]
        return comp.text(0x4402), tracks

    def _is_audio_slot(self, slot):
        # alacsony szerkesztési egységű (pl. 25 kép/s) hangsáv: ha a klipjei hangfájlhoz vezetnek
        items = []
        self.eval_segment(slot.one(0x4803), 0, items)
        for it in items:
            if it[0] == 'clip':
                return self.resolve(it[3], it[4], it[5], self.slot_rate(slot)) is not None
        return False


def _ext80(b):
    """80 bites IEEE kiterjesztett lebegőpontos (AIFF mintavétel)."""
    exp = ((b[0] & 0x7f) << 8) | b[1]
    mant = int.from_bytes(b[2:10], 'big')
    return 0.0 if exp == 0 and mant == 0 else mant * 2.0 ** (exp - 16383 - 63)


def _segments(pts, eps=0.002):
    """Hangerőpontokból (idő 0..1, érték) a töréspontok (az egyenes szakaszok összevonásával)."""
    if not pts:
        return [(0.0, 1.0, 1.0, 1.0)]
    keep = [pts[0]]
    for i in range(1, len(pts) - 1):
        (t0, v0), (t1, v1), (t2, v2) = keep[-1], pts[i], pts[i + 1]
        if t2 - t0 <= 0:
            continue
        lin = v0 + (v2 - v0) * (t1 - t0) / (t2 - t0)
        if abs(lin - v1) > eps * max(1.0, abs(v1)):
            keep.append(pts[i])
    keep.append(pts[-1])
    return [(a[0], b[0], a[1], b[1]) for a, b in zip(keep, keep[1:]) if b[0] > a[0]]


def load_aaf(path, project_rate=None, log=None):
    """AAF -> {'sample_rate', 'tracks': [{'track', 'name', 'clips': [...]}], 'missing', 'name'} – a Project.from_arr formátumában."""
    r = AafReader(path, log)
    name, tracks = r.read()
    rate = project_rate
    if rate is None:
        rates = [t[1] for t in tracks if t[1] >= 8000]
        rate = int(round(rates[0])) if rates else 48000
    out = []
    for ti, (phys, er, tname, items) in enumerate(tracks):
        k = rate / er                                     # idővonal-egység -> minta
        clips = []
        for it in items:
            if it[0] == 'xfade':
                continue
            _, pos, ln, mid, slot_id, start, gain, fade_in, fade_out = it
            res = r.resolve(mid, slot_id, start, er)
            if res is None:
                continue
            fpath, src, frate = res
            p0, L = int(round(pos * k)), int(round(ln * k))
            if L <= 0:
                continue
            nm = os.path.splitext(os.path.basename(fpath))[0][:23]
            segs = _segments(gain) if gain else [(0.0, 1.0, 1.0, 1.0)]
            for (t0, t1, g0, g1) in segs:
                a, b = int(round(t0 * L)), int(round(t1 * L))
                if b <= a:
                    continue
                clips.append(dict(name=nm, path=fpath, position=p0 + a, source_start=src + a, length=b - a,
                                  gain_start=g0, gain_end=g1))
            if fade_in or fade_out:                       # régi stílusú SourceClip-fade: külön rámpa-szegmens
                _apply_fades(clips, p0, L, int(round(fade_in * k)), int(round(fade_out * k)))
        # crossfade (Transition): az átfedés két végére fade
        for it in items:
            if it[0] == 'xfade':
                _, p, tl = it
                _apply_xfade(clips, int(round(p * k)), int(round(tl * k)))
        out.append(dict(track=ti + 1, name=tname, clips=clips))
    return dict(version='AAF', name=name, sample_rate=rate, tracks=[t for t in out if t['clips']] or out,
                missing=r.missing, files=sorted({c['path'] for t in out for c in t['clips']}))


def _split(clips, c, at):
    if not (c['position'] < at < c['position'] + c['length']):
        return None
    d = at - c['position']
    g = c['gain_start'] + (c['gain_end'] - c['gain_start']) * d / c['length']
    r = dict(c, position=at, source_start=c['source_start'] + d, length=c['length'] - d, gain_start=g)
    c['length'] = d; c['gain_end'] = g
    clips.append(r)
    return r


def _apply_fades(clips, p0, L, fin, fout):
    mine = [c for c in clips if p0 <= c['position'] < p0 + L]
    if fin > 0:
        for c in list(mine):
            if c['position'] == p0:
                _split(clips, c, p0 + min(fin, c['length'] - 1))
                c['gain_start'] = 0.0
                break
    if fout > 0:
        end = p0 + L
        for c in sorted([c for c in clips if p0 <= c['position'] < end], key=lambda c: -c['position']):
            r = _split(clips, c, end - min(fout, c['length'] - 1)) or c
            r['gain_end'] = 0.0
            break


def _apply_xfade(clips, p, tl):
    if tl <= 0:
        return
    for c in list(clips):
        if c['position'] < p < c['position'] + c['length'] and c['position'] + c['length'] <= p + tl + 1:
            r = _split(clips, c, p)
            if r:
                r['gain_end'] = 0.0                       # előző klip leúszik
        elif c['position'] == p and c['length'] > tl:
            _split(clips, c, p + tl)
            c['gain_start'] = 0.0                         # következő felúszik
