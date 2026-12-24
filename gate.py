# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""Szerkeszthető zajkapu (noise gate) a Soundscape NoiseGate funkciója mintájára.

Nem számol új hangfájlt: a szegmenseket a kapu nyitásainál és zárásainál elvágja, a zárt
részeket eltávolítja / elnémítja / lehalkítja (Floor), a nyitott részek elejére és végére
rövid hangerő-rámpát (fade in / fade out) tesz. Az eredmény közönséges szegmensekből áll,
amelyek utólag egyenként szerkeszthetők, és Ctrl+Z visszaállítja az egészet.

Paraméterek (mint a Soundscape ablakában):
  on_db    On Lvl   – e szint fölött nyit a kapu (dBFS, csúcsérték)
  off_db   Off Lvl  – e szint alatt zár (hiszterézis: ≤ On Lvl)
  floor_db Flr Lvl  – a zárt részek hangereje 'floor' módban (dB)
  min_det  Min Det  – ennyi ideig kell az On szint fölött maradnia a nyitáshoz (s)
  pre_trig Pre Trig – ennyivel a nyitás előtt kezdődik a nyitott rész (s)
  hold     Hold     – ennyivel a szint leesése után zár (s)
  min_on   Min On   – ennél rövidebb nyitott rész nem marad meg (s)
  min_off  Min Off  – ennél rövidebb zárt rész nem keletkezik, a kapu nyitva marad (s)
  fade_in  Fd In    – rámpa a nyitott részek elején (s)
  fade_out Fd Out   – rámpa a nyitott részek végén (s)
  mode     'remove' | 'mute' | 'floor'
"""
import json
import os

import numpy as np

import audio
from i18n import T

DEFAULTS = dict(on_db=-18.0, off_db=-30.1, floor_db=-6.0, min_det=0.0, pre_trig=0.020, hold=0.020,
                min_on=0.0, min_off=0.0, fade_in=0.010, fade_out=0.010, mode='floor')
DET_MS = 1.0                    # a szintérzékelés felbontása (1 ms-os csúcsérték)


def envelope_db(x, rate):
    """1 ms-os blokkonkénti csúcsszint dBFS-ben (a csatornák maximuma)."""
    m = np.abs(x).max(axis=1) if x.ndim > 1 else np.abs(x)
    hop = max(1, int(rate * DET_MS / 1000))
    n = (len(m) + hop - 1) // hop
    pad = np.zeros(n * hop, np.float32)
    pad[:len(m)] = m
    pk = pad.reshape(n, hop).max(1)
    return 20 * np.log10(np.maximum(pk, 1e-9)), hop


def gate_intervals(x, rate, prm):
    """A nyitott szakaszok [(kezdet, vég)] mintában, a jel elejétől számolva."""
    n = len(x)
    if n == 0:
        return []
    env, hop = envelope_db(x, rate)
    nb = len(env)
    on_db = float(prm['on_db'])
    off_db = min(float(prm['off_db']), on_db)
    det = max(1, int(round(float(prm['min_det']) * 1000 / DET_MS)))
    hold = int(round(float(prm['hold']) * rate))
    pre = int(round(float(prm['pre_trig']) * rate))
    above_on = env >= on_db
    above_off = env >= off_db
    # nyitási pontok: legalább 'det' blokkig az On szint fölött (futó összeg)
    cs = np.concatenate([[0], np.cumsum(above_on.astype(np.int32))])
    out = []
    i = 0
    while i < nb:
        if not above_on[i]:
            i += 1
            continue
        if i + det > nb or cs[i + det] - cs[i] < det:
            i += 1
            continue
        start = i
        j = i
        while j < nb and above_off[j]:      # nyitva, amíg az Off szint fölött van
            j += 1
        a = start * hop - pre
        b = min(n, j * hop + hold)
        out.append([max(0, a), b])
        i = j
    # összevonás (átfedés, vagy Min Off-nál rövidebb zárt rész)
    min_off = int(round(float(prm['min_off']) * rate))
    merged = []
    for a, b in out:
        if merged and a - merged[-1][1] <= min_off:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    min_on = int(round(float(prm['min_on']) * rate))
    return [(a, b) for a, b in merged if b - a >= max(1, min_on)]


def analyze(path, src, length, rate_hint, prm):
    """A szegmens forrásrészének kapuzása: nyitott szakaszok a szegmens elejéhez képest."""
    af = audio.get_file(path)
    if af is None:
        return []
    out = []
    step = af.rate * 60                      # percenként olvas, átfedéssel, hogy a határon ne vágjon rosszul
    ov = int(af.rate * (float(prm['hold']) + float(prm['pre_trig']) + float(prm['min_det']) + 0.5))
    s = 0
    while s < length:
        a = max(0, src + s - ov)
        b = min(af.frames, src + min(length, s + step) + ov)
        if b <= a:
            break
        x = af.read(a, b - a)
        for ia, ib in gate_intervals(x, af.rate, prm):
            ga, gb = a + ia - src, a + ib - src            # a szegmenshez képest
            out.append([max(0, ga), min(length, gb)])
        s += step
    out.sort()
    merged = []
    min_off = int(round(float(prm['min_off']) * af.rate))
    for a, b in out:
        if b <= a:
            continue
        if merged and a - merged[-1][1] <= min_off:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    min_on = int(round(float(prm['min_on']) * af.rate))
    return [(a, b) for a, b in merged if b - a >= max(1, min_on)]


def apply_to_part(project, ti, part, opens, prm, lo=None, hi=None):
    """A kapu alkalmazása egy szegmensre. opens: nyitott szakaszok a szegmens elejéhez képest.
    lo, hi: csak ezen az idővonal-tartományon belül módosít (pl. L–R). Visszaad: (nyitott, zárt) darabszám."""
    rate = project.rate
    mode = prm['mode']
    floor = 10 ** (float(prm['floor_db']) / 20) if mode == 'floor' else 0.0
    fi = int(round(float(prm['fade_in']) * rate))
    fo = int(round(float(prm['fade_out']) * rate))
    lo = part.pos if lo is None else max(lo, part.pos)
    hi = part.end if hi is None else min(hi, part.end)
    if hi <= lo:
        return 0, 0
    # nyitott szakaszok idővonalon, a tartományra vágva
    ons = []
    for a, b in opens:
        a, b = part.pos + a, part.pos + b
        a, b = max(a, lo), min(b, hi)
        if b > a:
            ons.append((a, b))
    # zárt szakaszok a tartományon belül
    offs, cur = [], lo
    for a, b in ons:
        if a > cur:
            offs.append((cur, a))
        cur = max(cur, b)
    if cur < hi:
        offs.append((cur, hi))
    if not offs:
        return len(ons), 0
    # rámpák a nyitott részeken belül (ha a szakasz rövid, arányosan rövidül)
    ramps = []                                   # (a, b, f0, f1) – szorzó rámpa
    off_ends = {b for _a, b in offs}
    off_starts = {a for a, _b in offs}
    for a, b in ons:
        L = b - a
        ri = fi if a in off_ends else 0          # csak ott úszik be, ahol előtte zárt rész van
        ro = fo if b in off_starts else 0
        if ri + ro > L:
            k = L / float(ri + ro)
            ri, ro = int(ri * k), int(ro * k)
        if ri > 0:
            ramps.append((a, a + ri, floor, 1.0))
        if ro > 0:
            ramps.append((b - ro, b, 1.0, floor))
    cuts = set()
    for a, b in offs:
        cuts.add(a); cuts.add(b)
    for a, b, _f0, _f1 in ramps:
        cuts.add(a); cuts.add(b)
    # darabolás egyszerre (a project.split sávonkénti rendezése sok vágásnál lassú lenne)
    t = project.tracks[ti]
    pts = [at for at in sorted(cuts) if part.pos < at < part.end]
    bounds = [part.pos] + pts + [part.end]
    pieces = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        p = part if k == 0 else part.clone()
        pieces.append((p, a, b))
    g = [part.gain_at(x) for x in bounds]
    src0, pos0 = part.src, part.pos
    for k, (p, a, b) in enumerate(pieces):
        p.pos, p.src, p.length = a, src0 + (a - pos0), b - a
        p.g0, p.g1 = g[k], g[k + 1]
        if k:
            t.parts.append(p)
    pieces = [p for p, _a, _b in pieces]
    offset = {(a, b) for a, b in offs}
    rmap = {(a, b): (f0, f1) for a, b, f0, f1 in ramps}
    for p in pieces:
        if (p.pos, p.end) in offset:
            if mode == 'remove':
                t.parts.remove(p)
            elif mode == 'mute':
                p.muted = True
            else:
                p.g0 *= floor; p.g1 *= floor
        elif (p.pos, p.end) in rmap:
            f0, f1 = rmap[(p.pos, p.end)]
            p.g0 *= f0; p.g1 *= f1
    t.sort()
    return len(ons), len(offs)


def save_preset(path, prm):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dict(soundpicture_noisegate=1, **prm), f, indent=1, ensure_ascii=False)


def load_preset(path):
    with open(path, encoding='utf-8') as f:
        d = json.load(f)
    out = dict(DEFAULTS)
    for k in DEFAULTS:
        if k in d:
            out[k] = d[k] if k == 'mode' else float(d[k])
    if out['mode'] not in ('remove', 'mute', 'floor'):
        out['mode'] = 'floor'
    return out


# ======================================================================================
# Ablak
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QDoubleSpinBox,   # noqa: E402
                               QRadioButton, QPushButton, QComboBox, QFileDialog, QMessageBox, QButtonGroup,
                               QGroupBox)

APP = 'SoundPicture'
FIELDS = [  # kulcs, felirat, egység, min, max, lépés, tizedes
    ('on_db', 'On Lvl', 'dB', -96, 0, 0.5, 1),
    ('off_db', 'Off Lvl', 'dB', -96, 0, 0.5, 1),
    ('floor_db', 'Flr Lvl', 'dB', -96, 0, 0.5, 1),
    ('min_det', 'Min Det', 's', 0, 2, 0.005, 3),
    ('pre_trig', 'Pre Trig', 's', 0, 2, 0.005, 3),
    ('hold', 'Hold', 's', 0, 5, 0.005, 3),
    ('min_on', 'Min On', 's', 0, 10, 0.01, 3),
    ('min_off', 'Min Off', 's', 0, 10, 0.01, 3),
    ('fade_in', 'Fd In', 's', 0, 2, 0.005, 3),
    ('fade_out', 'Fd Out', 's', 0, 2, 0.005, 3),
]
TIPS = {
    'on_db': 'E szint (csúcsérték) fölött nyit a kapu.',
    'off_db': 'E szint alatt zár a kapu (legfeljebb az On szint).',
    'floor_db': 'A zárt részek hangereje „Floor” módban.',
    'min_det': 'Ennyi ideig kell az On szint fölött maradnia a nyitáshoz.',
    'pre_trig': 'A nyitott rész ennyivel a nyitás előtt kezdődik.',
    'hold': 'A szint leesése után ennyivel később zár.',
    'min_on': 'Ennél rövidebb nyitott rész nem marad meg.',
    'min_off': 'Ennél rövidebb zárt rész nem keletkezik.',
    'fade_in': 'Hangerő-rámpa a nyitott részek elején.',
    'fade_out': 'Hangerő-rámpa a nyitott részek végén.',
}


class GateDialog(QDialog):
    """A Soundscape NoiseGate Function Settings ablakának megfelelője."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T('Zajkapu (NoiseGate) beállításai'))
        lay = QVBoxLayout(self)
        hb = QHBoxLayout(); lay.addLayout(hb)
        hb.addWidget(QLabel(T('Hol:')))
        self.cb_where = QComboBox()
        if win.selected():
            self.cb_where.addItem(T('a kijelölt szegmensekben'), 'sel')
        self.cb_where.addItem(T('az aktuális sávon (L–R, ha van; különben az egészen)'), 'track')
        hb.addWidget(self.cb_where, 1)
        prm = self.stored()
        groups = [(T('Szintek'), FIELDS[0:3]), (T('Időzítés'), FIELDS[3:6]), (T('Hosszak és rámpák'), FIELDS[6:10])]
        gl = QHBoxLayout(); lay.addLayout(gl)
        self.sp = {}
        for title, flds in groups:
            gb = QGroupBox(title); g = QGridLayout(gb); gl.addWidget(gb)
            for r, (k, lab, unit, lo, hi, st, dec) in enumerate(flds):
                g.addWidget(QLabel('%s (%s)' % (lab, unit)), r, 0)
                s = QDoubleSpinBox(); s.setRange(lo, hi); s.setSingleStep(st); s.setDecimals(dec)
                s.setValue(float(prm[k])); s.setToolTip(T(TIPS[k])); s.setKeyboardTracking(False)
                g.addWidget(s, r, 1)
                self.sp[k] = s
        self.sp['on_db'].valueChanged.connect(lambda v: self.sp['off_db'].setValue(min(self.sp['off_db'].value(), v)))
        self.sp['off_db'].valueChanged.connect(lambda v: self.sp['on_db'].setValue(max(self.sp['on_db'].value(), v)))
        self.grp = QButtonGroup(self)
        self.rb = {}
        for k, lab in (('remove', T('A zárt részek eltávolítása (Remove)')),
                       ('mute', T('A zárt részek némítása (Mute)')),
                       ('floor', T('A zárt részek lehalkítása a Floor szintre (Floor Level)'))):
            r = QRadioButton(lab); self.grp.addButton(r); self.rb[k] = r; lay.addWidget(r)
        self.rb.get(prm['mode'], self.rb['floor']).setChecked(True)
        self.lab = QLabel(T('Tipp: az On Lvl a szünetek zaja fölé, a beszéd halk részei alá kerüljön.'))
        self.lab.setWordWrap(True)
        lay.addWidget(self.lab)
        hb = QHBoxLayout(); lay.addLayout(hb)
        b = QPushButton(T('Megnyitás…')); b.clicked.connect(self.open_preset); hb.addWidget(b)
        b = QPushButton(T('Mentés…')); b.clicked.connect(self.save_preset); hb.addWidget(b)
        b = QPushButton(T('Alapértékek')); b.clicked.connect(lambda: self.set_params(DEFAULTS)); hb.addWidget(b)
        b = QPushButton(T('Szintmérés')); b.setToolTip(T('Megméri a kijelölés zajszintjét és beszédszintjét, és javasol On/Off szintet.'))
        b.clicked.connect(self.measure); hb.addWidget(b)
        hb.addStretch(1)
        b = QPushButton(T('OK')); b.setDefault(True); b.clicked.connect(self.run); hb.addWidget(b)
        b = QPushButton(T('Mégse')); b.clicked.connect(self.reject); hb.addWidget(b)

    # ---------- paraméterek
    def stored(self):
        s = self.win.settings.value('gate/params', '')
        prm = dict(DEFAULTS)
        try:
            if s:
                d = json.loads(s)
                prm.update({k: d[k] for k in DEFAULTS if k in d})
        except Exception:
            pass
        return prm

    def params(self):
        prm = {k: float(s.value()) for k, s in self.sp.items()}
        prm['mode'] = next(k for k, r in self.rb.items() if r.isChecked())
        return prm

    def set_params(self, prm):
        for k, s in self.sp.items():
            s.blockSignals(True); s.setValue(float(prm[k])); s.blockSignals(False)
        self.rb.get(prm.get('mode', 'floor'), self.rb['floor']).setChecked(True)

    def open_preset(self):
        d = str(self.win.settings.value('gate/dir', '') or '')
        p, _ = QFileDialog.getOpenFileName(self, T('Zajkapu-beállítás megnyitása'), d, T('Zajkapu-beállítás (*.hkgate);;Minden fájl (*)'))
        if not p:
            return
        try:
            self.set_params(load_preset(p))
            self.win.settings.setValue('gate/dir', os.path.dirname(p))
            self.setWindowTitle(T('Zajkapu (NoiseGate) beállításai') + ' – ' + os.path.splitext(os.path.basename(p))[0])
        except Exception as e:
            QMessageBox.warning(self, APP, T('A beállítás nem olvasható:\n%s') % e)

    def save_preset(self):
        d = str(self.win.settings.value('gate/dir', '') or '')
        p, _ = QFileDialog.getSaveFileName(self, T('Zajkapu-beállítás mentése'), d, T('Zajkapu-beállítás (*.hkgate)'))
        if not p:
            return
        if not p.lower().endswith('.hkgate'):
            p += '.hkgate'
        try:
            save_preset(p, self.params())
            self.win.settings.setValue('gate/dir', os.path.dirname(p))
            self.setWindowTitle(T('Zajkapu (NoiseGate) beállításai') + ' – ' + os.path.splitext(os.path.basename(p))[0])
        except Exception as e:
            QMessageBox.warning(self, APP, str(e))

    # ---------- hatókör
    def scope(self):
        win, pr = self.win, self.win.project
        if self.cb_where.currentData() == 'sel':
            return [(ti, p, None, None) for ti, p in win.selected() if not p.off and p.path]
        ti = win.view.cur_track
        if not (0 <= ti < len(pr.tracks)):
            return []
        if pr.loc_r > pr.loc_l:
            a, b = pr.loc_l, pr.loc_r
        else:
            a, b = None, None
        return [(ti, p, a, b) for p in pr.tracks[ti].parts
                if not p.off and p.path and (a is None or (p.end > a and p.pos < b))]

    def measure(self):
        """Zajszint (a csendes részek) és beszédszint a hatókörben – javaslat az On/Off szintre."""
        parts = self.scope()[:50]
        if not parts:
            self.lab.setText(T('Nincs mit megmérni.')); return
        envs = []
        for _ti, p, _a, _b in parts:
            af = audio.get_file(p.path)
            if af is None:
                continue
            n = min(p.length, af.rate * 120)
            x = af.read(p.src, max(0, min(n, af.frames - p.src)))
            if len(x):
                e, _h = envelope_db(x, af.rate)
                hop = max(1, len(e) // 20000)
                envs.append(e[::hop] if hop > 1 else e)
        if not envs:
            self.lab.setText(T('Nincs mit megmérni.')); return
        e = np.concatenate(envs)
        # 10 ms-os csúcsokból: a halk tized a zaj, a hangos tized a beszéd
        k = max(1, int(10 / DET_MS))
        m = len(e) // k * k
        e10 = e[:m].reshape(-1, k).max(1) if m else e
        noise = float(np.percentile(e10, 10)); loud = float(np.percentile(e10, 90))
        on = round(min(loud - 12, noise + (loud - noise) * 0.45) * 2) / 2
        off = round(max(noise + 3, on - 10) * 2) / 2
        self.lab.setText(T('Zajszint ≈ %.1f dB, beszédszint ≈ %.1f dB. Javaslat: On Lvl %.1f dB, Off Lvl %.1f dB – beállítva.')
                         % (noise, loud, on, off))
        self.sp['on_db'].setValue(on); self.sp['off_db'].setValue(min(off, on))

    # ---------- végrehajtás
    def run(self):
        import tools
        win, pr = self.win, self.win.project
        prm = self.params()
        win.settings.setValue('gate/params', json.dumps(prm))
        parts = self.scope()
        if not parts:
            QMessageBox.information(self, APP, T('Nincs kijelölt szegmens és az aktuális sávon sincs mit kapuzni.')); return
        jobs = [(ti, p.id, p.path, p.src, p.length, a, b) for ti, p, a, b in parts]

        def work(prog, cancel):
            out = []
            for k, (ti, pid, path, src, ln, a, b) in enumerate(jobs):
                if cancel():
                    return None
                prog(k / len(jobs))
                out.append((ti, pid, analyze(path, src, ln, pr.rate, prm), a, b))
            return out

        def done(res, err):
            if err is not None:
                QMessageBox.warning(self, APP, str(err)); return
            if res is None:
                return
            win.stop()
            pr.checkpoint()
            byid = {q.id: (ti, q) for ti, q in pr.all_parts()}
            n_on = n_off = 0
            for ti, pid, opens, a, b in res:
                if pid not in byid:
                    continue
                t_i, part = byid[pid]
                o, f = apply_to_part(pr, t_i, part, opens, prm, a, b)
                n_on += o; n_off += f
            win.view.sel.clear()
            pr.changed(); win.refresh()
            mode = {'remove': T('eltávolítva'), 'mute': T('némítva'), 'floor': T('lehalkítva %g dB-re') % prm['floor_db']}[prm['mode']]
            win.status.setText(T('Zajkapu: %d nyitott rész, %d zárt rész %s – a szegmensek egyenként szerkeszthetők, Ctrl+Z visszaállítja.')
                               % (n_on, n_off, mode))
            self.accept()
        tools.run_with_progress(self, T('Zajkapu…'), work, done)
