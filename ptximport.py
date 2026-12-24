# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
# Portions ported from ptformat (Ardour), Copyright (C) Damien Zammit, Robin Gareus,
# LGPL v2.1 or later – used here under the GPL v3 as LGPL v2.1 section 3 permits.
"""SoundPicture – Pro Tools session (.ptx, .ptf, .pts) beolvasása – kísérleti.

A formátum zárt; ez az Ardour „ptformat” könyvtárának (Damien Zammit, Robin Gareus, LGPL-2.1)
nyilvános visszafejtésén alapul: a sávok, a hangklipek helye, forrás-eltolása és hossza,
valamint a hangfájlok neve jön át. Hangerő-görbe, fade, plugin, keverő NEM."""
import os
from i18n import T

ZMARK = 0x5A
ZERO_TICKS = 0xe8d4a51000


class PtxError(Exception):
    pass


class _Block:
    __slots__ = ('btype', 'size', 'ctype', 'offset', 'child')


class PTF:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            raw = bytearray(f.read())
        if len(raw) < 0x14:
            raise PtxError(T('Ez nem Pro Tools session.'))
        self.d = self._unxor(raw)
        self.be = False
        self._version()
        if not 5 <= self.version <= 12:
            raise PtxError(T('Nem ismert Pro Tools sessionverzió (%d).') % self.version)
        self.blocks = []
        i = 20
        n = len(self.d)
        while i < n:
            b = self._block_at(i, None)
            if b is not None:
                self.blocks.append(b)
                i += b.size + 7 if b.size else 1
            else:
                i += 1
        self.rate = 0
        for b in self.blocks:
            if b.ctype == 0x1028:
                self.rate = self.u4(b.offset + 4)
        if not 44100 <= self.rate <= 192000:
            raise PtxError(T('A session mintavétele nem olvasható.'))
        self.wavs = []
        self.regions = []
        self.tracks = []      # (index, név, régió)
        self._audio()
        self._rest()

    # ---------- visszafejtés
    @staticmethod
    def _gen_delta(value, mul, negative):
        for i in range(256):
            if (i * mul) & 0xff == value:
                return (-i) & 0xff if negative else i
        return 0

    def _unxor(self, raw):
        xtype, xval = raw[0x12], raw[0x13]
        if xtype == 0x01:
            delta = self._gen_delta(xval, 53, False)
        elif xtype == 0x05:
            delta = self._gen_delta(xval, 11, True)
        else:
            raise PtxError(T('Ez nem Pro Tools session (ismeretlen titkosítás).'))
        key = bytes((i * delta) & 0xff for i in range(256))
        out = bytearray(raw)
        if xtype == 0x01:
            for i in range(0x14, len(out)):
                out[i] ^= key[i & 0xff]
        else:
            for i in range(0x14, len(out)):
                out[i] ^= key[(i >> 12) & 0xff]
        return bytes(out)

    # ---------- olvasók
    def _rd(self, pos, n, be=None):
        be = self.be if be is None else be
        return int.from_bytes(self.d[pos:pos + n], 'big' if be else 'little')

    def u2(self, p):
        return self._rd(p, 2)

    def u4(self, p):
        return self._rd(p, 4)

    def u5(self, p):
        return self._rd(p, 5)

    def u8(self, p):
        return self._rd(p, 8)

    def string(self, pos):
        n = self.u4(pos)
        return self.d[pos + 4:pos + 4 + n].decode('utf-8', 'replace'), n

    def _version(self):
        d = self.d
        if d[0] != 0x03 and d.find(b'0010111100101011', 0, 0x100) != 1:
            raise PtxError(T('Ez nem Pro Tools session.'))
        self.be = bool(d[0x11])
        b = self._block_at(0x1f, None, shallow=True)
        if b is None:
            v = d[0x40] or d[0x3d] or (d[0x3a] + 2)
        elif b.ctype == 0x0003:
            s, n = self.string(b.offset + 3)
            v = self.u4(b.offset + 3 + n + 8)
        elif b.ctype == 0x2067:
            v = 2 + self.u4(b.offset + 20)
        else:
            v = 0
        self.version = v

    def _block_at(self, pos, parent, shallow=False):
        d = self.d
        if pos + 9 > len(d) or d[pos] != ZMARK:
            return None
        mx = parent.size + parent.offset if parent else len(d)
        b = _Block()
        b.btype = self.u2(pos + 1)
        b.size = self.u4(pos + 3)
        b.ctype = self.u2(pos + 7)
        b.offset = pos + 7
        b.child = []
        if b.size + b.offset > mx or b.btype & 0xff00:
            return None
        if shallow:
            return b
        i = 13 if b.ctype == 0x1004 else 1
        while i < b.size and pos + i < mx:
            c = self._block_at(pos + i, b)
            if c is not None:
                b.child.append(c)
                i += c.size + 7
            else:
                i += 1
        return b

    # ---------- tartalom
    def _audio(self):
        for b in self.blocks:
            if b.ctype != 0x1004:
                continue
            nwavs = self.u4(b.offset + 2)
            for c in b.child:
                if c.ctype != 0x103a:
                    continue
                pos = c.offset + 11
                n = 0
                while pos < c.offset + c.size and n < nwavs:
                    name, ln = self.string(pos)
                    pos += ln + 4
                    wtype = self.d[pos:pos + 4]
                    pos += 9
                    low = name.lower()
                    if '.grp' in low or 'Audio Files' in name or 'Fade Files' in name:
                        continue
                    ok_types = (b'WAVE', b'EVAW', b'AIFF', b'FFIA', b'fFXM', b'MXFf', b'Sd2f', b'f2dS')
                    if self.version < 10:
                        if not any(t in wtype for t in ok_types):
                            continue
                    elif wtype[:1] != b'\0':
                        if not any(t in wtype for t in ok_types[:6]):
                            continue
                    elif not any(e in low for e in ('.wav', '.aif', '.mxf')):
                        continue
                    self.wavs.append(dict(index=n, name=name, length=0))
                    n += 1
        k = 0
        for b in self.blocks:
            if b.ctype != 0x1004:
                continue
            for c in b.child:
                if c.ctype == 0x1003:
                    for e in c.child:
                        if e.ctype == 0x1001 and k < len(self.wavs):
                            self.wavs[k]['length'] = self.u8(e.offset + 8)
                            k += 1

    def _three_point(self, j):
        d = self.d
        if self.be:
            ob, lb, sb = (d[j + 4] & 0xf0) >> 4, (d[j + 3] & 0xf0) >> 4, (d[j + 2] & 0xf0) >> 4
        else:
            ob, lb, sb = (d[j + 1] & 0xf0) >> 4, (d[j + 2] & 0xf0) >> 4, (d[j + 3] & 0xf0) >> 4
        rd = lambda p, n: int.from_bytes(d[p:p + n], 'little') if 1 <= n <= 5 else 0
        offset = rd(j + 5, ob); j += ob
        length = rd(j + 5, lb); j += lb
        start = rd(j + 5, sb)
        return start, offset, length

    def _rest(self):
        ridx = 0
        for b in self.blocks:
            if b.ctype in (0x100b, 0x262a):
                for c in b.child:
                    if c.ctype in (0x1008, 0x2629) and c.child:
                        j = c.offset + 11
                        name, ln = self.string(j)
                        j += ln + 4
                        start, off, length = self._three_point(j)
                        dblk = c.child[0]
                        fidx = self.u4(dblk.offset + dblk.size)
                        self.regions.append(dict(index=ridx & 0xffff, name=name, start=start, offset=off, length=length, wav=fidx))
                        ridx += 1
        names = {}
        for b in self.blocks:
            if b.ctype == 0x1015:
                for c in b.child:
                    if c.ctype == 0x1014:
                        j = c.offset + 2
                        name, ln = self.string(j)
                        j += ln + 5
                        nch = self.u4(j); j += 4
                        for _ in range(min(nch, 8)):
                            ch = self.u2(j); j += 2
                            names.setdefault(ch, name)
        self.track_names = names
        reg = {r['index']: r for r in self.regions}
        for b in self.blocks:
            if b.ctype == 0x1012:
                count = 0
                for c in b.child:
                    if c.ctype != 0x1011:
                        continue
                    for d in c.child:
                        if d.ctype != 0x100f:
                            continue
                        for e in d.child:
                            if e.ctype == 0x100e:
                                raw = self.u4(e.offset + 4) & 0xffff
                                if count in names and raw in reg:
                                    r = reg[raw]
                                    self.tracks.append((count, names[count], dict(r)))
                    count += 1
            elif b.ctype == 0x1054:
                count = 0
                for c in b.child:
                    if c.ctype != 0x1052:
                        continue
                    for d in c.child:
                        if d.ctype != 0x1050:
                            continue
                        if self.d[d.offset + 46] == 0x01:          # fade-régió: kihagyjuk
                            continue
                        for e in d.child:
                            if e.ctype == 0x104f:
                                j = e.offset + 4
                                raw = self.u4(j) & 0xffff
                                j += 5
                                start = self.u5(j)
                                if start >= ZERO_TICKS:
                                    start -= ZERO_TICKS
                                if count in names and raw in reg:
                                    r = dict(reg[raw]); r['start'] = start
                                    self.tracks.append((count, names[count], r))
                    count += 1


def load_ptx(path, log=None):
    """Pro Tools session → a Project.from_arr formátumú modell (mint az aafimport.load_aaf)."""
    p = PTF(path)
    base = os.path.dirname(os.path.abspath(path))
    dirs = [os.path.join(base, 'Audio Files'), base]
    missing, cache = [], {}

    def find(name):
        if name in cache:
            return cache[name]
        res = None
        for d in dirs:
            c = os.path.join(d, name)
            if os.path.isfile(c):
                res = c; break
        if res is None:
            low = name.lower()
            for r, _, fs in os.walk(base):
                for f in fs:
                    if f.lower() == low:
                        res = os.path.join(r, f); break
                if res:
                    break
        if res is None:
            missing.append(name)
            res = os.path.join(dirs[0], name)
        cache[name] = res
        return res
    wavs = {w['index']: w for w in p.wavs}
    order, by = [], {}
    for idx, name, r in sorted(p.tracks, key=lambda t: (t[0], t[2]['start'])):
        if idx not in by:
            by[idx] = []; order.append(idx)
        by[idx].append(r)
    tracks = []
    for k, idx in enumerate(order):
        clips = []
        for r in by[idx]:
            w = wavs.get(r['wav'])
            if w is None or r['length'] <= 0:
                continue
            clips.append(dict(name=(r['name'] or w['name'])[:23], path=find(w['name']), position=int(r['start']),
                              source_start=int(r['offset']), length=int(r['length']), gain_start=1.0, gain_end=1.0))
        tracks.append(dict(track=k + 1, name=p.track_names.get(idx, ''), clips=clips))
    return dict(version='PTX', name=os.path.splitext(os.path.basename(path))[0], sample_rate=p.rate,
                tracks=tracks, missing=sorted(set(missing)), ptversion=p.version,
                files=sorted({c['path'] for t in tracks for c in t['clips']}))
