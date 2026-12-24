# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – projekt, sávok, szegmensek és a szerkesztő műveletek."""
import copy, json, os, itertools
from i18n import T

_ids = itertools.count(1)


def _ins_json(ins):
    return [s.to_json() if s is not None else None for s in (ins or [])]


def _ins_load(lst):
    out = [None] * 4
    if lst:
        import fx
        for k, d in enumerate(lst[:4]):
            if d:
                try:
                    out[k] = fx.Slot.from_json(d)
                except Exception as e:
                    print(T('Plugin nem tölthető be:'), d.get('name'), e)
    return out


def _out_json(o):
    return o if o == 'M' else list(o)


def _out_load(o):
    return 'M' if o in (None, 'M') else tuple(int(x) for x in o)


class Part:
    __slots__ = ('id', 'name', 'path', 'pos', 'src', 'length', 'g0', 'g1', 'muted', 'flags', 'lane', 'off')

    def __init__(self, name, path, pos, src, length, g0=1.0, g1=1.0, muted=False, flags=64, lane=0, off=False):
        self.id = next(_ids)
        self.lane = int(lane)          # felvételi alsáv (0 = alap); minden új felvétel új alsávra kerül
        self.off = bool(off)           # nem aktív felvétel (alsávon megmarad, de nem szól)
        self.flags = int(flags)        # a Soundscape-rekord 0x44-es mezője (változatlanul visszaírjuk)
        self.name, self.path = name, path
        self.pos, self.src, self.length = int(pos), int(src), int(length)
        self.g0, self.g1, self.muted = float(g0), float(g1), bool(muted)

    @property
    def end(self):
        return self.pos + self.length

    def gain_at(self, t):
        """Hangerő az idővonal t pontján (lineáris rámpa a szegmens elejétől a végéig)."""
        if self.length <= 0:
            return self.g0
        return self.g0 + (self.g1 - self.g0) * (t - self.pos) / self.length

    def clone(self):
        p = Part(self.name, self.path, self.pos, self.src, self.length, self.g0, self.g1, self.muted, self.flags,
                 self.lane, self.off)
        return p

    @property
    def silent(self):
        return self.muted or self.off

    def to_json(self):
        d = dict(name=self.name, path=self.path, pos=self.pos, src=self.src, length=self.length,
                 g0=self.g0, g1=self.g1, muted=self.muted, flags=self.flags)
        if self.lane or self.off:
            d.update(lane=self.lane, off=self.off)
        return d


class Track:
    def __init__(self, name, parts=None):
        self.name = name
        self.parts = parts or []
        self.mute = False
        self.solo = False
        self.pan = 0.0       # -1 = bal, 0 = közép, +1 = jobb
        self.gain = 1.0      # fader (lineáris)
        self.out = 'M'       # 'M' = Master busz, (k,) = egy kimenet, (k, k+1) = kimenetpár (0-tól)
        self.h = None        # egyedi sávmagasság pixelben (None = alapméret)
        self.inserts = [None] * 4   # plugin-insertek (fx.Slot)
        self.armed = False   # felvételre élesítve
        self.rec_in = None   # fizikai bemenet (0-tól), amiről felvesz
        self.lanes_open = False   # a felvételi alsávok látszanak-e
        self.inactive = False     # kikapcsolt sáv (bounce után az eredeti): nem szól, a pluginjei sem futnak
        self.group = None         # az eredeti és a belőle bounce-olt sávok közös azonosítója
        self.bounced = False      # bounce-szal készült sáv
        self.pan_mono = False     # sztereó fájl, de a panoráma úgy hat, mint a mono sávoknál (közép = -3 dB)
        self.stereo = False       # sztereó sáv: két bemenetről (rec_in és a következő) vesz fel egy sztereó fájlba

    def rec_ins(self):
        """A felvételi bemenetek: mono sávnál [rec_in], sztereónál [rec_in, rec_in + 1]."""
        if self.rec_in is None:
            return []
        return [self.rec_in, self.rec_in + 1] if self.stereo else [self.rec_in]

    def _bounce_json(self):
        return dict(inactive=self.inactive, group=self.group, bounced=self.bounced, pan_mono=self.pan_mono, stereo=self.stereo)

    def _bounce_load(self, d):
        self.inactive, self.group = bool(d.get('inactive', False)), d.get('group')
        self.bounced, self.pan_mono = bool(d.get('bounced', False)), bool(d.get('pan_mono', False))
        self.stereo = bool(d.get('stereo', False))

    def lanes(self):
        """A sáv felvételi alsávjai (sorszámok), ha egynél több van."""
        ls = sorted({p.lane for p in self.parts})
        return ls if len(ls) > 1 else []

    def guess_pan(self):
        names = [p.name.strip() for p in self.parts]
        if names and all(n.endswith(' L') or n.endswith('L') and n[-2:-1] in ' _-' for n in names):
            self.pan = -1.0
        elif names and all(n.endswith(' R') or n.endswith('R') and n[-2:-1] in ' _-' for n in names):
            self.pan = 1.0

    def sort(self):
        self.parts.sort(key=lambda p: p.pos)


class Project:
    def __init__(self, rate=48000):
        self.rate = rate
        self.tracks = []            # üres projekt: sáv nélkül indul (jobb klikk → Sáv hozzáadása)
        self.source = None          # az eredeti ARR
        self.path = None            # a SoundPicture-projekt (.hkp)
        self.markers = {}           # szám -> pozíció
        self.marker_names = {}      # szám -> név (fejezetcím az exporthoz)
        self.marker_anchor = {}     # szám -> hely a szövegben ({'doc', 'pos'} vagy {'doc', 'page'})
        self.notes = []             # javítandó-jelölők: dict(pos, text, done, anchor, kind)
        self.room_tone = None       # szobahang: dict(path, src, length)
        self.text_map = []          # beszédfelismerésből: [[idővonal-pozíció, karakterhely a szövegben], ...]
        self.text_map_doc = None
        self.tts_jobs = []          # gépi felolvasás beállításai
        self.match_ref = None       # hangszín-referencia (sávok dB-ben, beszéd-RMS)
        self.tts_meta = {}          # 'fájl|forráskezdet' -> dict(text, seed, job): a felolvasott mondatok
        self.loc_l = 0
        self.loc_r = 0
        self.video = None           # {'path', 'offset' (minta)} – a videósáv
        self.text_doc = None        # a szövegablakban olvasott dokumentum
        self.rec_fmt = None         # felvételi bitmélység: '16', '24', '32f' (None = a program alapértéke)
        self.tempo = 120.0          # BPM (ütem alapú vonalzóhoz és rácshoz)
        self.meter = (4, 4)         # ütemmutató
        self.bar0 = 0               # az 1. ütem kezdete (minta)
        self.master_inserts = [None] * 4
        self.master = 0.5           # fő hangerő (a keverő beállításai nem jönnek át az ARR-ből)
        self.version = 0            # minden módosításkor nő (a lejátszó ebből tudja, hogy újra kell építenie)
        self.dirty = False
        self._undo, self._redo = [], []

    # ---------- betöltés / mentés
    @classmethod
    def from_arr(cls, m, source):
        pr = cls(m['sample_rate'] or 48000)
        pr.source = source
        n = max([t['track'] for t in m['tracks']] + [0])
        pr.tracks = [Track('%d' % (i + 1)) for i in range(n)]
        for t in m['tracks']:
            tr = pr.tracks[t['track'] - 1]
            for c in t['clips']:
                tr.parts.append(Part(c['name'], c.get('path'), c['position'], c['source_start'], c['length'],
                                     c['gain_start'], c['gain_end'], muted=bool(c.get('muted')), flags=c.get('flags', 64)))
            tr.sort()
            tr.guess_pan()
        return pr

    def save(self, path):
        d = dict(app='Hangkep', version=1, video=self.video, text_doc=self.text_doc, master_inserts=_ins_json(self.master_inserts), rate=self.rate, rec_fmt=self.rec_fmt, master=self.master, tempo=self.tempo, meter=list(self.meter), bar0=self.bar0, source=self.source, loc_l=self.loc_l, loc_r=self.loc_r,
                 markers={str(k): v for k, v in self.markers.items()},
                 marker_names={str(k): v for k, v in self.marker_names.items()},
                 marker_anchor={str(k): v for k, v in self.marker_anchor.items()},
                 notes=self.notes, room_tone=self.room_tone, text_map=self.text_map, text_map_doc=self.text_map_doc,
                 tts_jobs=self.tts_jobs, tts_meta=self.tts_meta, match_ref=self.match_ref,
                 tracks=[dict(name=t.name, mute=t.mute, solo=t.solo, pan=t.pan, gain=t.gain, out=_out_json(t.out), rec_in=t.rec_in, h=t.h, lanes_open=t.lanes_open, inserts=_ins_json(t.inserts), parts=[p.to_json() for p in t.parts], **t._bounce_json())
                         for t in self.tracks])
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        self.path = path
        self.dirty = False

    # ---------- ütem / ütésszám
    PPQ = 960

    def spb(self):
        """Egy ütés hossza mintában (a nevező szerinti hangjegyérték)."""
        return self.rate * 60.0 / self.tempo * 4.0 / self.meter[1]

    def bar_len(self):
        return self.spb() * self.meter[0]

    def to_bbt(self, s):
        import math
        b = (s - self.bar0) / self.spb()
        n = self.meter[0]
        fb = math.floor(b)
        bar = math.floor(fb / n)
        beat = fb - bar * n
        tick = int((b - fb) * self.PPQ)
        return bar + 1, beat + 1, min(tick, self.PPQ - 1)

    def from_bbt(self, bar, beat=1, tick=0):
        return int(round(self.bar0 + ((bar - 1) * self.meter[0] + (beat - 1) + tick / self.PPQ) * self.spb()))

    def bbt_text(self, s):
        bar, beat, tick = self.to_bbt(s)
        return '%d|%d|%03d' % (bar, beat, tick)

    def grid_step(self, grid):
        """A rács lépésköze mintában: 'bar', '1/2', '1/4', '1/8', '1/16', '1/32' (egész hanghoz viszonyítva)."""
        if grid == 'bar':
            return self.bar_len()
        num, den = grid.split('/')
        return self.rate * 60.0 / self.tempo * 4.0 * int(num) / int(den)

    def mix_settings(self):
        return dict(master=self.master, tempo=self.tempo, meter=list(self.meter), bar0=self.bar0, loc_l=self.loc_l, loc_r=self.loc_r,
                    markers={str(k): v for k, v in self.markers.items()},
                    tracks=[dict(name=t.name, mute=t.mute, solo=t.solo, pan=t.pan, gain=t.gain, out=_out_json(t.out), rec_in=t.rec_in, h=t.h, inserts=_ins_json(t.inserts), **t._bounce_json()) for t in self.tracks],
                    master_inserts=_ins_json(self.master_inserts))

    def apply_mix(self, d):
        self.master = d.get('master', self.master)
        if 'master_inserts' in d:
            self.master_inserts = _ins_load(d.get('master_inserts'))
        self.tempo = float(d.get('tempo', self.tempo)); self.meter = tuple(d.get('meter', self.meter)); self.bar0 = int(d.get('bar0', self.bar0))
        self.loc_l, self.loc_r = d.get('loc_l', self.loc_l), d.get('loc_r', self.loc_r)
        self.markers = {int(k): v for k, v in d.get('markers', {}).items()}
        for t, m in zip(self.tracks, d.get('tracks', [])):
            pan = m.get('pan', 0.0)
            t.pan = {'L': -1.0, 'C': 0.0, 'R': 1.0}.get(pan, pan) if isinstance(pan, str) else float(pan)
            t.gain, t.mute, t.solo = m.get('gain', 1.0), m.get('mute', False), m.get('solo', False)
            t.out = _out_load(m.get('out', 'M'))
            t.rec_in = m.get('rec_in')
            t.h = m.get('h')
            t.inserts = _ins_load(m.get('inserts'))
            t._bounce_load(m)
            t.name = m.get('name', t.name)
        self.changed()

    @classmethod
    def load(cls, path):
        d = json.load(open(path, encoding='utf-8'))
        pr = cls(d['rate'])
        pr.master = d.get('master', 0.5)
        pr.video = d.get('video')
        pr.text_doc = d.get('text_doc')
        pr.master_inserts = _ins_load(d.get('master_inserts'))
        pr.rec_fmt = d.get('rec_fmt')
        pr.tempo = float(d.get('tempo', 120.0)); pr.meter = tuple(d.get('meter', (4, 4))); pr.bar0 = int(d.get('bar0', 0))
        pr.source, pr.loc_l, pr.loc_r = d.get('source'), d.get('loc_l', 0), d.get('loc_r', 0)
        pr.markers = {int(k): v for k, v in d.get('markers', {}).items()}
        pr.marker_names = {int(k): v for k, v in (d.get('marker_names') or {}).items()}
        pr.marker_anchor = {int(k): v for k, v in (d.get('marker_anchor') or {}).items()}
        pr.notes = list(d.get('notes') or [])
        pr.room_tone = d.get('room_tone')
        pr.text_map = d.get('text_map') or []
        pr.text_map_doc = d.get('text_map_doc')
        pr.tts_jobs = d.get('tts_jobs') or []
        pr.tts_meta = d.get('tts_meta') or {}
        pr.match_ref = d.get('match_ref')
        pr.tracks = []
        for t in d['tracks']:
            tr = Track(t['name'], [Part(**p) for p in t['parts']])
            tr.mute, tr.solo = t.get('mute', False), t.get('solo', False)
            pan = t.get('pan', 0.0)
            tr.pan = {'L': -1.0, 'C': 0.0, 'R': 1.0}.get(pan, pan) if isinstance(pan, str) else float(pan)
            tr.gain = t.get('gain', 1.0)
            tr.out = _out_load(t.get('out', 'M'))
            tr.rec_in = t.get('rec_in')
            tr.h = t.get('h')
            tr.lanes_open = bool(t.get('lanes_open', False))
            tr.inserts = _ins_load(t.get('inserts'))
            tr._bounce_load(t)
            pr.tracks.append(tr)
        pr.path = path
        return pr

    # ---------- visszavonás
    _EXTRA = ('markers', 'marker_names', 'marker_anchor', 'notes', 'text_map')

    def _state(self):
        return (self.tracks, {k: copy.deepcopy(getattr(self, k)) for k in self._EXTRA})

    def _restore(self, st):
        if isinstance(st, tuple):
            self.tracks, extra = st
            for k, v in extra.items():
                setattr(self, k, v)
        else:
            self.tracks = st

    def checkpoint(self):
        """Minden módosítás ELŐTT hívandó."""
        self._undo.append((copy.deepcopy(self.tracks), {k: copy.deepcopy(getattr(self, k)) for k in self._EXTRA}))
        if len(self._undo) > 200:
            self._undo.pop(0)
        self._redo.clear()
        self.changed()

    def changed(self):
        self.version += 1
        self.dirty = True

    def undo(self):
        if not self._undo:
            return False
        self._redo.append(self._state())
        self._restore(self._undo.pop())
        self.changed()
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append(self._state())
        self._restore(self._redo.pop())
        self.changed()
        return True

    def shift_time(self, at, delta):
        """Hullámzó szerkesztés (ripple) után a markerek, jelölők és a szöveg-időtérkép eltolása."""
        if delta < 0:
            a, b = at + delta, at                    # a törölt [a, b) tartomány
            mv = lambda s: s if s < a else (a if s < b else s + delta)
        else:
            mv = lambda s: s if s < at else s + delta
        self.markers = {k: mv(v) for k, v in self.markers.items()}
        for n in self.notes:
            n['pos'] = mv(n['pos'])
        self.text_map = [[mv(t), c] for t, c in self.text_map]

    # ---------- lekérdezések
    def all_parts(self):
        for ti, t in enumerate(self.tracks):
            for p in t.parts:
                yield ti, p

    def find(self, pid):
        for ti, t in enumerate(self.tracks):
            for p in t.parts:
                if p.id == pid:
                    return ti, p
        return None, None

    def length(self):
        return max([p.end for _, p in self.all_parts()] + [0])

    def borders(self):
        s = set()
        for _, p in self.all_parts():
            s.add(p.pos); s.add(p.end)
        return sorted(s)

    # ---------- műveletek (a hívó előtte checkpoint()-ot hív)
    def split(self, ti, p, at):
        """A szegmens kettévágása az idővonal 'at' pontján. Visszaadja a jobb oldali részt."""
        if not (p.pos < at < p.end):
            return None
        g = p.gain_at(at)
        right = p.clone()
        right.pos, right.src, right.length = at, p.src + (at - p.pos), p.end - at
        right.g0 = g
        p.length = at - p.pos
        p.g1 = g
        self.tracks[ti].parts.append(right)
        self.tracks[ti].sort()
        return right

    # ---------- bounce (a sáv pluginekkel együtt fájlba számolva, az eredeti kikapcsolva)
    def add_bounced(self, ti, part, pan_mono=False):
        """A kész bounce új sávként az eredeti alá; az eredeti inaktív lesz. Visszaadja az új sáv sorszámát."""
        import uuid
        t = self.tracks[ti]
        if not t.group:
            t.group = uuid.uuid4().hex
        n = Track(t.name if t.bounced else t.name + ' (bounce)', [part])
        n.gain, n.pan, n.out, n.h, n.mute, n.solo = t.gain, t.pan, t.out, t.h, t.mute, t.solo
        n.group, n.bounced, n.pan_mono = t.group, True, bool(pan_mono)
        self.tracks.insert(ti + 1, n)
        self.set_active(ti + 1)
        return ti + 1

    def set_active(self, ti):
        """A sáv aktív lesz; az ugyanabból az eredetiből származó többi sáv inaktív (egyszerre csak egy szól)."""
        t = self.tracks[ti]
        for o in self.tracks:
            if o is not t and t.group and o.group == t.group:
                o.inactive, o.armed = True, False
        t.inactive = False

    # ---------- felvételi alsávok (take-ek, mint a Cubase-ben)
    def add_take(self, ti, part):
        """Új felvétel a sáv egy új alsávjára; ez lesz az aktív, alatta a régi felvételek elnémulnak."""
        t = self.tracks[ti]
        part.lane = max((p.lane for p in t.parts), default=-1) + 1
        t.parts.append(part)
        t.sort()
        self.activate(ti, part)
        if t.lanes():
            t.lanes_open = True
        return part

    def activate(self, ti, part):
        """A felvétel (vagy darabja) legyen aktív: a többi alsáv ugyanebben az időszakban elnémul."""
        t = self.tracks[ti]
        a, b = part.pos, part.end
        for q in list(t.parts):
            if q is part or q.lane == part.lane or q.off or q.end <= a or q.pos >= b:
                continue
            r = self.split(ti, q, a)
            mid = r if r is not None else q
            self.split(ti, mid, b)
            mid.off = True
        part.off = False
        self._merge_lane_pieces(t)
        t.sort()

    def activate_lane(self, ti, lane):
        for p in sorted([p for p in self.tracks[ti].parts if p.lane == lane], key=lambda p: p.pos):
            self.activate(ti, p)

    def _merge_lane_pieces(self, t):
        """Egy alsávon az egymáshoz illeszkedő, azonos állapotú darabok újra egyesülnek."""
        parts = sorted(t.parts, key=lambda p: (p.lane, p.pos))
        keep = []
        for p in parts:
            q = keep[-1] if keep else None
            if (q is not None and q.lane == p.lane and q.off == p.off and q.muted == p.muted and q.path == p.path
                    and q.end == p.pos and q.src + q.length == p.src and abs(q.g1 - p.g0) < 1e-6):
                q.length += p.length; q.g1 = p.g1
                continue
            keep.append(p)
        t.parts[:] = keep

    def trim_take(self, ti, part, edge, at, src_len=None):
        """Szegmens elejének / végének húzása felvételi alsávos sávon.
        Ugyanazon felvétel szomszédos darabjával a határ együtt mozog (a felvétel folytonos marad);
        aktív darab kiterjesztésekor alatta a többi elhallgat, rövidítéskor az alatta lévő
        (legutóbbi) felvétel szólal meg – mint a Cubase-ben."""
        t = self.tracks[ti]
        if not t.lanes():
            self.trim(part, edge, at, src_len)
            return
        a0, b0 = part.pos, part.end
        sib = None
        for q in t.parts:
            if q is part or q.lane != part.lane or q.path != part.path:
                continue
            if edge == 'end' and q.pos == b0 and q.src == part.src + part.length:
                sib = q
            if edge == 'start' and q.end == a0 and q.src + q.length == part.src:
                sib = q
        if sib is not None:                                   # a határ nem mehet túl a szomszéd darabon
            at = min(at, sib.end - 1) if edge == 'end' else max(at, sib.pos + 1)
        self.trim(part, edge, at, src_len)
        if sib is not None:
            if edge == 'end':
                d = part.end - sib.pos
                sib.pos += d; sib.src += d; sib.length -= d
            else:
                sib.length = part.pos - sib.pos
            if sib.length <= 0:
                t.parts.remove(sib); sib = None
        if not part.off:
            self.activate(ti, part)
        if sib is not None and not sib.off:
            self.activate(ti, sib)
        # ahol már semmi sem szól, ott az alatta lévő legutóbbi felvétel szólaljon meg
        gaps = [(a0, min(b0, part.pos)), (max(a0, part.end), b0)]
        if not part.off:
            for a, b in gaps:
                if b > a:
                    self._fill_gap(ti, a, b, skip_lane=part.lane)
        self._merge_lane_pieces(t)
        t.sort()

    def move_take(self, ti, ids, delta):
        """Felvétel (alsáv) vízszintes mozgatása: a mozgatott darabok aktív részei alatt a többi elhallgat,
        a régi helyükön az alatta lévő (legutóbbi) felvétel szólal meg."""
        t = self.tracks[ti]
        mv = [p for p in t.parts if p.id in ids]
        if not mv or not delta:
            return
        lane = mv[0].lane
        old = [(p.pos, p.end) for p in mv if not p.off]
        for p in mv:
            p.pos = max(0, p.pos + delta)
        for p in mv:
            if not p.off and p in t.parts:
                self.activate(ti, p)
        for a, b in old:
            self._fill_gap(ti, a, b, skip_lane=lane)
        self._merge_lane_pieces(t)
        t.sort()

    def _fill_gap(self, ti, a, b, skip_lane=None):
        t = self.tracks[ti]
        def uncovered(a, b):
            iv = sorted((max(p.pos, a), min(p.end, b)) for p in t.parts if not p.off and p.end > a and p.pos < b)
            out, cur = [], a
            for x, y in iv:
                if x > cur:
                    out.append((cur, x))
                cur = max(cur, y)
            if cur < b:
                out.append((cur, b))
            return out
        for lane in sorted({p.lane for p in t.parts if p.lane != skip_lane}, reverse=True):
            for ua, ub in uncovered(a, b):
                for q in sorted([q for q in t.parts if q.lane == lane and q.off and q.end > ua and q.pos < ub], key=lambda q: q.pos):
                    r = self.split(ti, q, ua)
                    mid = r if r is not None else q
                    self.split(ti, mid, ub)
                    mid.off = False

    def delete_inactive(self, ti):
        """A nem aktív felvételek törlése a sávról; a megmaradók az alap alsávra kerülnek."""
        t = self.tracks[ti]
        n = sum(1 for p in t.parts if p.off)
        t.parts[:] = [p for p in t.parts if not p.off]
        for p in t.parts:
            p.lane = 0
        self._merge_lane_pieces(t)
        t.sort()
        return n

    def split_all_at(self, at, track_ids=None):
        out = []
        for ti, t in enumerate(self.tracks):
            if track_ids is not None and ti not in track_ids:
                continue
            for p in list(t.parts):
                r = self.split(ti, p, at)
                if r:
                    out.append(r)
        return out

    def delete(self, pids):
        for t in self.tracks:
            t.parts = [p for p in t.parts if p.id not in pids]

    def delete_range(self, a, b, track_ids=None, close_gap=True):
        """L–R tartomány törlése; close_gap esetén az utána levő anyag balra csúszik (Cut/Del L<->R)."""
        if b <= a:
            return
        self.split_all_at(a, track_ids); self.split_all_at(b, track_ids)
        for ti, t in enumerate(self.tracks):
            if track_ids is not None and ti not in track_ids:
                continue
            t.parts = [p for p in t.parts if not (p.pos >= a and p.end <= b)]
            if close_gap:
                for p in t.parts:
                    if p.pos >= b:
                        p.pos -= (b - a)
        if close_gap and track_ids is None:
            self.shift_time(b, -(b - a))

    def insert_space(self, a, b, track_ids=None):
        """L–R hosszúságú szünet beszúrása az L pontnál (Cut/Ins L<->R)."""
        if b <= a:
            return
        self.split_all_at(a, track_ids)
        for ti, t in enumerate(self.tracks):
            if track_ids is not None and ti not in track_ids:
                continue
            for p in t.parts:
                if p.pos >= a:
                    p.pos += (b - a)
        if track_ids is None:
            self.shift_time(a, b - a)

    # ---------- fade-ek
    # A fade (mint a Soundscape-ben) külön szegmens: 0-ról / 0-ra menő hangerő-rámpa. Új fade a régit lecseréli,
    # és a „fade-egység” (a szegmens + a hozzá tapadó régi fade-szegmens) egészére vonatkozik – így nincs
    # hangerőugrás, ha a fade-et meghosszabbítod vagy megrövidíted.
    @staticmethod
    def contiguous(a, b):
        """b közvetlenül a után jön, ugyanabból a fájlból, folytatólagosan (egy vágás két oldala)."""
        return (a is not None and b is not None and a.end == b.pos and a.path == b.path
                and a.src + a.length == b.src and a.lane == b.lane and not a.off and not b.off)

    def neighbour(self, ti, p, d):
        """A folytatólagos előző (d = -1) vagy következő (d = +1) szegmens, vagy None."""
        for q in self.tracks[ti].parts:
            if q is p:
                continue
            if (d > 0 and self.contiguous(p, q)) or (d < 0 and self.contiguous(q, p)):
                return q
        return None

    @staticmethod
    def is_fade_in(p):
        return p.g0 < 1e-6 and p.g1 > 1e-6

    @staticmethod
    def is_fade_out(p):
        return p.g1 < 1e-6 and p.g0 > 1e-6

    def fade_in_unit(self, ti, p):
        """(kezdet, régi fade-in szegmens vagy None) a p-t tartalmazó fade-egységre."""
        if self.is_fade_in(p):
            return p.pos, p
        q = self.neighbour(ti, p, -1)
        if q is not None and self.is_fade_in(q):
            return q.pos, q
        return p.pos, None

    def fade_out_unit(self, ti, p):
        if self.is_fade_out(p):
            return p.end, p
        q = self.neighbour(ti, p, 1)
        if q is not None and self.is_fade_out(q):
            return q.end, q
        return p.end, None

    def chain_limit(self, ti, p, d):
        """A folytatólagos lánc vége (d = +1) vagy eleje (d = -1)."""
        q, seen = p, set()
        while True:
            n = self.neighbour(ti, q, d)
            if n is None or id(n) in seen:
                return q.end if d > 0 else q.pos
            seen.add(id(n)); q = n

    def _chain_pieces(self, ti, p, a, b):
        """A p-t tartalmazó folytatólagos lánc darabjai az [a, b) tartományban, a határokon elvágva."""
        q = p
        while q.pos > a:                                 # vissza a tartomány elejéig
            n = self.neighbour(ti, q, -1)
            if n is None:
                break
            q = n
        out = []
        while q is not None and q.pos < b:
            if q.pos < a < q.end:
                q = self.split(ti, q, a)
                continue
            if q.pos < b < q.end:
                self.split(ti, q, b)
            if q.end > a:
                out.append(q)
            q = self.neighbour(ti, q, 1)
        return out

    def merge_linear(self, ti, pieces):
        """Folytatólagos darabok összevonása, ha együtt is egyetlen egyenes rámpát adnak (vagy egyforma hangerejűek)."""
        pieces = sorted(pieces, key=lambda q: q.pos)
        t = self.tracks[ti]
        keep = pieces[0] if pieces else None
        for q in pieces[1:]:
            if q not in t.parts:
                continue
            if keep in t.parts and self.contiguous(keep, q) and keep.muted == q.muted and abs(keep.g1 - q.g0) < 1e-6:
                sa = (keep.g1 - keep.g0) / max(1, keep.length)
                sb = (q.g1 - q.g0) / max(1, q.length)
                if abs(sa - sb) * (keep.length + q.length) < 1e-4:
                    keep.length += q.length; keep.g1 = q.g1
                    t.parts.remove(q)
                    continue
            keep = q

    def set_fade_in(self, ti, p, at):
        """Fade in a p fade-egységének elejétől 'at'-ig (at ≤ kezdet: a fade megszűnik). Visszaad: a fade hossza."""
        S, f = self.fade_in_unit(ti, p)
        if f is not None:
            f.g0 = f.g1                                   # a régi fade kivétele: a szegmens a törzs hangerején szól
        end = self.chain_limit(ti, f or p, 1)
        at = int(min(max(at, S), end - 1))
        first = f or p
        region = []
        if at > S:
            L = float(at - S)
            region = self._chain_pieces(ti, first, S, at)
            for q in region:
                q.g0 *= (q.pos - S) / L
                q.g1 *= (q.end - S) / L
        # a fade és a mögötte levő törzs összevonása, ahol lehet
        q = (region[-1] if region else first)
        nb = [x for x in (self.neighbour(ti, q, -1), q, self.neighbour(ti, q, 1)) if x is not None]
        n2 = self.neighbour(ti, nb[-1], 1)
        self.merge_linear(ti, region + nb + ([n2] if n2 is not None else []))
        self.tracks[ti].sort()
        return max(0, at - S)

    def set_fade_out(self, ti, p, at):
        """Fade out 'at'-tól a p fade-egységének végéig (at ≥ vég: a fade megszűnik). Visszaad: a fade hossza."""
        E, f = self.fade_out_unit(ti, p)
        if f is not None:
            f.g1 = f.g0
        start = self.chain_limit(ti, f or p, -1)
        at = int(max(min(at, E), start + 1))
        last = f or p
        region = []
        if at < E:
            L = float(E - at)
            region = self._chain_pieces(ti, last, at, E)
            for q in region:
                q.g0 *= (E - q.pos) / L
                q.g1 *= (E - q.end) / L
        q = (region[0] if region else last)
        nb = [x for x in (self.neighbour(ti, q, -1), q, self.neighbour(ti, q, 1)) if x is not None]
        n0 = self.neighbour(ti, nb[0], -1)
        self.merge_linear(ti, ([n0] if n0 is not None else []) + nb + region)
        self.tracks[ti].sort()
        return max(0, E - at)

    def fade(self, ti, p, at, kind):
        """Fade In: a szegmens (fade-egység) elejétől az 'at' pontig 0-ról felúszik. Fade Out: 'at'-tól a végéig leúszik.
        A Soundscape-hez hasonlóan a fade külön szegmens lesz; a régi fade-et lecseréli."""
        if kind == 'in':
            self.set_fade_in(ti, p, at)
        else:
            self.set_fade_out(ti, p, at)

    def trim(self, p, edge, at, src_len=None):
        """Szegmens elejének/végének húzása (a forrásfájl határain belül)."""
        if edge == 'start':
            at = min(at, p.end - 1)
            d = at - p.pos
            if p.src + d < 0:
                d = -p.src
            g1 = p.g1
            p.pos += d; p.src += d; p.length -= d
            p.g1 = g1
        else:
            new_len = max(1, at - p.pos)
            if src_len is not None:
                new_len = min(new_len, src_len - p.src)
            p.length = new_len

    def glue(self, ti, parts):
        """Szomszédos, ugyanabból a fájlból folytatólagosan jövő szegmensek összeragasztása."""
        parts = sorted(parts, key=lambda p: p.pos)
        keep = parts[0]
        for q in parts[1:]:
            if q.path == keep.path and q.pos == keep.end and q.src == keep.src + keep.length \
                    and abs(q.g0 - keep.g1) < 1e-4 and abs(keep.g0 - keep.g1) < 1e-4 and abs(q.g0 - q.g1) < 1e-4:
                keep.length += q.length
                self.tracks[ti].parts.remove(q)
            else:
                keep = q
