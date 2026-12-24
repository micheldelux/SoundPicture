# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – kezelőfelület. A munkamenet és a billentyűkiosztás a Soundscape 7.2-t követi."""
import os, threading, time
import i18n, hkpaths
from i18n import T
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QLineF, QSettings, Signal, QProcess, QEvent
from PySide6.QtGui import (QPainter, QColor, QPen, QFont, QAction, QPolygonF, QKeySequence, QActionGroup)
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QScrollBar, QLabel, QFileDialog,
                               QMessageBox, QInputDialog, QDialog, QListWidget, QDialogButtonBox, QPushButton,
                               QSizePolicy, QApplication)

import arrio, audio, datrestore, fx, video, aafimport, textdoc, tools, export, ptximport, dawproject
import numpy as np
from model import Project, Part

APP = 'SoundPicture'
VERSION = '0.26.1'

# ---------- színek (saját paletta)
C_BG = QColor('#1d2127')
C_LANE = (QColor('#232830'), QColor('#262c35'))
C_HEAD = QColor('#2b313b')
C_HEAD_TXT = QColor('#c8d0da')
C_RULER = QColor('#15181d')
C_RULER_TXT = QColor('#9aa6b4')
C_PART = QColor('#3d6683')
C_PART_EDGE = QColor('#87b4d2')
C_PART_SEL = QColor('#b9802a')
C_PART_SEL_EDGE = QColor('#ffd27a')
C_PART_MUTE = QColor('#4a4f57')
C_WAVE = QColor('#d6e7f2')
C_GAIN = QColor('#ffe066')
C_CUR = QColor('#ff4d4d')
C_LOCL = QColor('#4aa3ff')
C_LOCR = QColor('#ff9a3d')
C_MARK = QColor('#9be37a')
C_LCD_BG = QColor('#0b0d10')
C_LCD = QColor('#ffb000')

TOOLS = [  # azonosító, felirat, billentyű (Ctrl+…), leírás
    ('move', 'Move', 'M', T('Kombinált eszköz (mint a Cubase-ben): a szegmens közepét húzva mozgatás, a szélét húzva\n'
                            'az eleje / vége, a bal felső sarkát húzva fade in, a jobb felsőt fade out,\n'
                            'felül középen a hangerő. Kattintás: kijelölés.')),
    ('copy', 'Copy', 'C', T('Másolás húzással')),
    ('cut', 'Cut', 'X', T('Vágás a kattintás helyén')),
    ('trim', 'Trim', 'T', T('Eleje / vége húzása (Alt+húzás: időnyújtás)')),
    ('stretch', 'Stretch', '', T('Időnyújtás: a szegmens végét vagy elejét húzva a hang hossza változik,\na hangmagasság marad (mint a Cubase-ben). Ctrl+Shift+T')),
    ('fadein', 'Fade In', 'E', T('Felúsztatás a szegmens elejétől a kattintásig')),
    ('fadeout', 'Fade Out', 'F', T('Leúsztatás a kattintástól a szegmens végéig')),
    ('volume', 'Volume', 'V', T('Hangerő: húzás fel/le')),
    ('mute', 'Mute', 'U', T('Szegmens némítása / vissza')),
    ('delete', 'Delete', 'D', T('Szegmens törlése')),
    ('zoom', 'Zoom', '', T('Nagyítás téglalappal, dupla kattintás: vissza')),
    ('menu', T('Menü'), '', T('Egér menü: sávok hozzáadása/törlése, hangerő, törlés (alapból a jobb egérgombon)')),
]
TOOL_NAMES = {t[0]: t[1] for t in TOOLS}

RULER_H = 36
LANE_H = 30            # egy felvételi alsáv magassága
C_TAKE_ON = QColor('#ffb000')
HEAD_W = 148
FPS = 25


def tc(samples, rate):
    """Időkód óó:pp:mm:kk (25 kép/s)."""
    if samples < 0:
        samples = 0
    s = samples / rate
    h = int(s // 3600); m = int(s % 3600 // 60); sec = int(s % 60); f = int((s - int(s)) * FPS)
    return '%02d:%02d:%02d:%02d' % (h, m, sec, f)


def parse_tc(text, rate):
    p = [int(x) for x in text.replace('.', ':').split(':') if x.strip() != '']
    while len(p) < 4:
        p.insert(0, 0)
    h, m, s, f = p[-4:]
    return int(((h * 3600 + m * 60 + s) + f / FPS) * rate)


# =====================================================================================
class Display(QWidget):
    """Időkijelző; kattintásra beírható érték."""
    clicked = Signal()

    def __init__(self, label, color=C_LCD, big=False):
        super().__init__()
        self.label, self.color, self.big = label, color, big
        self.text = '00:00:00:00'
        self.sub = ''
        self.setMinimumWidth(190 if big else 130)
        self.setFixedHeight(46 if big else 34)
        self.setCursor(Qt.PointingHandCursor)

    def set(self, t, sub=''):
        if t != self.text or sub != self.sub:
            self.text, self.sub = t, sub; self.update()

    def mousePressEvent(self, e):
        self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), C_LCD_BG)
        p.setPen(QColor('#3a4048')); p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setPen(QColor('#7d8794')); p.setFont(QFont('Segoe UI', 7))
        p.drawText(4, 10, self.label)
        if self.sub:
            p.setPen(QColor('#9aa6b4')); p.setFont(QFont('Consolas', 7))
            p.drawText(self.rect().adjusted(0, 1, -6, 0), Qt.AlignRight | Qt.AlignTop, self.sub)
        f = QFont('Consolas', 18 if self.big else 12); f.setBold(True)
        p.setFont(f); p.setPen(self.color)
        p.drawText(self.rect().adjusted(0, 8, -6, 0), Qt.AlignRight | Qt.AlignVCenter, self.text)


class FormatBox(QWidget):
    """A projekt mintavétele és felvételi bitmélysége; kattintásra állítható."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setFixedSize(118, 46)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(T('A projekt mintavételi frekvenciája és a felvétel bitmélysége.\nKattints az átállításhoz.'))

    def mousePressEvent(self, e):
        from PySide6.QtWidgets import QMenu
        pr = self.win.project
        m = QMenu(self)
        m.addSection(T('Mintavétel'))
        for r in audio.RATES:
            a = m.addAction('%g kHz' % (r / 1000)); a.setCheckable(True); a.setChecked(r == pr.rate)
            a.triggered.connect(lambda _=False, r=r: self.win.set_rate(r))
        m.addSection(T('Bitmélység (felvétel)'))
        cur = self.win.rec_fmt()
        for k, lab in audio.FORMATS:
            a = m.addAction(lab); a.setCheckable(True); a.setChecked(k == cur)
            a.triggered.connect(lambda _=False, k=k: self.win.set_bits(k))
        m.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), C_LCD_BG)
        p.setPen(QColor('#3a4048')); p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setPen(QColor('#7d8794')); p.setFont(QFont('Segoe UI', 7))
        p.drawText(4, 10, T('PROJEKT'))
        pr = self.win.project
        f = QFont('Consolas', 11); f.setBold(True); p.setFont(f)
        p.setPen(QColor('#7fd3ff'))
        p.drawText(QRectF(4, 12, self.width() - 8, 16), Qt.AlignRight | Qt.AlignVCenter, '%g kHz' % (pr.rate / 1000))
        p.setPen(QColor('#9be37a'))
        p.drawText(QRectF(4, 28, self.width() - 8, 16), Qt.AlignRight | Qt.AlignVCenter, dict(audio.FORMATS)[self.win.rec_fmt()])


class ToolButton(QWidget):
    """Eszközgomb. Bal kattintás: a bal egérgombhoz rendeli, jobb kattintás: a jobbhoz (mint a Soundscape-ben)."""

    def __init__(self, win, tid, label, tip):
        super().__init__()
        self.win, self.tid, self.label = win, tid, label
        self.setToolTip(tip)
        self.setFixedSize(66, 40)
        self.setFocusPolicy(Qt.NoFocus)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.win.set_tool('L', self.tid)
        elif e.button() == Qt.RightButton:
            self.win.set_tool('R', self.tid)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        l = self.win.tool_l == self.tid; r = self.win.tool_r == self.tid
        bg = QColor('#3a4350') if (l or r) else QColor('#2a3039')
        p.setBrush(bg); p.setPen(QColor('#4b5562'))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 4, 4)
        p.setPen(QColor('#e3e8ee')); p.setFont(QFont('Segoe UI', 8))
        p.drawText(self.rect().adjusted(0, 0, 0, -10), Qt.AlignCenter, self.label)
        p.setFont(QFont('Segoe UI', 7, QFont.Bold))
        if l:
            p.setPen(C_LOCL); p.drawText(6, 36, 'L')
        if r:
            p.setPen(C_LOCR); p.drawText(52, 36, 'R')


class Button(QPushButton):
    def __init__(self, text, cb, tip=''):
        super().__init__(text)
        self.setFocusPolicy(Qt.NoFocus)
        self.clicked.connect(cb)
        self.setToolTip(tip)
        self.setFixedHeight(30)
        self.setMinimumWidth(max(44, self.fontMetrics().horizontalAdvance(text) + 22))


# =====================================================================================
class ArrangeView(QWidget):
    """A sávok és szegmensek nézete (Arrange ablak)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.spp = 400.0        # minta / pixel
        self.x0 = 0             # bal szél (minta)
        self.y0 = 0             # függőleges görgetés (pixel)
        self.th = 44            # sávmagasság
        self.sel = set()        # kijelölt szegmensek azonosítói
        self.drag = None
        self.zoom_hist = []
        self.cur_track = 0
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # ---------- koordináták
    @property
    def pr(self):
        return self.win.project

    def x_of(self, s):
        return HEAD_W + (s - self.x0) / self.spp

    def s_of(self, x):
        return int(self.x0 + (x - HEAD_W) * self.spp)

    def base_h(self, ti):
        """A sáv fő sorának magassága (sávonként egérrel állítható)."""
        hh = getattr(self.pr.tracks[ti], 'h', None) if 0 <= ti < len(self.pr.tracks) else None
        return hh or self.th

    def shown_lanes(self, ti):
        t = self.pr.tracks[ti]
        return t.lanes() if getattr(t, 'lanes_open', False) else []

    def h(self, ti):
        """A sáv teljes magassága (a nyitott felvételi alsávokkal együtt)."""
        if not 0 <= ti < len(self.pr.tracks):
            return self.th
        return self.base_h(ti) * (1 + len(self.shown_lanes(ti)))

    def lane_h(self, ti):
        """Az alsávok ugyanolyan magasak, mint a sáv."""
        return self.base_h(ti)

    def lane_hit(self, x, y):
        """(sáv, alsáv, szegmens, a pöttyre kattintott-e) – ha az egér egy felvételi alsávon van."""
        ti = self.track_at(y)
        if ti is None:
            return None
        yy = y - self.y_of(ti) - self.base_h(ti)
        lanes = self.shown_lanes(ti)
        if yy < 0 or not lanes:
            return None
        k = int(yy // self.lane_h(ti))
        if k >= len(lanes):
            return None
        lane = lanes[k]
        if x < HEAD_W:
            return ti, lane, None, True
        s = self.s_of(x)
        hit = None
        for p in self.pr.tracks[ti].parts:
            if p.lane == lane and p.pos <= s < p.end:
                hit = p
        dot = hit is not None and abs(x - (max(self.x_of(hit.pos), HEAD_W) + 9)) <= 8
        return ti, lane, hit, dot

    EDGE_PX = 6

    HANDLE_PX = 7
    HANDLE_MIN_W = 24

    def handles(self, ti, part, x1=None, x2=None):
        """A szegmens fogantyúi: [(fajta, x)] – 'in' (fade in vége / a szegmens eleje), 'out', 'vol'."""
        pr = self.pr
        x1 = self.x_of(part.pos) if x1 is None else x1
        x2 = self.x_of(part.end) if x2 is None else x2
        if pr.is_fade_in(part):
            return [('in', x2)]
        if pr.is_fade_out(part):
            return [('out', x1)]
        out = []
        q = pr.neighbour(ti, part, -1)
        if q is None or not pr.is_fade_in(q):
            out.append(('in', x1 + 4))
        q = pr.neighbour(ti, part, 1)
        if q is None or not pr.is_fade_out(q):
            out.append(('out', x2 - 4))
        if x2 - x1 >= 60:
            out.append(('vol', (x1 + x2) / 2))
        return out

    def with_fades(self, pairs):
        """A szegmensek és a hozzájuk tapadó fade-szegmensek (hogy a hangerő állításakor a fade is vele menjen)."""
        pr = self.pr
        out, seen = [], set()
        for ti, q in pairs:
            cand = [q]
            if not pr.is_fade_in(q) and not pr.is_fade_out(q):
                a, b = pr.neighbour(ti, q, -1), pr.neighbour(ti, q, 1)
                if a is not None and pr.is_fade_in(a):
                    cand.append(a)
                if b is not None and pr.is_fade_out(b):
                    cand.append(b)
            for c in cand:
                if id(c) not in seen:
                    seen.add(id(c)); out.append(c)
        return out

    def fade_handle(self, x, y):
        """Fogantyú az egér alatt (a szegmens felső sávjában): (sáv, szegmens, 'in'|'out'|'vol')."""
        if x < HEAD_W:
            return None
        ti = self.track_at(y)
        if ti is None:
            return None
        yy = y - self.y_of(ti)
        bh = self.base_h(ti)
        if bh < 24 or not (0 <= yy <= min(16, bh * 0.4)):
            return None
        s = self.s_of(x)
        pad = int((self.HANDLE_PX + 2) * self.spp)
        best = None
        for p in self.pr.tracks[ti].parts:
            if p.off or p.muted or p.end < s - pad or p.pos > s + pad:
                continue
            x1, x2 = self.x_of(p.pos), self.x_of(p.end)
            if x2 - x1 < self.HANDLE_MIN_W:
                continue
            for kind, hx in self.handles(ti, p, x1, x2):
                dist = abs(x - hx)
                if dist <= self.HANDLE_PX and (best is None or dist < best[0]):
                    best = (dist, p, kind)
        return (ti, best[1], best[2]) if best else None

    def start_handle_drag(self, ti, part, kind, x, y):
        import copy
        pr = self.pr
        pr.checkpoint()
        if kind == 'vol':
            targets = self.with_fades([(tj, q) for tj, q in pr.all_parts() if q.id in self.sel] if part.id in self.sel else [(ti, part)])
            self.drag = {'tool': 'volume', 'x': x, 'y': y, 'ti': ti, 'part': part, 'moved': False, 's': self.s_of(x),
                         'orig': (part.g0, part.g1), 'targets': [(q, q.g0, q.g1) for q in targets]}
            return
        self.drag = {'tool': 'fadedrag', 'kind': kind, 'x': x, 'y': y, 'ti': ti, 'part': part, 'pid': part.id,
                     'snap': copy.deepcopy(pr.tracks[ti].parts), 'moved': False, 's': self.s_of(x)}

    def part_edge(self, x, y):
        """Szegmens eleje / vége az egér alatt (fő sorban és alsávon is): (sáv, szegmens, 'start'|'end')."""
        if x < HEAD_W:
            return None
        ti = self.track_at(y)
        if ti is None:
            return None
        yy = y - self.y_of(ti)
        bh = self.base_h(ti)
        if yy < bh:
            cands = [p for p in self.pr.tracks[ti].parts if not p.off]
        else:
            lanes = self.shown_lanes(ti)
            k = int((yy - bh) // self.lane_h(ti))
            if not lanes or k >= len(lanes):
                return None
            cands = [p for p in self.pr.tracks[ti].parts if p.lane == lanes[k]]
        best = None
        for p in cands:
            x1, x2 = self.x_of(p.pos), self.x_of(p.end)
            if x2 - x1 < 3 * self.EDGE_PX:
                continue
            for edge, ex, inside in (('start', x1, x >= x1), ('end', x2, x <= x2)):
                dist = abs(x - ex)
                if dist <= self.EDGE_PX:
                    score = dist - (100 if inside else 0)        # a szegmensen belüli élt részesítjük előnyben
                    if best is None or score < best[0]:
                        best = (score, p, edge)
        return (ti, best[1], best[2]) if best else None

    def start_edge_trim(self, ti, part, edge, x, y):
        pr = self.pr
        pr.checkpoint()
        import copy
        self.drag = {'tool': 'edgetrim', 'x': x, 'y': y, 'ti': ti, 'part': part, 'pid': part.id, 'edge': edge,
                     'snap': copy.deepcopy(pr.tracks[ti].parts), 'moved': False, 's': self.s_of(x)}

    def lane_toggle_rect(self, ti):
        return QRectF(6, self.y_of(ti) + self.base_h(ti) - 17, 22, 15)

    def offsets(self):
        off, acc = [], 0
        for ti in range(len(self.pr.tracks)):
            off.append(acc); acc += self.h(ti)
        return off, acc

    def total_height(self):
        return self.offsets()[1]

    def track_at(self, y):
        if y < RULER_H:
            return None
        import bisect
        off, tot = self.offsets()
        yy = y - RULER_H + self.y0
        if yy >= tot:
            return None
        t = bisect.bisect_right(off, yy) - 1
        return t if 0 <= t < len(self.pr.tracks) else None

    def y_of(self, ti):
        if ti >= len(self.pr.tracks):
            return RULER_H + self.total_height() + (ti - len(self.pr.tracks)) * self.th - self.y0
        return RULER_H + self.offsets()[0][ti] - self.y0

    def edge_at(self, y):
        """Melyik sáv alsó széle van az egér alatt (±4 pixel) – ezzel húzható a sávmagasság."""
        ti = self.track_at(y - 4)
        if ti is None:
            ti = self.track_at(y + 4)
        if ti is None:
            return None
        for t in (ti, ti - 1):
            if 0 <= t < len(self.pr.tracks) and abs(self.y_of(t) + self.h(t) - y) <= 4:
                return t
        return None

    def part_at(self, x, y):
        ti = self.track_at(y)
        if ti is None or x < HEAD_W:
            return None, None
        if y - self.y_of(ti) >= self.base_h(ti):            # felvételi alsáv: azt a lane_hit kezeli
            return ti, None
        s = self.s_of(x)
        hit = None
        for p in self.pr.tracks[ti].parts:
            if p.pos <= s < p.end and not p.off:
                hit = p
        return ti, hit

    def visible_samples(self):
        return int((self.width() - HEAD_W) * self.spp)

    def snap(self, s, exclude=()):
        """Illesztés szegmenshatárra, lokátorra, markerre, aktuális pozícióra (H kapcsolja)."""
        if not self.win.snap_on:
            return s
        best, bd = s, 8 * self.spp
        pts = [self.win.engine.pos, self.pr.loc_l, self.pr.loc_r] + list(self.pr.markers.values())
        if self.win.ruler_mode != 'time' and self.win.grid != 'off':
            st = self.pr.grid_step(self.win.grid)
            k = (s - self.pr.bar0) / st
            import math
            pts += [int(round(self.pr.bar0 + math.floor(k) * st)), int(round(self.pr.bar0 + math.ceil(k) * st))]
        for _, p in self.pr.all_parts():
            if p.id in exclude:
                continue
            pts += [p.pos, p.end]
        for q in pts:
            if abs(q - s) < bd:
                best, bd = q, abs(q - s)
        return best

    # ---------- zoom / görgetés
    def set_zoom(self, spp, anchor=None):
        spp = max(1.0, min(spp, 200000.0))
        if anchor is None:
            anchor = self.win.engine.pos
        ax = self.x_of(anchor)
        if not (HEAD_W <= ax <= self.width()):
            ax = HEAD_W + (self.width() - HEAD_W) / 2
        self.spp = spp
        self.x0 = max(0, int(anchor - (ax - HEAD_W) * spp))
        self.win.sync_scroll(); self.update()

    def zoom_all(self):
        self.zoom_hist.append((self.spp, self.x0))
        ln = max(self.pr.length(), self.pr.rate * 10)
        self.spp = max(1.0, ln * 1.03 / max(100, self.width() - HEAD_W))
        self.x0 = 0
        self.win.sync_scroll(); self.update()

    def zoom_tracks(self, d):
        """Minden sáv magasságának változtatása (Alt+↑/↓, PageUp/PageDown)."""
        self.th = max(20, min(400, self.th + d))
        for t in self.pr.tracks:
            if getattr(t, 'h', None):
                t.h = max(20, min(600, t.h + d))
        self.win.sync_scroll(); self.update()

    def zoom_prev(self):
        if self.zoom_hist:
            self.spp, self.x0 = self.zoom_hist.pop()
            self.win.sync_scroll(); self.update()

    def ensure_visible(self, s, center=False):
        vs = self.visible_samples()
        if center or s < self.x0 or s > self.x0 + vs:
            self.x0 = max(0, int(s - vs / 2)) if center else max(0, int(s - vs * 0.1)) if s < self.x0 else int(s - vs * 0.9)
            self.win.sync_scroll()
        self.update()

    # ---------- rajzolás
    def paintEvent(self, ev):
        p = QPainter(self)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), C_BG)
        pr = self.pr
        nt = len(pr.tracks)
        f_small = QFont('Segoe UI', 8)
        # sávok háttere
        for ti in range(nt):
            y = self.y_of(ti)
            if y > H or y + self.h(ti) < RULER_H:
                continue
            p.fillRect(HEAD_W, y, W - HEAD_W, self.h(ti), C_LANE[ti % 2])
        if not pr.tracks:
            p.setPen(QColor('#7d8794')); p.setFont(QFont('Segoe UI', 11))
            p.drawText(QRectF(HEAD_W, RULER_H, W - HEAD_W, H - RULER_H), Qt.AlignCenter,
                       T('Nincs még sáv.\nJobb klikk → „Sáv hozzáadása”, vagy húzz ide egy hangfájlt.'))
        if self.win.ruler_mode != 'time':
            self.draw_grid(p, W, H)
        # L–R tartomány
        if pr.loc_r > pr.loc_l:
            xl, xr = self.x_of(pr.loc_l), self.x_of(pr.loc_r)
            c = QColor(C_LOCL); c.setAlpha(28 if not self.win.engine.loop else 50)
            p.fillRect(QRectF(max(HEAD_W, xl), RULER_H, max(0, min(W, xr) - max(HEAD_W, xl)), H), c)
        # szegmensek
        s0, s1 = self.x0, self.x0 + self.visible_samples()
        p.setClipRect(HEAD_W, RULER_H, W - HEAD_W, H - RULER_H)
        for ti, t in enumerate(pr.tracks):
            y = self.y_of(ti)
            th = self.base_h(ti)
            if y > H or y + self.h(ti) < RULER_H:
                continue
            for part in t.parts:
                if part.off or part.end < s0 or part.pos > s1:
                    continue
                self.draw_part(p, part, y, f_small, th, ti=ti)
            for k, lane in enumerate(self.shown_lanes(ti)):        # felvételi alsávok
                lh = self.lane_h(ti)
                ly = y + th + k * lh
                p.fillRect(QRectF(HEAD_W, ly, W - HEAD_W, lh), QColor('#1b1f26'))
                p.setPen(QColor('#2c323c')); p.drawLine(QLineF(HEAD_W, ly, W, ly))
                for part in t.parts:
                    if part.lane != lane or part.end < s0 or part.pos > s1:
                        continue
                    self.draw_part(p, part, ly, f_small, lh, take=True)
            if t.inactive:
                p.fillRect(QRectF(HEAD_W, y, W - HEAD_W, self.h(ti)), QColor(24, 27, 32, 175))
                p.setPen(QColor('#98a2ae')); p.setFont(f_small)
                p.drawText(QRectF(HEAD_W + 6, y, W - HEAD_W - 12, th - 4), Qt.AlignRight | Qt.AlignBottom, T('inaktív (bounce-olva)'))
        # folyamatban lévő felvétel
        rc = self.win.engine.recorder
        if rc.state == 'rec' and rc.start_pos is not None:
            end = rc.start_pos + rc.written
            for tk in list(rc.takes):
                y = self.y_of(tk['ti']); th = self.base_h(tk['ti'])
                x1, x2 = self.x_of(rc.start_pos), self.x_of(end)
                p.setPen(QPen(QColor('#ff6060'), 1)); p.setBrush(QColor(150, 30, 30, 200))
                p.drawRect(QRectF(x1, y + 2, max(1.0, x2 - x1), th - 4))
                # élő hullámforma (sztereó sávnál bal és jobb külön)
                lines = self.wave_lines(None, -rc.start_pos, max(int(x1), HEAD_W), min(int(x2), self.width()), y + 2, th - 4,
                                        pk=tk['pk'], npk=tk['npk'])
                p.setPen(QPen(QColor('#ffd0d0'), 1)); p.drawLines(lines)
                if x2 - x1 > 40:
                    p.setPen(QColor('#ffffff')); p.setFont(f_small)
                    p.drawText(QRectF(max(x1, HEAD_W) + 3, y + 2, 200, 14), Qt.AlignLeft | Qt.AlignTop, '● ' + tk['name'])
        if self.win.auto_in and pr.loc_r > pr.loc_l:
            c = QColor('#ff3030'); c.setAlpha(40)
            xl = self.x_of(pr.loc_l); xr = self.x_of(pr.loc_r) if self.win.auto_out else W
            for ti, t in enumerate(pr.tracks):
                if t.armed:
                    p.fillRect(QRectF(max(HEAD_W, xl), self.y_of(ti), max(0, min(W, xr) - max(HEAD_W, xl)), self.h(ti)), c)
        # húzás közbeni szellemkép
        if self.drag and self.drag.get('ghost'):
            p.setPen(QPen(QColor('#ffffff'), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush)
            for ti, pos, ln in self.drag['ghost']:
                p.drawRect(QRectF(self.x_of(pos), self.y_of(ti) + 2, ln / self.spp, self.base_h(ti) - 4))
        if self.drag and self.drag.get('rect'):
            r = self.drag['rect']
            p.setPen(QPen(QColor('#ffffff'), 1, Qt.DotLine)); p.setBrush(QColor(255, 255, 255, 25))
            p.drawRect(r)
        # markerek, lokátorok, aktuális pozíció
        for n, s in pr.markers.items():
            x = self.x_of(s)
            if HEAD_W <= x <= W:
                p.setPen(QPen(C_MARK, 1, Qt.DotLine)); p.drawLine(QLineF(x, RULER_H, x, H))
        for nt in pr.notes:
            if nt.get('done'):
                continue
            x = self.x_of(nt['pos'])
            if HEAD_W <= x <= W:
                c = QColor('#ff5a5a'); c.setAlpha(110)
                p.setPen(QPen(c, 1, Qt.DashLine)); p.drawLine(QLineF(x, RULER_H, x, H))
        for s, c in ((pr.loc_l, C_LOCL), (pr.loc_r, C_LOCR)):
            x = self.x_of(s)
            if HEAD_W <= x <= W:
                p.setPen(QPen(c, 1)); p.drawLine(QLineF(x, RULER_H, x, H))
        x = self.x_of(self.win.engine.pos)
        if HEAD_W <= x <= W:
            p.setPen(QPen(C_CUR, 2)); p.drawLine(QLineF(int(x) + 0.5, 0, int(x) + 0.5, H))
        p.setClipping(False)
        self.draw_ruler(p, W)
        self.draw_heads(p, H)
        if self.win.video_lane.isVisible():
            self.win.video_lane.update()

    def wave_lines(self, path, off, cx0, cx1, top, hgt, gain_at=None, pk=None, npk=None):
        """Hullámforma-vonalak a [cx0, cx1) képpontokra. off: fájlpozíció − idővonal-pozíció.
        Sztereó fájlnál két fél magasságú hullámforma (fent a bal, lent a jobb csatorna)."""
        if cx1 <= cx0:
            return []
        if pk is None:
            if not path:
                return []
            pk = audio.cached_peaks_lr(path)
            if pk is None:
                pk = audio.cached_peaks(path)
            if pk is None:
                return []
        n = len(pk) if npk is None else npk
        nch = pk.shape[1] // 2
        sub = hgt / nch
        lines = []
        for cx in range(cx0, cx1):
            s = self.s_of(cx)
            sa = s + off
            ba, bb = int(sa // audio.PEAK_BLOCK), int((sa + self.spp) // audio.PEAK_BLOCK) + 1
            if ba >= n or bb <= 0:
                continue
            seg = pk[max(ba, 0):min(bb, n)]
            g = gain_at(s) if gain_at else 1.0
            for c in range(nch):
                mid, amp = top + sub * (c + 0.5), (sub - 4) / 2
                lo, hi = float(seg[:, 2 * c].min()) * g, float(seg[:, 2 * c + 1].max()) * g
                lo, hi = max(-1.0, min(1.0, lo)), max(-1.0, min(1.0, hi))      # 0 dB fölött se lógjon át a szomszéd sávba
                lines.append(QLineF(cx + 0.5, mid - hi * amp, cx + 0.5, mid - lo * amp + 0.5))
        if nch > 1:
            for c in range(1, nch):                     # vékony elválasztó a csatornák között
                yy = top + sub * c
                lines.append(QLineF(cx0, yy, cx1, yy))
        return lines

    def draw_part(self, p, part, y, font, th, take=False, ti=None):
        x1, x2 = self.x_of(part.pos), self.x_of(part.end)
        r = QRectF(x1, y + 2, max(1.0, x2 - x1), th - 4)
        sel = part.id in self.sel and not take
        dim = take and part.off
        fill = C_PART_MUTE if (part.muted or dim) else (C_PART_SEL if sel else C_PART)
        if dim:
            fill = QColor('#30353d')
        p.setPen(QPen(C_PART_SEL_EDGE if sel else (QColor('#555c66') if dim else C_PART_EDGE), 1))
        p.setBrush(fill)
        p.drawRect(r)
        if take:
            self._draw_take(p, part, x1, x2, y, th, font)
            return
        if part.path is None or audio.get_file(part.path) is None:
            p.setPen(QColor('#ff8080')); p.setFont(font)
            p.drawText(r.adjusted(3, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, part.name + T('  (hiányzó fájl)'))
            return
        cx0, cx1 = max(int(x1), HEAD_W), min(int(x2), self.width())
        lines = self.wave_lines(part.path, part.src - part.pos, cx0, cx1, y + 2, th - 4, part.gain_at)
        if lines:
            p.setPen(QPen(C_PART_MUTE.lighter(160) if part.muted else C_WAVE, 1))
            p.drawLines(lines)
        # hangerő-görbe, ha nem 0 dB vagy rámpa
        if abs(part.g0 - 1) > 1e-3 or abs(part.g1 - 1) > 1e-3:
            ytop, ybot = y + 3, y + th - 3
            gy = lambda g: ybot - (ybot - ytop) * min(g, 1.0)
            p.setPen(QPen(C_GAIN, 1.2))
            p.drawLine(QLineF(x1, gy(part.g0), x2, gy(part.g1)))
        if x2 - x1 > 30:
            p.setPen(QColor('#ffffff')); p.setFont(font)
            tx = max(x1, HEAD_W) + 3
            p.drawText(QRectF(tx, y + 2, x2 - tx - 2, 14), Qt.AlignLeft | Qt.AlignTop, part.name)
        # fogantyúk (mint a Cubase-ben): bal felső sarok fade in, jobb felső fade out, felül középen hangerő
        if ti is not None and not part.muted and th >= 24 and x2 - x1 >= self.HANDLE_MIN_W:
            p.setRenderHint(QPainter.Antialiasing, False)
            for kind, hx in self.handles(ti, part, x1, x2):
                if kind == 'vol':
                    p.setPen(QPen(QColor('#20242b'), 1)); p.setBrush(C_GAIN)
                    p.drawRect(QRectF(hx - 3.5, y + 3, 7, 5))
                else:
                    p.setPen(QPen(QColor('#20242b'), 1)); p.setBrush(QColor('#e8edf3'))
                    p.drawRect(QRectF(hx - 3.5, y + 3, 7, 7))

    def _draw_take(self, p, part, x1, x2, y, th, font):
        """Felvétel az alsávon: halvány hullámforma + pötty (teli = aktív, üres = nem szól)."""
        cx0, cx1 = max(int(x1), HEAD_W), min(int(x2), self.width())
        lines = self.wave_lines(part.path, part.src - part.pos, cx0, cx1, y + 2, th - 4)
        if lines:
            p.setPen(QPen(QColor('#6c7480') if part.off else C_WAVE, 1)); p.drawLines(lines)
        if x2 - x1 >= 14:
            cx = max(x1, HEAD_W) + 9
            if cx < x2 - 4:
                p.setPen(QPen(C_TAKE_ON, 1.5))
                p.setBrush(C_TAKE_ON if not part.off else QColor('#1b1f26'))
                p.drawEllipse(QPointF(cx, y + th / 2), 5, 5)
            if x2 - x1 > 50:
                p.setPen(QColor('#ffffff') if not part.off else QColor('#8a929c')); p.setFont(font)
                tx = cx + 9
                p.drawText(QRectF(tx, y + 2, x2 - tx - 2, th - 4), Qt.AlignLeft | Qt.AlignVCenter, part.name)

    def draw_ruler(self, p, W):
        p.fillRect(0, 0, W, RULER_H, C_RULER)
        mode = self.win.ruler_mode
        both = mode == 'both'
        if mode in ('time', 'both'):
            self.draw_time_ruler(p, W, 0 if both else 6, RULER_H // 2 if both else RULER_H)
        if mode in ('bars', 'both'):
            self.draw_bar_ruler(p, W, RULER_H // 2 if both else 6, RULER_H)
            if both:
                p.setPen(QColor('#2a2f37')); p.drawLine(QLineF(HEAD_W, RULER_H // 2, W, RULER_H // 2))
        self._ruler_marks(p, W)

    def draw_time_ruler(self, p, W, ytop, ybot):
        pr = self.pr
        p.setPen(C_RULER_TXT); p.setFont(QFont('Segoe UI', 7))
        # lépésköz: legalább ~90 pixel
        sec_px = pr.rate / self.spp
        step = 0.04
        for st in (0.04, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600):
            if st * sec_px >= 90:
                step = st; break
        t = int(self.x0 / pr.rate / step) * step
        end = (self.x0 + self.visible_samples()) / pr.rate
        while t <= end + step:
            x = self.x_of(t * pr.rate)
            if x >= HEAD_W:
                p.drawLine(QLineF(x, ybot - 6, x, ybot))
                lab = tc(int(t * pr.rate), pr.rate)
                if step >= 1:
                    lab = lab[:8]
                p.drawText(QPointF(x + 3, ybot - 6), lab)
            t += step

    def draw_bar_ruler(self, p, W, ytop, ybot):
        pr = self.pr
        bar = pr.bar_len(); beat = pr.spb()
        bar_px = bar / self.spp
        every = 1
        for n in (1, 2, 4, 8, 16, 32, 64, 128, 256):
            if n * bar_px >= 46:
                every = n; break
        show_beats = beat / self.spp >= 22
        first = max(0, int((self.x0 - pr.bar0) // bar))
        last = int((self.x0 + self.visible_samples() - pr.bar0) // bar) + 1
        for b in range(first, last + 1):
            s0 = pr.bar0 + b * bar
            x = self.x_of(s0)
            if b % every == 0 and x >= HEAD_W:
                p.setPen(QColor('#c7b27a')); p.drawLine(QLineF(x, ybot - 9, x, ybot))
                p.setFont(QFont('Segoe UI', 7, QFont.Bold))
                p.drawText(QPointF(x + 3, ybot - 6), str(b + 1))
            if show_beats:
                p.setPen(QColor('#6f6650')); p.setFont(QFont('Segoe UI', 6))
                for k in range(1, pr.meter[0]):
                    xb = self.x_of(s0 + k * beat)
                    if xb >= HEAD_W:
                        p.drawLine(QLineF(xb, ybot - 4, xb, ybot))
                        if beat / self.spp >= 40:
                            p.drawText(QPointF(xb + 2, ybot - 5), '%d.%d' % (b + 1, k + 1))

    def draw_grid(self, p, W, H):
        """Ütemvonalak a sávokon (ütem alapú vonalzónál)."""
        pr = self.pr
        bar, beat = pr.bar_len(), pr.spb()
        first = max(0, int((self.x0 - pr.bar0) // bar))
        last = int((self.x0 + self.visible_samples() - pr.bar0) // bar) + 1
        if bar / self.spp < 6:
            return
        show_beats = beat / self.spp >= 10
        for b in range(first, last + 1):
            s0 = pr.bar0 + b * bar
            x = self.x_of(s0)
            if x >= HEAD_W:
                p.setPen(QColor(255, 255, 255, 34)); p.drawLine(QLineF(x, RULER_H, x, H))
            if show_beats:
                p.setPen(QColor(255, 255, 255, 13))
                for k in range(1, pr.meter[0]):
                    xb = self.x_of(s0 + k * beat)
                    if xb >= HEAD_W:
                        p.drawLine(QLineF(xb, RULER_H, xb, H))

    def _ruler_marks(self, p, W):
        pr = self.pr
        for s, c, txt in ((pr.loc_l, C_LOCL, 'L'), (pr.loc_r, C_LOCR, 'R')):
            x = self.x_of(s)
            if HEAD_W <= x <= W:
                p.setBrush(c); p.setPen(Qt.NoPen)
                p.drawPolygon(QPolygonF([QPointF(x - 6, RULER_H - 12), QPointF(x + 6, RULER_H - 12), QPointF(x, RULER_H)]))
        p.setFont(QFont('Segoe UI', 7, QFont.Bold))
        for n, s in pr.markers.items():
            x = self.x_of(s)
            if HEAD_W <= x <= W:
                nm = pr.marker_names.get(n)
                p.setPen(C_MARK); p.drawText(QPointF(x + 2, 9), str(n) + ('  ' + nm if nm else ''))
        for nt in pr.notes:                                      # javítandó-jelölők
            x = self.x_of(nt['pos'])
            if HEAD_W <= x <= W:
                c = QColor('#5a6270') if nt.get('done') else QColor({'skip': '#e05050', 'diff': '#e0a020', 'pause': '#5aa0e0'}.get(nt.get('kind'), '#ff5a5a'))
                p.setBrush(c); p.setPen(Qt.NoPen)
                p.drawPolygon(QPolygonF([QPointF(x - 5, RULER_H), QPointF(x + 5, RULER_H), QPointF(x, RULER_H - 9)]))
        p.fillRect(0, 0, HEAD_W, RULER_H, C_RULER)
        p.setPen(QColor('#7d8794')); p.setFont(QFont('Segoe UI', 8, QFont.Bold))
        mode = self.win.ruler_mode
        if mode == 'both':
            p.drawText(QRectF(6, 0, HEAD_W, RULER_H // 2), Qt.AlignVCenter, T('Idő'))
            p.setPen(QColor('#c7b27a')); p.drawText(QRectF(6, RULER_H // 2, HEAD_W, RULER_H // 2), Qt.AlignVCenter,
                                                    T('Ütem  %g BPM %d/%d') % (pr.tempo, pr.meter[0], pr.meter[1]))
        elif mode == 'bars':
            p.setPen(QColor('#c7b27a')); p.drawText(QRectF(6, 0, HEAD_W, RULER_H), Qt.AlignVCenter,
                                                    T('Ütem  %g BPM %d/%d') % (pr.tempo, pr.meter[0], pr.meter[1]))
        else:
            p.drawText(QRectF(6, 0, HEAD_W, RULER_H), Qt.AlignVCenter, APP)

    def draw_heads(self, p, H):
        pr = self.pr
        p.setClipRect(0, RULER_H, HEAD_W, H - RULER_H)
        for ti, t in enumerate(pr.tracks):
            y = self.y_of(ti)
            th = self.h(ti)
            if y > H or y + th < RULER_H:
                continue
            cur = ti == self.cur_track
            p.fillRect(0, y, HEAD_W, th, C_HEAD.lighter(125) if cur else C_HEAD)
            if cur:
                p.fillRect(0, y, 3, th, C_LCD)
            p.setPen(QColor('#1a1e24')); p.drawLine(0, y + th - 1, HEAD_W, y + th - 1)
            p.setPen(QColor('#3a424d')); p.drawLine(0, y + th - 2, HEAD_W, y + th - 2)
            bh = self.base_h(ti)
            p.setPen(C_HEAD_TXT); p.setFont(QFont('Segoe UI', 9, QFont.Bold))
            p.drawText(QRectF(6, y, 30, min(bh, 60) if t.lanes() else bh), Qt.AlignVCenter, str(ti + 1))
            if t.stereo:                                    # sztereó sáv jelzése a sávszám alatt
                p.setPen(QColor('#7fd3d8')); p.setFont(QFont('Segoe UI', 6, QFont.Bold))
                p.drawText(QRectF(5, y + (min(bh, 60) if t.lanes() else bh) / 2 + 6, 26, 10), Qt.AlignLeft | Qt.AlignVCenter, 'ST')
            if t.lanes():                                   # alsávok ki/be
                r = self.lane_toggle_rect(ti)
                p.setBrush(QColor('#3a414c')); p.setPen(QColor('#555f6c')); p.drawRect(r)
                p.setPen(C_TAKE_ON); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
                p.drawText(r, Qt.AlignCenter, ('▾' if t.lanes_open else '▸') + str(len(t.lanes())))
            for k, lane in enumerate(self.shown_lanes(ti)):
                lh = self.lane_h(ti)
                ly = y + bh + k * lh
                p.fillRect(QRectF(0, ly, HEAD_W - 1, lh), QColor('#22272f'))
                p.setPen(QColor('#1a1e24')); p.drawLine(QLineF(0, ly, HEAD_W, ly))
                on = any(q.lane == lane and not q.off for q in t.parts)
                allon = on and all(not q.off for q in t.parts if q.lane == lane)
                p.setPen(QPen(C_TAKE_ON, 1.5)); p.setBrush(C_TAKE_ON if allon else (QColor('#7a5a10') if on else QColor('#22272f')))
                p.drawEllipse(QPointF(18, ly + min(lh, 60) / 2), 5, 5)
                p.setPen(C_HEAD_TXT if on else QColor('#7d8794')); p.setFont(QFont('Segoe UI', 8))
                p.drawText(QRectF(30, ly, HEAD_W - 34, min(lh, 60)), Qt.AlignVCenter, T('%d. felvétel') % (lane + 1))
            rec_lab = 'R' if t.rec_in is None else ('R%d/%d' % (t.rec_in + 1, t.rec_in + 2) if t.stereo else 'R%d' % (t.rec_in + 1))
            for i, (lab, on, col) in enumerate((('M', t.mute, QColor('#e05555')), ('S', t.solo, QColor('#e0c040')),
                                                 (rec_lab, t.armed, QColor('#ff3030')),
                                                 (pan_text(t.pan), abs(t.pan) > 0.005, QColor('#5aa0e0')))):
                r = self.head_btn(ti, i)
                p.setBrush(col if on else QColor('#3a414c')); p.setPen(QColor('#555f6c'))
                p.drawRect(r)
                p.setPen(QColor('#111') if on else QColor('#b8c2ce'))
                p.setFont(QFont('Segoe UI', 6 if len(lab) > 4 else 7, QFont.Bold))
                p.drawText(r, Qt.AlignCenter, lab)
            if t.inactive:
                p.fillRect(QRectF(0, y, HEAD_W, th), QColor(24, 27, 32, 165))
        p.setClipping(False)
        p.setPen(QColor('#101317')); p.drawLine(HEAD_W - 1, 0, HEAD_W - 1, H)

    def head_btn(self, ti, i):
        y = self.y_of(ti) + (min(self.base_h(ti), 60) - 18) / 2
        x = (30, 52, 74, 106)[i]
        return QRectF(x, y, (20, 20, 30, 38)[i], 18)

    # ---------- egér
    def mousePressEvent(self, e):
        self.setFocus()
        x, y = e.position().x(), e.position().y()
        pr = self.pr
        if x < HEAD_W and e.button() == Qt.LeftButton:
            et = self.edge_at(y)
            if et is not None:
                self.drag = {'tool': 'resize', 'ti': et, 'y': y, 'h0': self.base_h(et), 'x': x, 'moved': False, 'part': None}
                return
        if y < RULER_H and x >= HEAD_W:
            s = self.snap(self.s_of(x))
            if e.modifiers() & Qt.ShiftModifier and e.button() == Qt.LeftButton:
                self.win.locate(s)
            elif e.button() == Qt.LeftButton:
                pr.loc_l = s
            elif e.button() == Qt.RightButton:
                pr.loc_r = s
            self.win.refresh(); return
        tool0 = self.win.tool_l if e.button() == Qt.LeftButton else None
        if tool0 in ('move', 'copy', 'trim', 'fadein', 'fadeout', 'volume') and not e.modifiers() & Qt.AltModifier:
            fh = self.fade_handle(x, y)
            if fh is not None:
                self.cur_track = fh[0]
                self.start_handle_drag(fh[0], fh[1], fh[2], x, y); return
        if tool0 in ('move', 'copy', 'trim') and not e.modifiers() & Qt.AltModifier:
            pe = self.part_edge(x, y)
            if pe is not None:
                self.cur_track = pe[0]
                self.start_edge_trim(pe[0], pe[1], pe[2], x, y); return
        lh = self.lane_hit(x, y)
        if lh is not None:
            ti, lane, part, dot = lh
            if tool0 == 'trim' and part is not None and x >= HEAD_W:
                self.start_edge_trim(ti, part, 'start' if self.s_of(x) < part.pos + part.length / 2 else 'end', x, y); return
            self.cur_track = ti
            if e.button() == Qt.RightButton:
                self.win.take_menu(ti, lane, part, e.globalPosition().toPoint()); return
            if e.button() == Qt.LeftButton:
                if x < HEAD_W:
                    self.win.activate_take(ti, lane=lane)
                elif part is not None and tool0 in ('move', 'copy') and not e.modifiers() & Qt.AltModifier:
                    # húzás: a felvétel vízszintes mozgatása (Ctrl: csak ez a darab); kattintás: aktiválás
                    import copy
                    t = pr.tracks[ti]
                    ids = {part.id} if e.modifiers() & Qt.ControlModifier else {q.id for q in t.parts if q.lane == part.lane}
                    pr.checkpoint()
                    self.drag = {'tool': 'lanemove', 'ti': ti, 'pid': part.id, 'ids': ids, 'x': x, 'y': y, 's': self.s_of(x),
                                 'pos0': part.pos, 'minpos': min(q.pos for q in t.parts if q.id in ids),
                                 'snap': copy.deepcopy(t.parts), 'moved': False, 'part': part}
                elif part is not None:
                    self.win.activate_take(ti, part=part, listen=bool(e.modifiers() & Qt.AltModifier))
            return
        if x < HEAD_W:
            ti = self.track_at(y)
            if ti is None:
                return
            t = pr.tracks[ti]
            self.cur_track = ti
            if t.lanes() and self.lane_toggle_rect(ti).contains(e.position()) and e.button() == Qt.LeftButton:
                t.lanes_open = not t.lanes_open
                self.win.sync_scroll(); self.update(); return
            for i in range(4):
                if self.head_btn(ti, i).contains(e.position()):
                    if i == 0:
                        t.mute = not t.mute
                    elif i == 1:
                        if e.modifiers() & Qt.ControlModifier:
                            t.solo = not t.solo
                        else:
                            on = not t.solo
                            for o in pr.tracks:
                                o.solo = False
                            t.solo = on
                    elif i == 2:
                        if e.button() == Qt.RightButton:
                            self.win.input_menu(ti, e.globalPosition().toPoint()); return
                        self.win.arm(ti, not t.armed); return
                    else:
                        self.win.show_mixer(); return
                    pr.changed(); self.win.refresh(); return
            if e.button() == Qt.RightButton:
                self.win.context_menu(ti, None, None, e.globalPosition().toPoint()); return
            # sáv kijelölése: a sáv összes szegmense
            if e.button() == Qt.LeftButton:
                if not e.modifiers() & Qt.ControlModifier:
                    self.sel.clear()
                self.sel |= {p.id for p in t.parts}
                self.update()
            return
        tool = self.win.tool_l if e.button() == Qt.LeftButton else self.win.tool_r if e.button() == Qt.RightButton else None
        if tool == 'menu' or (e.button() == Qt.RightButton and e.modifiers() & Qt.ControlModifier):
            ti, part = self.part_at(x, y)
            if ti is not None:
                self.cur_track = ti
            if part is not None and part.id not in self.sel:
                self.sel = {part.id}
            self.update()
            self.win.context_menu(ti, part, self.s_of(x), e.globalPosition().toPoint()); return
        if tool is None:
            return
        ti, part = self.part_at(x, y)
        if ti is not None:
            self.cur_track = ti
        s = self.s_of(x)
        mods = e.modifiers()
        self.drag = {'tool': tool, 'x': x, 'y': y, 'ti': ti, 'part': part, 'moved': False, 's': s}
        if tool in ('move', 'copy'):
            if part is None:
                if not mods & Qt.ControlModifier:
                    self.sel.clear()
                self.drag['rect'] = None
            else:
                if mods & Qt.ControlModifier and mods & Qt.ShiftModifier:
                    self.sel |= {q.id for _, q in pr.all_parts() if q.pos >= part.pos and _ == ti}
                elif mods & Qt.ControlModifier:
                    self.sel ^= {part.id}
                elif part.id not in self.sel:
                    self.sel = {part.id}
            self.update()
        elif tool == 'cut' and part is not None:
            at = self.snap(s)
            pr.checkpoint()
            targets = [(tj, q) for tj, q in pr.all_parts() if q.id in self.sel] if part.id in self.sel and len(self.sel) > 1 else [(ti, part)]
            for tj, q in targets:
                r = pr.split(tj, q, at)
                if r and q.id in self.sel:
                    self.sel.add(r.id)
            self.drag = None; self.win.refresh()
        elif tool in ('fadein', 'fadeout') and part is not None:
            pr.checkpoint()
            pr.fade(ti, part, self.snap(s, exclude={part.id}), 'in' if tool == 'fadein' else 'out')
            self.drag = None; self.win.refresh()
        elif tool == 'mute' and part is not None:
            pr.checkpoint(); part.muted = not part.muted
            self.drag = None; self.win.refresh()
        elif tool == 'delete' and part is not None:
            pr.checkpoint(); pr.delete({part.id}); self.sel.discard(part.id)
            self.drag = None; self.win.refresh()
        elif (tool == 'stretch' or (tool == 'trim' and mods & Qt.AltModifier)) and part is not None:
            self.drag['tool'] = 'stretch'
            self.drag['edge'] = 'start' if s < part.pos + part.length / 2 else 'end'
            self.drag['new'] = (part.pos, part.length)
        elif tool == 'trim' and part is not None:
            self.start_edge_trim(ti, part, 'start' if s < part.pos + part.length / 2 else 'end', x, y)
        elif tool == 'volume' and part is not None:
            self.drag['orig'] = (part.g0, part.g1)
            targets = self.with_fades([(tj, q) for tj, q in pr.all_parts() if q.id in self.sel] if part.id in self.sel else [(ti, part)])
            self.drag['targets'] = [(q, q.g0, q.g1) for q in targets]
            pr.checkpoint()
        elif tool == 'zoom':
            self.drag['rect'] = None
        else:
            if part is None:
                self.win.locate(self.snap(s))
            self.drag = None

    def mouseDoubleClickEvent(self, e):
        x, y = e.position().x(), e.position().y()
        lh = self.lane_hit(x, y)
        if lh is not None and lh[2] is not None and e.button() == Qt.LeftButton:
            self.win.activate_take(lh[0], part=lh[2], listen=True); return
        if x < HEAD_W:
            et = self.edge_at(y)
            if et is not None:                       # dupla kattintás a sáv szélén: alapmagasság
                self.pr.tracks[et].h = None
                self.drag = None; self.win.sync_scroll(); self.update(); return
        tool = self.win.tool_l if e.button() == Qt.LeftButton else self.win.tool_r
        if tool == 'zoom':
            self.zoom_prev() if self.zoom_hist else self.zoom_all()

    def mouseMoveEvent(self, e):
        x, y = e.position().x(), e.position().y()
        d = self.drag
        if d and d['tool'] == 'resize':
            nh = int(max(20, min(600, d['h0'] + (y - d['y']))))
            self.pr.tracks[d['ti']].h = nh
            self.win.status_hover(T('%d. sáv magassága: %d pixel (dupla kattintás a szélén: alapméret)') % (d['ti'] + 1, nh))
            self.win.sync_scroll(); self.update(); return
        if not d:
            fh = self.fade_handle(x, y) if self.win.tool_l in ('move', 'copy', 'trim', 'fadein', 'fadeout', 'volume') else None
            if x < HEAD_W and self.edge_at(y) is not None:
                self.setCursor(Qt.SizeVerCursor)
            elif fh is not None:
                self.setCursor(Qt.SizeVerCursor if fh[2] == 'vol' else Qt.SizeHorCursor)
                self.win.status_hover({'in': T('Fade in: húzd jobbra (vissza a szélig: nincs fade)'),
                                       'out': T('Fade out: húzd balra (vissza a szélig: nincs fade)'),
                                       'vol': T('Hangerő: húzd fel / le')}[fh[2]])
                return
            elif self.win.tool_l in ('move', 'copy', 'trim') and self.part_edge(x, y) is not None:
                self.setCursor(Qt.SizeHorCursor)
            else:
                self.setCursor(Qt.ArrowCursor)
            ti, part = self.part_at(x, y)
            if part:
                self.win.status_hover(T('%s   hossz %s   %s') % (part.name, tc(part.length, self.pr.rate)[3:],
                                                               os.path.basename(part.path or '?')))
            return
        if abs(x - d['x']) + abs(y - d['y']) > 3:
            d['moved'] = True
        tool = d['tool']
        pr = self.pr
        if tool in ('move', 'copy') and d['part'] is None and d['moved']:
            d['rect'] = QRectF(QPointF(d['x'], d['y']), QPointF(x, y)).normalized()
            self.update()
        elif tool in ('move', 'copy') and d['part'] is not None and d['moved']:
            ds = int((x - d['x']) * self.spp)
            nti = self.track_at(y)
            dt = (nti - d['ti']) if nti is not None else 0
            sel = [(tj, q) for tj, q in pr.all_parts() if q.id in self.sel]
            # illesztés: a megfogott szegmens eleje vagy vége
            p0 = d['part']
            np0 = p0.pos + ds
            sn = self.snap(np0, exclude=self.sel)
            if sn == np0:
                se = self.snap(np0 + p0.length, exclude=self.sel)
                sn = se - p0.length
            ds = sn - p0.pos
            dt = max(-min(tj for tj, _ in sel), min(dt, len(pr.tracks) - 1 - max(tj for tj, _ in sel)))
            d['ghost'] = [(tj + dt, max(0, q.pos + ds), q.length) for tj, q in sel]
            d['delta'] = (ds, dt)
            self.win.status_hover(T('%s %s   sáv %+d') % (T('Másolás') if tool == 'copy' else T('Mozgatás'),
                                                      ('+' if ds >= 0 else '-') + tc(abs(ds), pr.rate), dt))
            self.update()
        elif tool == 'stretch' and d['part'] is not None:
            p0 = d['part']
            at = self.snap(self.s_of(x), exclude={p0.id})
            if d['edge'] == 'end':
                npos, nlen = p0.pos, max(64, at - p0.pos)
            else:
                npos = min(at, p0.end - 64); nlen = p0.end - npos
            nlen = int(max(p0.length * 0.25, min(p0.length * 4.0, nlen)))       # 25%–400%
            if d['edge'] == 'start':
                npos = p0.end - nlen
            d['new'] = (npos, nlen)
            d['ghost'] = [(d['ti'], npos, nlen)]
            self.win.status_hover(T('Időnyújtás: %.1f%%   új hossz %s   (eredeti %s)') % (
                100.0 * nlen / p0.length, tc(nlen, pr.rate)[3:], tc(p0.length, pr.rate)[3:]))
            self.update()
        elif tool == 'lanemove':
            if not d['moved']:
                return
            import copy
            t = pr.tracks[d['ti']]
            t.parts[:] = copy.deepcopy(d['snap'])
            ds = self.s_of(x) - d['s']
            npos = self.snap(d['pos0'] + ds, exclude=d['ids'])
            delta = max(npos - d['pos0'], -d['minpos'])
            pr.move_take(d['ti'], d['ids'], delta)
            d['delta_s'] = delta
            self.win.status_hover(T('Felvétel mozgatása: %s%s') % ('+' if delta >= 0 else '−', tc(abs(delta), pr.rate)[3:]))
            pr.changed(); self.update()
        elif tool == 'edgetrim':
            import copy
            t = pr.tracks[d['ti']]
            t.parts[:] = copy.deepcopy(d['snap'])                 # mindig az eredetiből számolunk
            p0 = next((q for q in t.parts if q.id == d['pid']), None)
            if p0 is None:
                return
            at = self.snap(self.s_of(x), exclude={p0.id})
            af = audio.get_file(p0.path)
            pr.trim_take(d['ti'], p0, d['edge'], at, af.frames if af else None)
            d['part'] = p0
            self.win.status_hover(T('%s: %s   hossz %s') % (T('Eleje') if d['edge'] == 'start' else T('Vége'),
                                                         tc(p0.pos if d['edge'] == 'start' else p0.end, pr.rate), tc(p0.length, pr.rate)[3:]))
            pr.changed(); self.update()
        elif tool == 'fadedrag':
            import copy
            t = pr.tracks[d['ti']]
            t.parts = copy.deepcopy(d['snap'])
            part = next((q for q in t.parts if q.id == d['pid']), None)
            if part is not None:
                at = self.snap(self.s_of(x), exclude={q.id for q in t.parts})
                if d['kind'] == 'in':
                    L = pr.set_fade_in(d['ti'], part, at)
                else:
                    L = pr.set_fade_out(d['ti'], part, at)
                self.win.status_hover((T('Fade in: %.3f s') if d['kind'] == 'in' else T('Fade out: %.3f s')) % (L / pr.rate)
                                      if L else T('Nincs fade'))
            pr.changed(); self.update()
        elif tool == 'volume' and d.get('targets'):
            db = -(y - d['y']) / 4.0       # 4 pixel = 1 dB
            k = 10 ** (db / 20)
            for q, g0, g1 in d['targets']:
                q.g0, q.g1 = min(g0 * k, 4.0), min(g1 * k, 4.0)
            pr.changed()
            self.win.status_hover(T('Hangerő %+.1f dB') % db)
            self.update()
        elif tool == 'zoom' and d['moved']:
            d['rect'] = QRectF(QPointF(d['x'], RULER_H), QPointF(x, self.height())).normalized()
            self.update()

    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        if d['tool'] == 'resize':
            self.pr.dirty = True; self.win.update_title(); return
        pr = self.pr
        tool = d['tool']
        if tool in ('move', 'copy'):
            if d['part'] is None:
                if d.get('rect'):
                    r = d['rect']
                    for ti, q in pr.all_parts():
                        qr = QRectF(self.x_of(q.pos), self.y_of(ti), (q.length) / self.spp, self.h(ti))
                        if r.intersects(qr):
                            self.sel.add(q.id)
                elif not d['moved']:
                    self.win.locate(self.snap(d['s']))
            elif d.get('delta') and d['moved']:
                ds, dt = d['delta']
                if ds or dt:
                    pr.checkpoint()
                    moved = [(tj, q) for tj, q in pr.all_parts() if q.id in self.sel]
                    new_sel = set()
                    for tj, q in moved:
                        if tool == 'copy':
                            c = q.clone(); c.pos = max(0, q.pos + ds)
                            pr.tracks[tj + dt].parts.append(c); new_sel.add(c.id)
                        else:
                            pr.tracks[tj].parts.remove(q)
                            q.pos = max(0, q.pos + ds)
                            pr.tracks[tj + dt].parts.append(q); new_sel.add(q.id)
                    for t in pr.tracks:
                        t.sort()
                    self.sel = new_sel
            elif not d['moved'] and not (e.modifiers() & Qt.ControlModifier):
                self.win.locate(self.snap(d['s'])) if self.win.click_locates else None
        elif tool == 'zoom' and d.get('rect'):
            r = d['rect']
            if r.width() > 4:
                self.zoom_hist.append((self.spp, self.x0))
                a, b = self.s_of(r.left()), self.s_of(r.right())
                self.spp = max(1.0, (b - a) / max(50, self.width() - HEAD_W))
                self.x0 = max(0, a)
        elif tool == 'lanemove':
            if not d['moved'] or not d.get('delta_s'):
                if pr._undo:
                    pr._undo.pop()
                if not d['moved']:
                    self.win.activate_take(d['ti'], part=next((q for q in pr.tracks[d['ti']].parts if q.id == d['pid']), d['part']))
            pr.changed()
        elif tool in ('trim', 'volume', 'edgetrim', 'fadedrag'):
            if tool in ('edgetrim', 'fadedrag') and not d['moved'] and pr._undo:
                if tool == 'fadedrag':                              # csak kattintás: az eredeti visszaáll
                    import copy
                    pr.tracks[d['ti']].parts = copy.deepcopy(d['snap'])
                pr._undo.pop()                                    # csak kattintás volt: nincs változás
            pr.changed()
        elif tool == 'stretch' and d.get('part') is not None and d['moved']:
            npos, nlen = d['new']
            if nlen != d['part'].length:
                self.win.stretch_part(d['part'].id, d['edge'], npos, nlen)
        self.win.refresh()

    # ---------- fájlok behúzása (a Hangfájlok ablakból vagy az Intézőből)
    def _drop_paths(self, e):
        md = e.mimeData()
        if not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls() if u.toLocalFile().lower().endswith(audio.AUDIO_EXT) or video.is_video(u.toLocalFile()) or textdoc.is_text(u.toLocalFile())]

    def dragEnterEvent(self, e):
        if self._drop_paths(e):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if self._drop_paths(e):
            e.acceptProposedAction()
            ti = self.track_at(e.position().y())
            self.win.status_hover(T('Beszúrás: %s, %s') % ((T('%d. sávra') % (ti + 1)) if ti is not None else T('ÚJ sávra'),
                                  tc(self.snap(self.s_of(e.position().x())), self.pr.rate)))

    def dropEvent(self, e):
        paths = self._drop_paths(e)
        if not paths:
            return
        txts = [p for p in paths if textdoc.is_text(p)]
        if txts:
            e.acceptProposedAction()
            self.win.open_text(txts[0])
            paths = [p for p in paths if not textdoc.is_text(p)]
            if not paths:
                return
        vids = [p for p in paths if video.is_video(p)]
        if vids:
            e.acceptProposedAction()
            self.win.load_video(vids[0], max(0, self.snap(self.s_of(max(e.position().x(), HEAD_W)))))
            paths = [p for p in paths if not video.is_video(p)]
            if not paths:
                return
        x, y = e.position().x(), e.position().y()
        ti = self.track_at(y)
        pos = max(0, self.snap(self.s_of(max(x, HEAD_W))))
        e.acceptProposedAction()
        # meglévő sávra ejtve abba kerül; az üres területre (az utolsó sáv alá) ejtve új sávot nyit
        self.win.insert_files(paths, ti, pos, new_track=ti is None)

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if e.modifiers() & Qt.ControlModifier:
            self.set_zoom(self.spp * (0.8 if dy > 0 else 1.25), anchor=self.s_of(e.position().x()))
        elif e.modifiers() & Qt.ShiftModifier:
            self.x0 = max(0, int(self.x0 - dy * self.spp)); self.win.sync_scroll(); self.update()
        else:
            self.y0 = max(0, min(self.y0 - dy // 2, max(0, self.total_height() - (self.height() - RULER_H))))
            self.win.sync_scroll(); self.update()

    def resizeEvent(self, e):
        self.win.sync_scroll()


# =====================================================================================
class AudioSetupDialog(QDialog):
    """Hangkártya beállítása: meghajtó, puffer, Master kimenetpár, felvételi bemenetek élő szintjelzővel."""

    def __init__(self, win):
        super().__init__(win)
        from PySide6.QtWidgets import QComboBox, QGridLayout
        self.win, self.engine = win, win.engine
        self.setWindowTitle(T('Hangkártya – bemenetek és kimenetek'))
        self.resize(680, 760)
        self.setStyleSheet('QDialog{background:#262b33;color:#dfe5ec;} QLabel{color:#dfe5ec;} QListWidget{background:#1d2127;color:#dfe5ec;}'
                           'QComboBox{background:#323945;color:#dfe5ec;padding:2px 6px;}')
        v = QVBoxLayout(self)
        g = QGridLayout(); v.addLayout(g)
        g.addWidget(QLabel(T('Meghajtó:')), 0, 0)
        self.cb_dev = QComboBox(); g.addWidget(self.cb_dev, 0, 1)
        self.devs = []
        try:
            self.devs = audio.list_devices()
        except Exception as e:
            v.addWidget(QLabel(T('Hiba: %s') % e))
        for i, name in self.devs:
            self.cb_dev.addItem(name, i)
        if self.engine.device is not None:
            k = self.cb_dev.findData(self.engine.device)
            if k >= 0:
                self.cb_dev.setCurrentIndex(k)
        self.info = QLabel(); self.info.setStyleSheet('color:#9aa6b4;'); g.addWidget(self.info, 1, 1)
        g.addWidget(QLabel(T('Puffer:')), 2, 0)
        self.cb_buf = QComboBox(); g.addWidget(self.cb_buf, 2, 1)
        for n in (0, 64, 128, 256, 512, 1024, 2048):
            self.cb_buf.addItem(T('a meghajtó beállítása') if n == 0 else T('%d minta') % n, n)
        self.cb_buf.setCurrentIndex(max(0, self.cb_buf.findData(self.engine.blocksize)))
        g.addWidget(QLabel(T('Master kimenet:')), 3, 0)
        self.cb_master = QComboBox(); g.addWidget(self.cb_master, 3, 1)
        self.b_panel = QPushButton(T('ASIO vezérlőpult…')); self.b_panel.clicked.connect(self.control_panel)
        g.addWidget(self.b_panel, 4, 1, Qt.AlignLeft)
        from PySide6.QtWidgets import QDoubleSpinBox, QLineEdit, QCheckBox as _CB
        st = win.settings
        g.addWidget(QLabel(T('Felvétel formátuma:')), 5, 0)
        self.cb_fmt = QComboBox(); g.addWidget(self.cb_fmt, 5, 1)
        for k, lab in audio.FORMATS:
            self.cb_fmt.addItem(lab + ' WAV', k)
        self.cb_fmt.setCurrentIndex(max(0, self.cb_fmt.findData(win.rec_fmt())))
        g.addWidget(QLabel(T('Előgörgetés:')), 6, 0)
        self.sp_pre = QDoubleSpinBox(); self.sp_pre.setRange(0, 30); self.sp_pre.setSingleStep(0.5); self.sp_pre.setSuffix(' mp')
        self.sp_pre.setValue(win.preroll()); self.sp_pre.setToolTip(T('Auto Punch In esetén ennyivel az L előtt indul a lejátszás'))
        g.addWidget(self.sp_pre, 6, 1, Qt.AlignLeft)
        self.cb_comp = _CB(T('Késleltetés-kompenzáció (a felvétel pontosan a lejátszáshoz igazodik)'))
        self.cb_comp.setChecked(str(st.value('rec_comp', '1')) == '1'); g.addWidget(self.cb_comp, 7, 1)
        g.addWidget(QLabel(T('Felvételi mappa:')), 8, 0)
        fr = QHBoxLayout(); self.ed_dir = QLineEdit(str(st.value('rec_dir', '') or ''))
        self.ed_dir.setPlaceholderText(T('üres = a projekt mellett, <projekt>_Audio mappában'))
        self.ed_dir.setStyleSheet('background:#1d2127;color:#dfe5ec;')
        bdir = QPushButton('…'); bdir.setFixedWidth(30)
        bdir.clicked.connect(lambda: self.ed_dir.setText(QFileDialog.getExistingDirectory(self, T('Felvételi mappa'), self.ed_dir.text()) or self.ed_dir.text()))
        fr.addWidget(self.ed_dir); fr.addWidget(bdir); g.addLayout(fr, 8, 1)
        v.addWidget(QLabel(T('Felvételi bemenetek (pipáld be, amelyiket használod):')))
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        self.b_mon = QPushButton(T('Bemenetek figyelése (alkalmazás és szintjelzés)')); self.b_mon.clicked.connect(self.apply_and_monitor)
        v.addWidget(self.b_mon)
        self.status = QLabel(); self.status.setStyleSheet('color:#ffb000;'); v.addWidget(self.status)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.cb_dev.currentIndexChanged.connect(self.load_device)
        self.load_device()
        self.timer = QTimer(self); self.timer.timeout.connect(self.meters); self.timer.start(60)

    def dev(self):
        return self.cb_dev.currentData()

    def load_device(self):
        dev = self.dev()
        self.lst.clear(); self.cb_master.clear()
        if dev is None:
            return
        try:
            info = audio.device_info(dev)
            ins, outs = audio.channel_names(dev)
        except Exception as e:
            self.info.setText(T('Hiba: %s') % e); return
        pr = self.win.project
        self.info.setText(T('%s — %d bemenet, %d kimenet, alap %d Hz%s') % (
            info['api'], info['ins'], info['outs'], info['rate'],
            (T('   (a projekt %d Hz – az ASIO átállítja)') % pr.rate) if int(info['rate']) != pr.rate else ''))
        self.b_panel.setEnabled(info['api'] == 'ASIO')
        for k in range(0, len(outs) - 1, 2):
            self.cb_master.addItem('%s  +  %s' % (outs[k], outs[k + 1]), (k, k + 1))
        same = dev == self.engine.device
        mo = tuple(self.engine.mixer.master_out) if same else (0, 1)
        for k in range(self.cb_master.count()):
            if tuple(self.cb_master.itemData(k)) == mo:
                self.cb_master.setCurrentIndex(k)
        from PySide6.QtWidgets import QListWidgetItem
        for i, n in enumerate(ins):
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if (same and i in self.engine.inputs) else Qt.Unchecked)
            it.setData(Qt.UserRole, i)
            self.lst.addItem(it)

    def chosen_inputs(self):
        return [self.lst.item(k).data(Qt.UserRole) for k in range(self.lst.count())
                if self.lst.item(k).checkState() == Qt.Checked]

    def apply(self):
        e = self.engine
        was = e.playing
        e.stop(); e.close()
        e.device = self.dev()
        e.blocksize = self.cb_buf.currentData() or 0
        if self.cb_master.currentData() is not None:
            e.mixer.master_out = tuple(self.cb_master.currentData())
        e.inputs = self.chosen_inputs()
        st = self.win.settings
        st.setValue('rec_fmt', self.cb_fmt.currentData())
        self.win.project.rec_fmt = self.cb_fmt.currentData()
        st.setValue('preroll', self.sp_pre.value())
        st.setValue('rec_comp', '1' if self.cb_comp.isChecked() else '0')
        st.setValue('rec_dir', self.ed_dir.text().strip())
        self.win.save_audio_settings()
        if was:
            self.win.play()

    def apply_and_monitor(self):
        self.apply()
        try:
            self.engine.open()
            self.status.setText(T('Fut: %d bemenet, kimenetek: %s') % (len(self.engine.in_cols),
                                ', '.join(str(c + 1) for c in self.engine.out_cols)))
        except Exception as ex:
            self.status.setText(T('Nem indítható: %s') % ex)

    def meters(self):
        lv = getattr(self.win, 'in_now', {})
        for k in range(self.lst.count()):
            it = self.lst.item(k)
            ch = it.data(Qt.UserRole)
            v = lv.get(ch)
            base = it.text().split('   ')[0]
            if v is None or self.engine.stream is None:
                it.setText(base); continue
            db = db_of(v)
            bars = int(max(0, min(30, (db + 60) / 2)))
            it.setText('%s   %s %s' % (base, '█' * bars + '·' * (30 - bars), ('%5.1f dB' % db) if v > 0 else ''))

    def control_panel(self):
        try:
            import ctypes, sounddevice as sd
            lib = ctypes.CDLL(sd._libname)
            f = lib.PaAsio_ShowControlPanel
            f.argtypes = [ctypes.c_int, ctypes.c_void_p]; f.restype = ctypes.c_int
            self.engine.close()
            r = f(self.dev(), int(self.winId()))
            if r != 0:
                self.status.setText(T('A vezérlőpult nem nyitható meg (hibakód %d).') % r)
        except Exception as ex:
            self.status.setText(T('A vezérlőpult nem nyitható meg: %s') % ex)

    def accept(self):
        self.apply()
        super().accept()


# =====================================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = hkpaths.settings()
        self.project = Project()
        self.engine = audio.Engine(self.project)
        self.load_audio_settings()
        self.tool_l, self.tool_r = 'move', 'menu'
        self.auto_in = False
        self.auto_out = False
        self.ruler_mode = str(self.settings.value('ruler_mode', 'time'))
        if self.ruler_mode not in ('time', 'bars', 'both'):
            self.ruler_mode = 'time'
        self.grid = str(self.settings.value('grid', '1/4'))
        self.snap_on = True
        self.follow = True
        self.click_locates = True
        self.numbuf = ''
        self.peak_thread = None

        self.resize(1500, 900)
        central = QWidget(); self.setCentralWidget(central)
        v = QVBoxLayout(central); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        top = QWidget(); top.setStyleSheet('background:#262b33;')
        tv = QVBoxLayout(top); tv.setContentsMargins(6, 4, 6, 4); tv.setSpacing(4)
        h = QHBoxLayout(); h.setSpacing(4); tv.addLayout(h)
        self.tool_buttons = []
        for tid, lab, key, tip in TOOLS:
            b = ToolButton(self, tid, lab, T('%s%s\nBal kattintás: bal egérgomb, jobb kattintás: jobb egérgomb')
                           % (tip, ('  (Ctrl+%s)' % key) if key else ''))
            self.tool_buttons.append(b); h.addWidget(b)
        h.addStretch(1)
        self.fmt_box = FormatBox(self)
        h.addWidget(self.fmt_box)
        self.d_l = Display(T('BAL LOKÁTOR (L)'), C_LOCL); self.d_l.clicked.connect(lambda: self.enter_time('L'))
        self.d_cur = Display(T('AKTUÁLIS POZÍCIÓ'), C_LCD, big=True); self.d_cur.clicked.connect(lambda: self.enter_time('C'))
        self.d_r = Display(T('JOBB LOKÁTOR (R)'), C_LOCR); self.d_r.clicked.connect(lambda: self.enter_time('R'))
        for w in (self.d_l, self.d_cur, self.d_r):
            h.addWidget(w)
        tb = QWidget(); th = QHBoxLayout(tb); th.setContentsMargins(0, 0, 0, 0); th.setSpacing(3)
        for txt, cb, tip in (('|◀', self.go_begin, T('Elejére (Home)')), ('◀◀', lambda: self.nudge(-1), T('Vissza (←)')),
                             ('■', self.stop, T('Stop (↓ / szóköz)')), ('▶', self.play, T('Lejátszás (↑ / szóköz)')),
                             ('▶▶', lambda: self.nudge(1), T('Előre (→)')), ('▶|', self.go_end, T('Végére (End)'))):
            th.addWidget(Button(txt, cb, tip))
        self.b_rec = Button('● Rec', self.record, T('Felvétel (Num +)'))
        self.b_rec.setStyleSheet('QPushButton{color:#ff5050;font-weight:bold;} QPushButton:checked{background:#d02020;color:#fff;}')
        self.b_rec.setCheckable(True)
        th.addWidget(self.b_rec)
        self.b_in = Button('Auto In', self.toggle_auto_in, T('Auto Punch In az L lokátornál (Ctrl+Alt+I)')); self.b_in.setCheckable(True)
        self.b_out = Button('Auto Out', self.toggle_auto_out, T('Auto Punch Out az R lokátornál (Ctrl+Alt+O)')); self.b_out.setCheckable(True)
        for b in (self.b_in, self.b_out):
            b.setStyleSheet('QPushButton{color:#e3e8ee;} QPushButton:checked{background:#ff9a3d;color:#000;font-weight:bold;}')
        th.addWidget(self.b_in); th.addWidget(self.b_out)
        self.b_loop = Button('Loop', self.toggle_loop, T('Ismétlés L–R között (Y)')); self.b_loop.setCheckable(True)
        th.addWidget(self.b_loop)
        self.b_tb = Button('TB', lambda: self.toggle_talkback(), T('Talkback: a mikrofonod a színész fejhallgatójába, ha áll a felvétel.\n'
                                                                   'Jobb klikk: beállítás. Nyomva tartott Num , (tizedesjel): push-to-talk.'))
        self.b_tb.setCheckable(True)
        self.b_tb.setContextMenuPolicy(Qt.CustomContextMenu)
        self.b_tb.customContextMenuRequested.connect(lambda _p: self.talkback_dialog())
        self.b_tb.setStyleSheet('QPushButton{color:#e3e8ee;} QPushButton:checked{background:#2f7d4a;color:#fff;font-weight:bold;}')
        th.addWidget(self.b_tb)
        self.b_tb.setChecked(self.engine.tb_enabled)
        QApplication.instance().installEventFilter(self)          # Num , nyomva tartva: push-to-talk
        if self.engine.tb_enabled:
            QTimer.singleShot(800, lambda: self.toggle_talkback(True))
        v.addWidget(top)

        mid = QWidget(); g = QHBoxLayout(mid); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(0)
        self.view = ArrangeView(self)
        self.vbar = QScrollBar(Qt.Vertical); self.vbar.valueChanged.connect(self.on_vscroll); self.vbar.setFocusPolicy(Qt.NoFocus)
        self.in_panel = InputPanel(self)
        col = QWidget(); cv = QVBoxLayout(col); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        self.video_lane = video.VideoLane(self)
        cv.addWidget(self.video_lane); cv.addWidget(self.view, 1)
        g.addWidget(self.in_panel); g.addWidget(col, 1); g.addWidget(self.vbar)
        v.addWidget(mid, 1)
        self.hbar = QScrollBar(Qt.Horizontal); self.hbar.valueChanged.connect(self.on_hscroll); self.hbar.setFocusPolicy(Qt.NoFocus)
        v.addWidget(self.hbar)
        bottom = QWidget(); bottom.setStyleSheet('background:#262b33;')
        bh = QHBoxLayout(bottom); bh.setContentsMargins(6, 4, 6, 4); bh.setSpacing(4)
        bh.addStretch(1); bh.addWidget(tb); bh.addStretch(1)
        from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox
        css = 'QComboBox,QDoubleSpinBox,QSpinBox{background:#323945;color:#e3e8ee;border:1px solid #4b5562;padding:2px 4px;}'
        lab = lambda t: (lambda l: (l.setStyleSheet('color:#9aa6b4;'), l)[1])(QLabel(t))
        bh.addWidget(lab(T('Vonalzó:')))
        self.cb_ruler = QComboBox(); self.cb_ruler.setStyleSheet(css); self.cb_ruler.setFocusPolicy(Qt.ClickFocus)
        for k, t in (('time', T('Idő')), ('bars', T('Ütem')), ('both', T('Idő + ütem'))):
            self.cb_ruler.addItem(t, k)
        self.cb_ruler.setCurrentIndex(self.cb_ruler.findData(self.ruler_mode))
        self.cb_ruler.currentIndexChanged.connect(lambda i: self.set_ruler(self.cb_ruler.itemData(i)))
        self.cb_ruler.setToolTip(T('Vonalzó: idő, ütem vagy mindkettő (B váltja)'))
        bh.addWidget(self.cb_ruler)
        bh.addWidget(lab(T('Tempó:')))
        self.sp_tempo = QDoubleSpinBox(); self.sp_tempo.setRange(20, 400); self.sp_tempo.setDecimals(2); self.sp_tempo.setSuffix(' BPM')
        self.sp_tempo.setStyleSheet(css); self.sp_tempo.setFocusPolicy(Qt.ClickFocus); self.sp_tempo.setKeyboardTracking(False)
        self.sp_tempo.valueChanged.connect(self.set_tempo)
        bh.addWidget(self.sp_tempo)
        bh.addWidget(lab(T('Ütem:')))
        self.sp_num = QSpinBox(); self.sp_num.setRange(1, 32); self.sp_num.setStyleSheet(css); self.sp_num.setFocusPolicy(Qt.ClickFocus)
        self.cb_den = QComboBox(); self.cb_den.setStyleSheet(css); self.cb_den.setFocusPolicy(Qt.ClickFocus)
        for d in (2, 4, 8, 16):
            self.cb_den.addItem('/%d' % d, d)
        self.sp_num.valueChanged.connect(self.set_meter); self.cb_den.currentIndexChanged.connect(self.set_meter)
        bh.addWidget(self.sp_num); bh.addWidget(self.cb_den)
        bh.addWidget(lab(T('Rács:')))
        self.cb_grid = QComboBox(); self.cb_grid.setStyleSheet(css); self.cb_grid.setFocusPolicy(Qt.ClickFocus)
        for k, t in (('off', T('ki')), ('bar', T('ütem')), ('1/2', '1/2'), ('1/4', '1/4'), ('1/8', '1/8'), ('1/16', '1/16'), ('1/32', '1/32')):
            self.cb_grid.addItem(t, k)
        self.cb_grid.setCurrentIndex(max(0, self.cb_grid.findData(self.grid)))
        self.cb_grid.currentIndexChanged.connect(self.set_grid)
        self.cb_grid.setToolTip(T('Illesztés a rácshoz ütem alapú vonalzónál (az Illesztés (H) bekapcsolásával együtt)'))
        bh.addWidget(self.cb_grid)
        self.music_widgets = (self.sp_tempo, self.sp_num, self.cb_den, self.cb_grid)
        v.addWidget(bottom)
        self.status = QLabel(); self.status.setStyleSheet('background:#15181d;color:#aab4c0;padding:3px 8px;')
        self.status_r = QLabel(); self.status_r.setStyleSheet('background:#15181d;color:#7fd3ff;padding:3px 8px;')
        sb = QWidget(); sh = QHBoxLayout(sb); sh.setContentsMargins(0, 0, 0, 0); sh.setSpacing(0)
        sh.addWidget(self.status, 1); sh.addWidget(self.status_r)
        v.addWidget(sb)
        self.pool = FilePool(self)
        self.addDockWidget(Qt.RightDockWidgetArea, self.pool)
        self.pool.setVisible(str(self.settings.value('pool_visible', '1')) == '1')
        self.pool.visibilityChanged.connect(self._pool_vis)
        self.build_menu()
        self.setStyleSheet('QMainWindow{background:#1d2127;} QPushButton{background:#323945;color:#e3e8ee;border:1px solid #4b5562;'
                           'border-radius:3px;padding:2px 8px;} QPushButton:checked{background:#4aa3ff;color:#000;}'
                           'QMenuBar{background:#262b33;color:#dfe5ec;} QMenuBar::item:selected{background:#3a4350;}'
                           'QMenu{background:#2b313b;color:#dfe5ec;} QMenu::item:selected{background:#3d6683;}'
                           'QDockWidget{color:#dfe5ec;} QDockWidget::title{background:#2b313b;padding:4px;}'
                           'QMainWindow::separator{background:#3a4350;width:6px;} QMainWindow::separator:hover{background:#4aa3ff;}')
        geo, st = self.settings.value('win_geometry'), self.settings.value('win_state')
        try:
            if geo is not None:
                self.restoreGeometry(geo)
            if st is not None:
                self.restoreState(st)
        except Exception:
            pass
        self.video = video.VideoManager(self)
        self.textwin = None
        self.loudwin = None
        self.noteswin = None
        self._follow_last = None
        self.engine.mixer.xfade_ms = self.xfade_ms()
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.autosave_timer = QTimer(self); self.autosave_timer.timeout.connect(self.autosave); self.autosave_timer.start(120000)
        self.update_title(); self.refresh()
        self.view.setFocus()

    # ---------- menü
    def build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu(T('&Fájl'))
        for txt, key, cb in ((T('Új projekt…'), '', self.new_project),
                             (T('ARR / SoundPicture-projekt megnyitása…'), 'Ctrl+O', self.open_dialog),
                             (T('Importálás: AAF, DAWproject, Pro Tools…'), '', self.import_aaf_dialog),
                             (T('DAT-mentés megnyitása (felvett WAV)…'), '', self.open_dat_dialog),
                             (T('Videó importálása…'), '', self.import_video),
                             (T('Szöveg megnyitása (PDF, TXT, DOC, DOCX)…'), '', lambda: self.open_text()),
                             (T('ARR mentése (Soundscape 7.2)'), 'Ctrl+S', self.save_arr),
                             (T('ARR mentése másként…'), '', self.save_arr_as),
                             (None, None, None),
                             (T('Keverő mentése (SoundPicture .hkp)'), 'Ctrl+Q', self.save),
                             (T('SoundPicture-projekt mentése másként…'), '', self.save_as),
                             (None, None, None),
                             (T('AAF export (Nuendo / Pro Tools)…'), '', self.export_aaf),
                             (T('DAWproject export (Cubase 14+, Studio One, Bitwig)…'), '', self.export_dawproject),
                             (T('Keverés exportálása (WAV / MP3)…'), 'Ctrl+Shift+E', lambda: self.export_dialog('project')),
                             (T('Fejezetek exportálása…'), '', lambda: self.export_dialog('chapters')),
                             (None, None, None),
                             (T('Kilépés'), 'Alt+X', self.close)):
            if txt is None:
                m.addSeparator(); continue
            a = QAction(txt, self); a.triggered.connect(cb)
            if key:
                a.setShortcut(QKeySequence(key)); a.setShortcutContext(Qt.ApplicationShortcut)
            m.addAction(a)
        m = mb.addMenu(T('&Szerkesztés'))
        for txt, cb in ((T('Visszavonás  (Ctrl+Z)'), self.undo), (T('Újra  (Ctrl+Y)'), self.redo),
                        (T('Kijelölt szegmensek törlése  (Del)'), self.delete_selected),
                        (T('Vágás az aktuális pozíciónál  (Shift+F)'), self.cut_at_loc),
                        (T('L–R törlése, rés zárása  (Shift+D)'), self.cut_del),
                        (T('L–R szünet beszúrása  (Shift+I)'), self.cut_ins),
                        (T('Ragasztás  (Ctrl+G)'), self.glue)):
            a = QAction(txt, self); a.triggered.connect(cb); m.addAction(a)
        m = mb.addMenu(T('&Nézet'))
        for txt, cb in ((T('Keverő – keskeny  (Q)'), lambda: self.show_mixer(64)), (T('Keverő – széles  (X)'), lambda: self.show_mixer(92)),
                        (T('Hangfájlok ablak  (F)'), self.toggle_pool),
                        (T('Videóablak  (V)'), lambda: self.video.toggle_window()),
                        (T('Szövegablak  (T)'), lambda: self.toggle_text()),
                        (T('Hangerőmérő (LUFS)  (K)'), self.show_loudness),
                        (T('Jelölők és fejezetek  (Shift+N)'), self.show_notes),
                        (T('Vonalzó: idő / ütem / mindkettő  (B)'), self.cycle_ruler)):
            a = QAction(txt, self); a.triggered.connect(cb); m.addAction(a)
        a = QAction(T('A szöveg követi a lejátszást'), self, checkable=True)
        a.setChecked(str(self.settings.value('text_follow', '1')) == '1')
        a.toggled.connect(lambda on: self.settings.setValue('text_follow', '1' if on else '0'))
        m.addAction(a)
        m = mb.addMenu(T('&Eszközök'))
        for txt, cb in ((T('Punch and roll – javítás felolvasás közben  (P, Num −)'), self.punch_roll),
                        (T('Javítandó-jelölő ide  (N)'), lambda: self.add_note()),
                        (None, None),
                        (T('Hosszú szünetek keresése / rövidítése…'), self.pause_dialog),
                        (T('Szájzaj és levegővételek…'), lambda: tools.MouthDialog(self).exec()),
                        (T('Zajkapu (NoiseGate) – a szünetek halkítása…  (Ctrl+Shift+G)'), self.gate_dialog),
                        (T('Hangszín-referencia: a kijelölt szegmens(ek)'), lambda: tools.set_match_ref(self)),
                        (T('Hangszín és hangerő illesztése a referenciához (kijelölt szegmensek)…'), self.match_dialog),
                        (T('Sáv bounce-olása pluginekkel (aktuális sáv)…'), lambda: self.bounce_track(self.view.cur_track)),
                        (T('Kijelölt szegmensek bounce-olása egy szegmensbe'), lambda: tools.bounce_selection(self)),
                        (T('Szobahang: a kijelölt szegmens'), self.set_room_tone_sel),
                        (T('Szobahang: L–R az aktuális sávon'), self.set_room_tone_lr),
                        (T('Hézagok kitöltése szobahanggal (aktuális sáv, L–R vagy egész)'), self.fill_room_tone),
                        (None, None),
                        (T('Gépi felolvasás (magyar hang)…'), self.tts_dialog),
                        (None, None),
                        (T('Talkback beállítása…'), self.talkback_dialog),
                        (T('Beszédfelismerés és szövegösszevetés…'), self.speech_dialog),
                        (T('Szövegkiemelések törlése'), self.clear_text_marks)):
            if txt is None:
                m.addSeparator(); continue
            a = QAction(txt, self); a.triggered.connect(cb); m.addAction(a)
        m = mb.addMenu(T('&Beállítások'))
        a = QAction(T('Hangkártya – bemenetek, kimenetek…'), self); a.triggered.connect(self.choose_device); m.addAction(a)
        a = QAction(T('Fő hangerő…'), self); a.triggered.connect(self.set_master); m.addAction(a)
        a = QAction(T('VST3 plugin mappák…'), self); a.triggered.connect(self.set_vst3_dirs); m.addAction(a)
        xm = m.addMenu(T('Mini-áttűnés a vágásoknál'))
        grp = QActionGroup(self)
        for v in (0, 2, 3, 5, 10, 20):
            a = QAction(T('ki') if v == 0 else '%d ms' % v, self, checkable=True); a.setChecked(abs(self.xfade_ms() - v) < 0.01)
            a.triggered.connect(lambda _c=False, v=v: self.set_xfade(v)); grp.addAction(a); xm.addAction(a)
        a = QAction(T('Punch and roll: visszalépés…'), self); a.triggered.connect(self.set_punch_back); m.addAction(a)
        m.addSeparator()
        lm = m.addMenu('Nyelv / Language')
        grp = QActionGroup(self)
        for code, label in (('hu', 'Magyar'), ('en', 'English')):
            a = QAction(label, self, checkable=True); a.setChecked(i18n.LANG == code)
            a.triggered.connect(lambda _c=False, code=code: self.set_language(code))
            grp.addAction(a); lm.addAction(a)
        m = mb.addMenu(T('&Súgó'))
        a = QAction(T('Billentyűk'), self); a.triggered.connect(self.show_keys); m.addAction(a)
        a = QAction(T('A SoundPicture-ről…'), self); a.triggered.connect(self.show_about); m.addAction(a)

    def show_about(self):
        QMessageBox.about(self, T('A SoundPicture-ről'), T(
            '<b>SoundPicture %s</b><br><br>'
            'HD-rekorder és szerkesztő a Soundscape munkamenetével, dedikált hardver nélkül, bármilyen ASIO-hangkártyával.<br>'
            'Megnyitja és menti a Soundscape 7.2 .ARR projekteket, olvassa a régebbi projekteket és a DAT-mentéseket, '
            'AAF-et és DAWprojectet ír és olvas.<br><br>'
            'Szabad szoftver: a GNU General Public License 3. változata (GPLv3) szerint terjeszthető és módosítható. '
            'GARANCIA NÉLKÜL. Részletek: LICENSE.txt.<br><br>'
            'A SoundPicture független program: nem az SSL (Solid State Logic) terméke, és semmilyen kapcsolatban nem áll vele. '
            'A „Soundscape” és az „SSL” a jogtulajdonosaik védjegyei.<br><br>'
            'A program mesterséges intelligencia (Claude, Anthropic) segítségével készült.') % VERSION)

    def set_language(self, code):
        if code == i18n.LANG:
            return
        self.settings.setValue('lang', code)
        self.settings.sync()
        msg = ('A nyelv a SoundPicture újraindítása után vált angolra.\nThe language changes to English after restarting SoundPicture.\n\nÚjraindítod most? / Restart now?'
               if code == 'en' else
               'The language changes to Hungarian after restarting SoundPicture.\nA nyelv a SoundPicture újraindítása után vált magyarra.\n\nRestart now? / Újraindítod most?')
        if QMessageBox.question(self, 'SoundPicture', msg) != QMessageBox.Yes:
            return
        pr = self.project
        reopen = next((p for p in (getattr(pr, 'path', None), getattr(pr, 'arr_target', None)) if p and os.path.isfile(p)), None)
        if self.close():
            QProcess.startDetached(*hkpaths.restart_args([reopen] if reopen else []))
            QApplication.instance().quit()

    # ---------- állapot
    def update_title(self):
        n = os.path.basename(self.project.path or self.project.source or T('Új projekt'))
        self.setWindowTitle('%s %s — %s%s' % (APP, VERSION, n, ' *' if self.project.dirty else ''))

    def status_hover(self, t):
        self.status.setText(t)

    def refresh(self):
        pr = self.project
        self.d_cur.set(*self.pos_text(self.engine.pos))
        self.d_l.set(*self.pos_text(pr.loc_l)); self.d_r.set(*self.pos_text(pr.loc_r))
        self.sync_music_widgets()
        self.b_loop.setChecked(self.engine.loop)
        self.b_in.setChecked(self.auto_in); self.b_out.setChecked(self.auto_out)
        self.b_rec.setChecked(self.engine.recorder.active)
        for b in self.tool_buttons:
            b.update()
        self.fmt_box.update()
        self.status_r.setText('  '.join(x for x in (
            (T('● FELVÉTEL') if self.engine.recorder.state == 'rec' else T('● vár (L)') if self.engine.recorder.state == 'wait' else ''),
            T('Élesítve: %s') % ','.join(str(i + 1) for i, t in enumerate(pr.tracks) if t.armed) if any(t.armed for t in pr.tracks) else '',
            '%s %s' % (dict(audio.FORMATS)[self.rec_fmt()], ''),
            T('Bal: %s') % TOOL_NAMES[self.tool_l], T('Jobb: %s') % TOOL_NAMES[self.tool_r],
            T('Illesztés: %s (H)') % (T('BE') if self.snap_on else T('KI')), T('Követés: %s (J)') % (T('BE') if self.follow else T('KI')),
            '%d Hz' % pr.rate, (T('Szám: ') + self.numbuf) if self.numbuf else '') if x))
        self.update_title()
        self.in_panel.update_visibility()
        self.sync_scroll()
        self.view.update()

    def sync_scroll(self):
        v = self.view
        if not hasattr(self, 'hbar'):
            return
        total = max(self.project.length(), self.project.rate * 60) + v.visible_samples()
        self.hbar.blockSignals(True)
        self.hbar.setRange(0, max(0, int((total - v.visible_samples()) / v.spp)))
        self.hbar.setPageStep(max(1, v.width() - HEAD_W))
        self.hbar.setValue(int(v.x0 / v.spp))
        self.hbar.blockSignals(False)
        th = v.total_height()
        self.vbar.blockSignals(True)
        self.vbar.setRange(0, max(0, th - (v.height() - RULER_H)))
        self.vbar.setPageStep(max(1, v.height() - RULER_H))
        self.vbar.setValue(v.y0)
        self.vbar.blockSignals(False)

    def on_hscroll(self, val):
        self.view.x0 = int(val * self.view.spp); self.view.update()

    def on_vscroll(self, val):
        self.view.y0 = val; self.view.update()

    def read_inputs(self):
        """A bemeneti csúcsszintek egyszeri kiolvasása (minden kijelző ebből dolgozik)."""
        e = self.engine
        self.in_now = dict(e.in_levels) if e.stream is not None else {}
        e.in_levels.clear()

    def tick(self):
        e = self.engine
        act = e.tb_active() and e.stream is not None
        if act != getattr(self, '_tb_shown', None):
            self._tb_shown = act
            self.b_tb.setText('TB ●' if act else 'TB')
        if self.video.path:
            self.video.sync()
            if self.engine.playing:
                self.video_lane.update()
        self.read_inputs()
        self.in_panel.tick()
        rc = self.engine.recorder
        if rc.state == 'done':
            self.finish_recording()
        if rc.state == 'rec' and not getattr(self, 'rec_silence_warned', True) and rc.written > 3 * self.project.rate:
            silent = [tk['ti'] + 1 for tk in list(rc.takes) if tk['npk'] and float(np.abs(tk['pk'][:tk['npk']]).max()) == 0.0]
            if silent:
                self.rec_silence_warned = True
                self.status.setText(T(('FIGYELEM: a(z) %s. sáv bemenete teljesen néma! (%s) – Jó bemenet van kiválasztva? '
                                    'S/PDIF-nél az órajel és a mintavétel egyezik a DAT-tal?')) % (
                                        ', '.join(map(str, silent)), getattr(self, 'rec_routing', '')))
                self.status.setStyleSheet('background:#5a1515;color:#ffd0d0;padding:3px 8px;')
                QTimer.singleShot(15000, lambda: self.status.setStyleSheet('background:#15181d;color:#aab4c0;padding:3px 8px;'))
        if rc.error:
            self.status.setText(T('Felvételi hiba: ') + rc.error); rc.error = None
        if self.engine.error:
            self.status.setText(T('Lejátszási hiba: ') + self.engine.error); self.engine.error = None
        if self.engine.playing:
            self.follow_text()
            self.d_cur.set(*self.pos_text(self.engine.pos))
            if self.follow:
                v = self.view
                if self.engine.pos > v.x0 + v.visible_samples() * 0.95 or self.engine.pos < v.x0:
                    v.x0 = max(0, int(self.engine.pos - v.visible_samples() * 0.05)); self.sync_scroll()
            self.view.update()

    # ---------- eszközök
    def set_tool(self, side, tid):
        if side == 'L':
            self.tool_l = tid
        else:
            self.tool_r = tid
        self.refresh()

    # ---------- szállítás (transport)
    def locate(self, s):
        self.engine.pos = max(0, int(s))
        if self.video.path:
            self.video.sync(force=True)
        self.refresh()

    def play(self):
        try:
            self.engine.play()
        except Exception as e:
            QMessageBox.warning(self, APP, T('A hangkártya nem indítható:\n%s\n\nBeállítások → Hangkártya…') % e)
        self.refresh()

    def stop(self):
        self.engine.stop()
        if self.engine.recorder.state != 'idle':
            self.finish_recording()
        self.refresh()

    def toggle_play(self):
        self.stop() if self.engine.playing else self.play()

    def nudge(self, d):
        step = max(self.project.rate // 2, int(self.view.spp * 40))
        self.locate(self.engine.pos + d * step)
        self.view.ensure_visible(self.engine.pos)

    def go_begin(self):
        self.locate(0); self.view.ensure_visible(0)

    def go_end(self):
        self.locate(self.project.length()); self.view.ensure_visible(self.engine.pos)

    def toggle_loop(self):
        self.engine.loop = not self.engine.loop; self.refresh()

    def go_border(self, d, pts=None):
        pts = pts if pts is not None else self.project.borders()
        cur = self.engine.pos
        cand = [p for p in pts if (p > cur if d > 0 else p < cur)]
        if cand:
            self.locate(min(cand) if d > 0 else max(cand)); self.view.ensure_visible(self.engine.pos)

    def snap_points(self):
        pr = self.project
        return sorted(set(pr.borders() + [pr.loc_l, pr.loc_r] + list(pr.markers.values())))

    def enter_time(self, which):
        pr = self.project
        cur = {'L': pr.loc_l, 'R': pr.loc_r, 'C': self.engine.pos}[which]
        bars = self.ruler_mode == 'bars'
        t, ok = QInputDialog.getText(self, APP, T('Ütem|ütés|tick (pl. 12|3|0):') if bars else T('Időkód (óó:pp:mm:kk) vagy ütem|ütés|tick:'),
                                     text=pr.bbt_text(cur) if bars else tc(cur, pr.rate))
        if not ok:
            return
        try:
            if '|' in t:
                q = [int(x) for x in t.split('|') if x.strip() != ''] + [1, 0]
                s = pr.from_bbt(q[0], q[1] if len(q) > 1 else 1, q[2] if len(q) > 2 else 0)
            else:
                s = parse_tc(t, pr.rate)
        except ValueError:
            return
        if which == 'L':
            pr.loc_l = s
        elif which == 'R':
            pr.loc_r = s
        else:
            self.locate(s); self.view.ensure_visible(s)
        self.refresh()

    # ---------- szerkesztés
    def selected(self):
        return [(ti, p) for ti, p in self.project.all_parts() if p.id in self.view.sel]

    def sel_tracks(self):
        s = {ti for ti, _ in self.selected()}
        return s or None

    def undo(self):
        before = [t.inactive for t in self.project.tracks]
        if self.project.undo():
            self._after_history(before)
        self.refresh()

    def redo(self):
        before = [t.inactive for t in self.project.tracks]
        if self.project.redo():
            self._after_history(before)
        self.refresh()

    def _after_history(self, before):
        pr = self.project
        self.view.sel &= {p.id for _, p in pr.all_parts()}
        self.view.cur_track = max(0, min(self.view.cur_track, len(pr.tracks) - 1))
        if [t.inactive for t in pr.tracks] != before:          # sáv jött, ment vagy kapcsolt: a keverő csatornái is
            self.mixer_rebuild()

    def delete_selected(self):
        if self.view.sel:
            self.project.checkpoint(); self.project.delete(self.view.sel); self.view.sel.clear(); self.refresh()

    def cut_at_loc(self):
        pr = self.project
        pr.checkpoint()
        at = self.engine.pos
        if self.view.sel:
            for ti, p in self.selected():
                r = pr.split(ti, p, at)
                if r:
                    self.view.sel.add(r.id)
        else:
            pr.split_all_at(at)
        self.refresh()

    def cut_del(self):
        pr = self.project
        if pr.loc_r <= pr.loc_l:
            self.status.setText(T('Az R lokátor legyen az L után.')); return
        pr.checkpoint(); pr.delete_range(pr.loc_l, pr.loc_r, self.sel_tracks()); self.view.sel.clear(); self.refresh()

    def cut_ins(self):
        pr = self.project
        if pr.loc_r <= pr.loc_l:
            self.status.setText(T('Az R lokátor legyen az L után.')); return
        pr.checkpoint(); pr.insert_space(pr.loc_l, pr.loc_r, self.sel_tracks()); self.refresh()

    def cut_sel(self):
        pr = self.project
        if pr.loc_r <= pr.loc_l:
            return
        pr.checkpoint()
        tr = self.sel_tracks()
        pr.split_all_at(pr.loc_l, tr); pr.split_all_at(pr.loc_r, tr)
        self.view.sel = {p.id for ti, p in pr.all_parts() if (tr is None or ti in tr) and p.pos >= pr.loc_l and p.end <= pr.loc_r}
        self.refresh()

    def move_sel_to_l(self, copy=False):
        sel = self.selected()
        if not sel:
            return
        pr = self.project
        pr.checkpoint()
        d = pr.loc_l - min(p.pos for _, p in sel)
        new = set()
        for ti, p in sel:
            if copy:
                c = p.clone(); c.pos = p.pos + d; pr.tracks[ti].parts.append(c); new.add(c.id)
            else:
                p.pos += d; new.add(p.id)
        for t in pr.tracks:
            t.sort()
        self.view.sel = new; self.refresh()

    def glue(self):
        pr = self.project
        by = {}
        for ti, p in self.selected():
            by.setdefault(ti, []).append(p)
        if not by:
            return
        pr.checkpoint()
        for ti, ps in by.items():
            pr.glue(ti, ps)
        self.view.sel &= {p.id for _, p in pr.all_parts()}
        self.refresh()

    def select(self, pred):
        self.view.sel = {p.id for ti, p in self.project.all_parts() if pred(ti, p)}
        self.refresh()

    def set_master(self):
        import math
        db = 20 * math.log10(max(self.project.master, 1e-6))
        v, ok = QInputDialog.getDouble(self, APP, T('Fő hangerő (dB):'), db, -60, 12, 1)
        if ok:
            self.project.master = 10 ** (v / 20); self.project.changed(); self.refresh()

    # ---------- markerek (szám + Insert / ↓ / ↑ / Enter)
    def marker_key(self, key):
        pr = self.project
        n = int(self.numbuf) if self.numbuf else None
        self.numbuf = ''
        if key == 'insert':
            if n is None:
                n = 1
                while n in pr.markers:
                    n += 1
            pr.markers[n] = self.engine.pos
            self._anchor_marker(n)
            pr.changed(); self.notes_refresh()
        elif key in ('down', 'up') and n in pr.markers:
            self.locate(pr.markers[n]); self.view.ensure_visible(self.engine.pos)
            self._sync_text(pr.marker_anchor.get(n))
            if key == 'up':
                self.play()
            return True
        elif key == 'enter' and n is not None:
            pr.markers[n] = self.engine.pos
            self._anchor_marker(n)
            pr.changed(); self.notes_refresh()
        self.refresh()
        return n is not None or key == 'insert'

    # ---------- billentyűzet (Soundscape 7.2 kiosztás)
    def keyPressEvent(self, e):
        if not self.handle_key(e):
            super().keyPressEvent(e)

    def handle_key(self, e):
        k = e.key()
        mods = e.modifiers()
        ctrl, shift, alt = bool(mods & Qt.ControlModifier), bool(mods & Qt.ShiftModifier), bool(mods & Qt.AltModifier)
        pr, v = self.project, self.view
        K = Qt.Key
        # számjegyek a marker-műveletekhez
        if not (ctrl or alt or shift) and K.Key_0 <= k <= K.Key_9 and not (mods & Qt.KeypadModifier and k == K.Key_Plus):
            self.numbuf += chr(k); self.refresh(); return True
        if k == K.Key_Escape:
            self.numbuf = ''; self.refresh(); return True
        if k == K.Key_Insert:
            self.marker_key('insert'); return True
        if k in (K.Key_Return, K.Key_Enter) and self.numbuf:
            self.marker_key('enter'); return True
        if k == K.Key_Down and self.numbuf and not (ctrl or alt or shift):
            self.marker_key('down'); return True
        if k == K.Key_Up and self.numbuf and not (ctrl or alt or shift):
            self.marker_key('up'); return True
        # numerikus billentyűzet: felvétel
        if mods & Qt.KeypadModifier and not (ctrl or alt):
            if k == K.Key_Plus:
                self.record(); return True
            if k == K.Key_Asterisk:
                ti = v.cur_track
                if not pr.tracks:
                    self.status.setText(T('Nincs sáv. Jobb klikk a szerkesztőablakban → Sáv hozzáadása.')); return True
                ti = min(ti, len(pr.tracks) - 1)
                self.arm(ti, not pr.tracks[ti].armed); return True
            if k == K.Key_Minus:
                self.punch_roll(); return True
            if k == K.Key_Slash:
                for t in pr.tracks:
                    t.armed = False
                self.refresh(); return True
        # Ctrl+Alt: görgetés, Auto Punch
        if ctrl and alt and k == K.Key_I:
            self.toggle_auto_in(); return True
        if ctrl and alt and k == K.Key_O:
            self.toggle_auto_out(); return True
        if ctrl and alt:
            vs = v.visible_samples()
            if k == K.Key_Left:
                v.x0 = max(0, int(v.x0 - vs / 4))
            elif k == K.Key_Right:
                v.x0 = int(v.x0 + vs / 4)
            elif k == K.Key_Up:
                v.y0 = max(0, v.y0 - v.th)
            elif k == K.Key_Down:
                v.y0 = v.y0 + v.th
            else:
                return False
            self.sync_scroll(); v.update(); return True
        # Alt: zoom, lokátorra ugrás
        if alt and not ctrl:
            if k == K.Key_Right:
                v.set_zoom(v.spp / 1.5)
            elif k == K.Key_Left:
                v.set_zoom(v.spp * 1.5)
            elif k == K.Key_Up:
                v.zoom_tracks(+8)
            elif k == K.Key_Down:
                v.zoom_tracks(-8)
            elif k == K.Key_L:
                self.locate(pr.loc_l); v.ensure_visible(pr.loc_l)
            elif k == K.Key_R:
                self.locate(pr.loc_r); v.ensure_visible(pr.loc_r)
            elif k == K.Key_X:
                self.close()
            else:
                return False
            return True
        # Ctrl: eszközök és szerkesztés
        if ctrl:
            tools = {K.Key_M: 'move', K.Key_C: 'copy', K.Key_X: 'cut', K.Key_T: 'trim', K.Key_E: 'fadein',
                     K.Key_F: 'fadeout', K.Key_V: 'volume', K.Key_U: 'mute', K.Key_D: 'delete'}
            if not shift and k in tools:
                self.set_tool('L', tools[k]); return True
            if shift and k == K.Key_T:
                self.set_tool('L', 'stretch'); return True
            if k == K.Key_Z:
                self.undo(); return True
            if k == K.Key_Y:
                self.redo(); return True
            if k == K.Key_G and not shift:
                self.glue(); return True
            if k == K.Key_G and shift:
                self.gate_dialog(); return True
            if k == K.Key_Left:
                self.go_border(-1); return True
            if k == K.Key_Right:
                self.go_border(1); return True
            return False
        # Shift: globális műveletek
        if shift:
            if k == K.Key_Left:
                self.go_border(-1, self.snap_points()); return True
            if k == K.Key_Right:
                self.go_border(1, self.snap_points()); return True
            sel = self.selected()
            m = {
                K.Key_I: self.cut_ins, K.Key_D: self.cut_del, K.Key_C: self.cut_sel, K.Key_F: self.cut_at_loc,
                K.Key_Q: lambda: self.move_sel_to_l(False), K.Key_W: lambda: self.move_sel_to_l(True),
                K.Key_A: lambda: self.select(lambda ti, p: True),
                K.Key_U: lambda: self.select(lambda ti, p: False),
                K.Key_X: lambda: self.select(lambda ti, p, s=set(v.sel): p.id not in s),
                K.Key_V: lambda: self.select(lambda ti, p, t={a for a, _ in sel}: ti in t),
                K.Key_M: lambda: self.select(lambda ti, p: p.muted),
                K.Key_S: lambda: self.select(lambda ti, p: p.pos >= pr.loc_l and p.end <= pr.loc_r),
                K.Key_R: lambda: self.select(lambda ti, p: p.pos >= pr.loc_l),
                K.Key_G: lambda: self.select(lambda ti, p, t={a: min(q.pos for b, q in sel if b == a) for a, _ in sel}:
                                             ti in t and p.pos >= t[ti]),
                K.Key_Z: v.zoom_prev,
            }
            if k == K.Key_L and sel:
                pr.loc_l = min(p.pos for _, p in sel); pr.loc_r = max(p.end for _, p in sel); self.refresh(); return True
            if k == K.Key_E and sel:
                pr.loc_l = max(p.end for _, p in sel); self.refresh(); return True
            if k == K.Key_B and sel:
                pr.loc_r = min(p.pos for _, p in sel); self.refresh(); return True
            if k in m:
                m[k](); return True
            return False
        # módosító nélkül
        if k == K.Key_Space:
            self.toggle_play(); return True
        if k == K.Key_Up:
            self.play(); return True
        if k == K.Key_Down:
            self.stop(); return True
        if k == K.Key_Left:
            self.nudge(-1); return True
        if k == K.Key_Right:
            self.nudge(1); return True
        if k == K.Key_Home:
            self.go_begin(); return True
        if k == K.Key_End:
            self.go_end(); return True
        if k == K.Key_L:
            pr.loc_l = self.engine.pos; self.refresh(); return True
        if k == K.Key_R:
            pr.loc_r = self.engine.pos; self.refresh(); return True
        if k == K.Key_Y:
            self.toggle_loop(); return True
        if k == K.Key_C:
            v.ensure_visible(self.engine.pos, center=True); return True
        if k == K.Key_H:
            self.snap_on = not self.snap_on; self.refresh(); return True
        if k == K.Key_J:
            self.follow = not self.follow; self.refresh(); return True
        if k == K.Key_Z:
            v.zoom_all(); return True
        if k == K.Key_F:
            self.toggle_pool(); return True
        if k == K.Key_V:
            self.video.toggle_window(); return True
        if k == K.Key_T:
            self.toggle_text(); return True
        if k == K.Key_P and not (ctrl or alt or shift):
            self.punch_roll(); return True
        if k == K.Key_N and not (ctrl or alt):
            self.show_notes() if shift else self.add_note(); return True
        if k == K.Key_K and not (ctrl or alt or shift):
            self.show_loudness(); return True
        if k == K.Key_F2:
            self.jump_note(-1 if shift else 1); return True
        if k == K.Key_B:
            self.cycle_ruler(); return True
        if k == K.Key_Q:
            self.show_mixer(64, toggle=True); return True
        if k == K.Key_X:
            self.show_mixer(92, toggle=True); return True
        if k in (K.Key_Delete, K.Key_Backspace):
            self.delete_selected(); return True
        if k == K.Key_PageUp:
            v.zoom_tracks(+8); return True
        if k == K.Key_PageDown:
            v.zoom_tracks(-8); return True
        return False

    # ---------- fájlok
    def confirm_discard(self):
        if not self.project.dirty:
            return True
        r = QMessageBox.question(self, APP, T('A projekt nincs elmentve. Mentsem?'),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def open_dialog(self):
        if not self.confirm_discard():
            return
        d = self.settings.value('last_dir', '')
        p, _ = QFileDialog.getOpenFileName(self, T('Megnyitás'), d, T('Soundscape ARR, AAF, DAWproject, Pro Tools vagy SoundPicture projekt (*.arr *.ARR *.aaf *.AAF *.dawproject *.ptx *.ptf *.hkp);;Minden fájl (*.*)'))
        if p:
            self.open_path(p)

    def open_path(self, p):
        self.settings.setValue('last_dir', os.path.dirname(p))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if p.lower().endswith('.hkp'):
                pr = Project.load(p); missing = sorted({q.path for _, q in pr.all_parts() if not q.path or not os.path.isfile(q.path)})
            elif p.lower().endswith(('.aaf', '.ptx', '.ptf', '.pts', '.dawproject')):
                low = p.lower()
                if low.endswith('.dawproject'):
                    m = dawproject.load_dawproject(p)
                elif low.endswith(('.ptx', '.ptf', '.pts')):
                    m = ptximport.load_ptx(p)
                else:
                    m = aafimport.load_aaf(p, log=lambda s: self.status.setText(s))
                pr = Project.from_arr(m, None)
                if m.get('version') == 'DAWPROJECT':
                    for t in m['tracks']:
                        tr = pr.tracks[t['track'] - 1]
                        tr.gain, tr.pan, tr.mute = t.get('vol', 1.0), t.get('pan', 0.0), t.get('mute', False)
                    pr.tempo = m.get('tempo', pr.tempo)
                    for i, (s, nm) in enumerate(m.get('markers', [])[:99]):
                        pr.markers[i + 1] = s
                        if nm:
                            pr.marker_names[i + 1] = nm
                    if m.get('warped'):
                        QMessageBox.information(self, APP, T('%d klip nyújtva (warp) volt az eredeti projektben – a SoundPicture nyújtás nélkül, az eredeti tempóban hozza be őket.') % m['warped'])
                for t in m['tracks']:
                    if t.get('name'):
                        pr.tracks[t['track'] - 1].name = t['name']
                pr.arr_suggest = os.path.splitext(p)[0] + '.ARR'
                pr.source = p
                missing = m['missing']
            else:
                m = arrio.load_arr(p, log=lambda s: self.status.setText(s))
                pr = Project.from_arr(m, p)
                missing = m['missing']
                if m.get('version') == 'AFFV2.8':
                    pr.arr_target = p
                comp = os.path.splitext(p)[0] + '.hkp'
                if os.path.isfile(comp) and os.path.getmtime(comp) >= os.path.getmtime(p) - 5:
                    together = os.path.getmtime(comp) - os.path.getmtime(p) < 5
                    QApplication.restoreOverrideCursor()
                    if together or QMessageBox.question(
                            self, APP, T('Van újabb SoundPicture-mentés ehhez a projekthez:\n%s\n\nAzt nyissam meg?') % comp) == QMessageBox.Yes:
                        try:
                            hp = Project.load(comp)
                            hp.source, hp.arr_target = p, getattr(pr, 'arr_target', None)
                            pr = hp
                        except Exception:
                            pass
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                pr.dirty = False
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, APP, T('Nem sikerült megnyitni:\n%s') % e); return
        QApplication.restoreOverrideCursor()
        self.engine.set_project(pr)
        self.project = pr
        self.view.sel.clear(); self.view.y0 = 0
        self.view.zoom_all()
        self.mixer_rebuild()
        self.video.from_project()
        self.pool.extra = []
        self.pool_refresh()
        self.start_peaks()
        n = sum(len(t.parts) for t in pr.tracks)
        self.status.setText(T('Megnyitva: %s — %d sáv, %d szegmens, %d Hz') % (os.path.basename(p), sum(1 for t in pr.tracks if t.parts), n, pr.rate))
        if missing:
            QMessageBox.warning(self, APP, T('Nem található %d hangfájl:\n\n%s') % (len(missing), '\n'.join(missing[:20])))
        self.refresh()

    def start_peaks(self):
        paths = sorted({p.path for _, p in self.project.all_parts() if p.path})

        def run():
            for i, f in enumerate(paths):
                audio.peaks(f)
        self.peak_thread = threading.Thread(target=run, daemon=True); self.peak_thread.start()
        self._peak_wait = QTimer(self)

        def check():
            self.view.update()
            if not self.peak_thread.is_alive():
                self._peak_wait.stop()
        self._peak_wait.timeout.connect(check); self._peak_wait.start(300)

    def save(self):
        pr = self.project
        if not pr.path:
            if pr.source:
                pr.path = os.path.splitext(pr.source)[0] + '.hkp'
                if os.path.exists(pr.path):
                    return self.save_as()
            else:
                return self.save_as()
        try:
            pr.save(pr.path)
        except Exception as e:
            QMessageBox.critical(self, APP, T('Mentési hiba:\n%s') % e); return False
        self.status.setText(T('Mentve: ') + pr.path); self.refresh()
        return True

    def save_as(self):
        pr = self.project
        d = pr.path or (os.path.splitext(pr.source)[0] + '.hkp' if pr.source else '')
        p, _ = QFileDialog.getSaveFileName(self, T('Mentés másként'), d, T('SoundPicture projekt (*.hkp)'))
        if not p:
            return False
        if not p.lower().endswith('.hkp'):
            p += '.hkp'
        pr.path = p
        return self.save()

    def autosave(self):
        pr = self.project
        if pr.dirty and (pr.path or pr.source):
            base = pr.path or (os.path.splitext(pr.source)[0] + '.hkp')
            try:
                dirty = pr.dirty; path = pr.path
                pr.save(base + '.autosave')
                pr.dirty, pr.path = dirty, path
            except Exception:
                pass

    def gate_dialog(self):
        import gate
        if self.engine.recorder.state != 'idle':
            return
        gate.GateDialog(self).exec()

    def _log_status(self, msg):
        self.status.setText(msg); QApplication.processEvents()

    def export_aaf(self):
        pr = self.project
        base = pr.path or pr.source or ''
        d = os.path.splitext(base)[0] + '_soundpicture.aaf' if base else ''
        p, _ = QFileDialog.getSaveFileName(self, 'AAF export', d, 'AAF (*.aaf)')
        if not p:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                arrio.export_aaf(pr, p, log=self._log_status)
            finally:
                QApplication.restoreOverrideCursor()
            extra = (T('\n\n%d sztereó sáv két mono sávként került bele (bal és jobb).') % pr.last_split) if getattr(pr, 'last_split', 0) else ''
            QMessageBox.information(self, APP, T('Elkészült:\n%s') % p + extra)
        except Exception as e:
            QMessageBox.critical(self, APP, T('AAF export hiba:\n%s') % e)

    # ---------- vonalzó, tempó, rács
    def set_ruler(self, mode):
        self.ruler_mode = mode
        self.settings.setValue('ruler_mode', mode)
        self.cb_ruler.blockSignals(True); self.cb_ruler.setCurrentIndex(self.cb_ruler.findData(mode)); self.cb_ruler.blockSignals(False)
        self.view.setFocus(); self.refresh()

    def cycle_ruler(self):
        order = ['time', 'bars', 'both']
        self.set_ruler(order[(order.index(self.ruler_mode) + 1) % 3])

    def set_tempo(self, v):
        if abs(v - self.project.tempo) > 1e-6:
            self.project.tempo = float(v); self.project.dirty = True
        self.view.setFocus(); self.refresh()

    def set_meter(self, *a):
        m = (self.sp_num.value(), self.cb_den.currentData() or 4)
        if m != tuple(self.project.meter):
            self.project.meter = m; self.project.dirty = True
        self.view.setFocus(); self.refresh()

    def set_grid(self, i):
        self.grid = self.cb_grid.itemData(i)
        self.settings.setValue('grid', self.grid)
        self.view.setFocus(); self.refresh()

    def sync_music_widgets(self):
        pr = self.project
        for wdg in self.music_widgets:
            wdg.blockSignals(True)
        self.sp_tempo.setValue(pr.tempo); self.sp_num.setValue(pr.meter[0])
        self.cb_den.setCurrentIndex(max(0, self.cb_den.findData(pr.meter[1])))
        for wdg in self.music_widgets:
            wdg.blockSignals(False)
        on = self.ruler_mode != 'time'
        for wdg in self.music_widgets:
            wdg.setEnabled(on)

    def pos_text(self, s):
        """A kijelzők szövege a vonalzó szerint: (fő, kiegészítő)."""
        pr = self.project
        if self.ruler_mode == 'bars':
            return pr.bbt_text(s), tc(s, pr.rate)
        if self.ruler_mode == 'both':
            return tc(s, pr.rate), pr.bbt_text(s)
        return tc(s, pr.rate), ''

    # ---------- felvétel
    def rec_fmt(self):
        f = getattr(self.project, 'rec_fmt', None) or str(self.settings.value('rec_fmt', '24'))
        return f if f in dict(audio.FORMATS) else '24'

    def set_bits(self, k):
        self.project.rec_fmt = k
        self.project.dirty = True
        self.settings.setValue('rec_fmt', k)          # az új projektek alapértéke is ez lesz
        self.refresh()

    def set_rate(self, r):
        pr = self.project
        if r == pr.rate:
            return
        files = {p.path for _, p in pr.all_parts() if p.path}
        if files:
            other = sum(1 for f in files if audio.get_file(f) and audio.get_file(f).rate != r)
            msg = (T(('A projektben %d hangfájl van. A mintavétel átállítása NEM konvertálja át őket.\n'
                   'Ha a fájlok mintavétele eltér a projektétől, más sebességgel és hangmagassággal szólnak'
                   '%s.\n\nBiztosan átállítod %g kHz-re?'))) % (len(files), (T(' (%d fájl eltérne)') % other) if other else '', r / 1000)
            if QMessageBox.question(self, APP, msg) != QMessageBox.Yes:
                return
        self.engine.stop()
        pr.rate = r
        pr.changed()
        self.reconfigure_audio()
        self.pool_refresh()
        self.status.setText(T('Projekt mintavétel: %g kHz') % (r / 1000))
        self.refresh()

    def preroll(self):
        try:
            return float(self.settings.value('preroll', 3.0))
        except (TypeError, ValueError):
            return 3.0

    def rec_folder(self, create=True):
        pr = self.project
        fixed = str(self.settings.value('rec_dir', '') or '')
        base = getattr(pr, 'arr_target', None) or pr.path or pr.source
        if fixed:
            d = fixed
        elif base:
            d = os.path.splitext(base)[0] + '_Audio'
        else:
            d = os.path.join(os.path.expanduser('~'), 'Music', 'SoundPicture')
        if create:
            os.makedirs(d, exist_ok=True)
        return d

    def arm(self, ti, on):
        t = self.project.tracks[ti]
        if on and t.inactive:
            self.status.setText(T('Ez a sáv inaktív – előbb aktiváld (jobb klikk a sávon).')); self.refresh(); return
        t.armed = on
        if on and (t.rec_in is None or (t.stereo and t.rec_in + 1 not in self.engine.inputs and t.rec_in in self.engine.inputs)):
            ins = self.engine.inputs
            used = set()
            for o in self.project.tracks:
                if o.armed and o is not t:
                    used.update(o.rec_ins())
            if t.stereo:
                pairs = self.input_pairs()
                free = [c for c in pairs if c not in used and c + 1 not in used]
                t.rec_in = (free or pairs or [t.rec_in])[0]
            else:
                free = [c for c in ins if c not in used]
                t.rec_in = (free or ins or [None])[0]
        self.mixer_rebuild()
        self.refresh()

    # ---------- egér menü (jobb gomb)
    def context_menu(self, ti, part, s, gpos):
        from PySide6.QtWidgets import QMenu
        pr = self.project
        m = QMenu(self)
        sel = self.selected()
        if part is not None or sel:
            n = len(sel)
            m.addSection(T('Szegmens') + (T(' (%d kijelölve)') % n if n > 1 else ': ' + (part.name if part else '')))
            m.addAction(T('Hangerő változtatása (dB)…')).triggered.connect(self.change_part_volume)
            m.addAction(T('Hangerő alaphelyzet (0 dB, fade nélkül)')).triggered.connect(self.reset_part_volume)
            if s is not None and part is not None:
                m.addAction(T('Vágás itt')).triggered.connect(lambda: self._cut_here(ti, part, s))
            m.addAction(T('Némítás be / ki')).triggered.connect(self.toggle_mute_sel)
            m.addAction(T('Szegmens törlése a sávról  (Del)')).triggered.connect(self.delete_selected)
            m.addAction(T('Kijelöltek bounce-olása egy szegmensbe (vágások, fade-ek, hangerő)')).triggered.connect(lambda: tools.bounce_selection(self))
            m.addSection(T('Beszédhang'))
            m.addAction(T('Hangszín-referencia: ez / a kijelöltek')).triggered.connect(lambda: tools.set_match_ref(self))
            m.addAction(T('Hangszín és hangerő illesztése a referenciához…')).triggered.connect(self.match_dialog)
            m.addAction(T('Szájzaj és levegővételek…')).triggered.connect(lambda: tools.MouthDialog(self).exec())
            m.addAction(T('Zajkapu (NoiseGate)…  (Ctrl+Shift+G)')).triggered.connect(self.gate_dialog)
            if part is not None and ('%s|%d' % (part.path, part.src)) in (getattr(pr, 'tts_meta', None) or {}):
                mt = pr.tts_meta['%s|%d' % (part.path, part.src)]
                m.addSection(T('Felolvasott mondat'))
                m.addAction(T('Új változat')).triggered.connect(lambda: tools.tts_regen(self, ti, part))
                m.addAction(T('Szöveg javítása és újra…')).triggered.connect(lambda: self._tts_fix(ti, part, mt['text']))
            files = sorted({p.path for _, p in sel if p.path})
            if files:
                m.addAction(T('Hangfájl törlése a lemezről (Lomtár)…')).triggered.connect(lambda: self.delete_files(files))
        if ti is not None:
            t = pr.tracks[ti]
            m.addSection(T('%d. sáv') % (ti + 1))
            m.addAction(T('Új sáv beszúrása fölé')).triggered.connect(lambda: self.insert_track(ti))
            m.addAction(T('Új sáv beszúrása alá')).triggered.connect(lambda: self.insert_track(ti + 1))
            m.addAction(T('Új sztereó sáv beszúrása alá')).triggered.connect(lambda: self.insert_track(ti + 1, stereo=True))
            a = m.addAction(T('Sztereó sáv (két bemenet, sztereó fájl)'))
            a.setCheckable(True); a.setChecked(t.stereo)
            a.triggered.connect(lambda on: self.set_track_stereo(ti, on))
            a = m.addAction(T('Sáv törlése') + (T('  (%d szegmens!)') % len(t.parts) if t.parts else ''))
            a.triggered.connect(lambda: self.delete_track(ti))
            m.addAction(T('Sáv hangereje (fader)…')).triggered.connect(lambda: self.track_volume(ti))
            m.addAction(T('Sáv összes szegmensének kijelölése')).triggered.connect(lambda: self.select(lambda tj, p: tj == ti))
            if t.inactive:
                m.addAction(T('Bounce-olt sáv aktiválása') if t.bounced else T('Eredeti sáv aktiválása')).triggered.connect(lambda: self.activate_track(ti))
            elif any(not p.silent for p in t.parts):
                m.addAction(T('Sáv bounce-olása (pluginekkel)')).triggered.connect(lambda: self.bounce_track(ti))
            self._lane_actions(m, ti)
        m.addSection(T('Projekt'))
        m.addAction(T('Sáv hozzáadása')).triggered.connect(lambda: self.insert_track(len(pr.tracks)))
        m.addAction(T('Sztereó sáv hozzáadása')).triggered.connect(lambda: self.insert_track(len(pr.tracks), stereo=True))
        m.addAction(T('Több sáv hozzáadása…')).triggered.connect(self.add_tracks)
        m.addAction(T('Üres sávok törlése a végéről')).triggered.connect(self.trim_empty_tracks)
        m.exec(gpos)

    # ---------- felvételi alsávok (take-ek)
    def activate_take(self, ti, part=None, lane=None, listen=False):
        pr = self.project
        if part is not None and part.off:
            pr.checkpoint(); pr.activate(ti, part); pr.changed()
        elif part is None and lane is not None:
            pr.checkpoint(); pr.activate_lane(ti, lane); pr.changed()
        if listen and part is not None:              # meghallgatás: a felvétel elejéről
            self.stop()
            self.locate(part.pos)
            self.play()
        name = part.name if part is not None else T('%d. felvétel') % (lane + 1)
        self.status.setText(T('Aktív felvétel: %s  (dupla kattintás vagy Alt+kattintás: meghallgatás)') % name)
        self.refresh()

    def take_menu(self, ti, lane, part, gpos):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.addSection(T('%d. felvétel') % (lane + 1) + ('  ·  ' + part.name if part is not None else ''))
        if part is not None:
            m.addAction(T('Ez legyen az aktív')).triggered.connect(lambda: self.activate_take(ti, part=part))
            m.addAction(T('Meghallgatás az elejétől  (dupla kattintás)')).triggered.connect(lambda: self.activate_take(ti, part=part, listen=True))
        m.addAction(T('Az egész felvétel legyen az aktív')).triggered.connect(lambda: self.activate_take(ti, lane=lane))
        m.addSeparator()
        m.addAction(T('Ennek a felvételnek a törlése')).triggered.connect(lambda: self.delete_take(ti, lane))
        self._lane_actions(m, ti)
        m.exec(gpos)

    def _lane_actions(self, m, ti):
        t = self.project.tracks[ti]
        if not t.lanes():
            return
        m.addAction(T('Felvételi alsávok elrejtése') if t.lanes_open else T('Felvételi alsávok mutatása')).triggered.connect(
            lambda: (setattr(t, 'lanes_open', not t.lanes_open), self.sync_scroll(), self.view.update()))
        n = sum(1 for p in t.parts if p.off)
        if n:
            m.addAction(T('Nem aktív felvételek törlése a sávról (%d darab)…') % n).triggered.connect(lambda: self.delete_inactive_takes(ti))

    def delete_take(self, ti, lane):
        pr = self.project
        t = pr.tracks[ti]
        pr.checkpoint()
        ids = {p.id for p in t.parts if p.lane == lane}
        was_on = [p for p in t.parts if p.lane == lane and not p.off]
        t.parts[:] = [p for p in t.parts if p.lane != lane]
        # ahol a törölt felvétel szólt, ott a legutóbbi másik felvétel lép a helyére
        for w in was_on:
            for q in sorted([q for q in t.parts if q.off and q.end > w.pos and q.pos < w.end], key=lambda q: -q.lane):
                if not any(o.lane != q.lane and not o.off and o.end > q.pos and o.pos < q.end for o in t.parts):
                    pr.activate(ti, q)
        self.view.sel -= ids
        if not t.lanes():
            for p in t.parts:
                p.off = False
        pr.changed(); self.sync_scroll(); self.refresh()

    def delete_inactive_takes(self, ti):
        n = sum(1 for p in self.project.tracks[ti].parts if p.off)
        if QMessageBox.question(self, APP, T('A %d. sávról %d nem aktív felvétel-darab törlődik (a hangfájlok megmaradnak; Ctrl+Z visszahozza).\nFolytatod?') % (ti + 1, n)) != QMessageBox.Yes:
            return
        pr = self.project
        pr.checkpoint(); pr.delete_inactive(ti); pr.changed()
        self.sync_scroll(); self.refresh()

    def _cut_here(self, ti, part, s):
        at = self.view.snap(s, exclude={part.id})
        self.project.checkpoint(); self.project.split(ti, part, at); self.refresh()

    def toggle_mute_sel(self):
        sel = self.selected()
        if sel:
            self.project.checkpoint()
            on = not all(p.muted for _, p in sel)
            for _, p in sel:
                p.muted = on
            self.refresh()

    def change_part_volume(self):
        sel = self.selected()
        if not sel:
            return
        db, ok = QInputDialog.getDouble(self, APP, T('Hangerő változtatása a(z) %d szegmensen (dB, + hangosabb, - halkabb):') % len(sel),
                                        0.0, -60.0, 24.0, 1)
        if not ok or db == 0:
            return
        k = 10 ** (db / 20)
        self.project.checkpoint()
        for _, p in sel:
            p.g0, p.g1 = min(p.g0 * k, 4.0), min(p.g1 * k, 4.0)
        self.status.setText(T('Hangerő %+.1f dB: %d szegmens') % (db, len(sel)))
        self.refresh()

    def reset_part_volume(self):
        sel = self.selected()
        if sel:
            self.project.checkpoint()
            for _, p in sel:
                p.g0 = p.g1 = 1.0
            self.refresh()

    def track_volume(self, ti):
        import math
        t = self.project.tracks[ti]
        db0 = 20 * math.log10(t.gain) if t.gain > 1e-6 else -60.0
        db, ok = QInputDialog.getDouble(self, APP, T('A(z) %d. sáv hangereje (fader, dB):') % (ti + 1), db0, -60.0, 12.0, 1)
        if ok:
            t.gain = 10 ** (db / 20); self.project.changed(); self.mixer_sync(); self.refresh()

    def insert_track(self, at, stereo=False):
        from model import Track
        pr = self.project
        if self.engine.recorder.state != 'idle':
            self.status.setText(T('Felvétel közben nem módosíthatók a sávok.')); return
        if len(pr.tracks) >= 256:
            QMessageBox.warning(self, APP, T('Legfeljebb 256 sáv lehet (Soundscape-korlát).')); return
        pr.checkpoint()
        pr.tracks.insert(at, Track('%d' % (at + 1)))
        pr.tracks[at].stereo = bool(stereo)
        self.view.cur_track = at
        self.mixer_rebuild(); self.refresh()

    def set_track_stereo(self, ti, on):
        """Sztereó / mono sáv. Csak a felvételt és a kijelzést érinti; a meglévő szegmensek maradnak."""
        pr = self.project
        if self.engine.recorder.state != 'idle':
            self.status.setText(T('Felvétel közben nem módosíthatók a sávok.')); return
        t = pr.tracks[ti]
        if t.stereo == bool(on):
            return
        pr.checkpoint()
        t.stereo = bool(on)
        if t.stereo and t.rec_in is not None and t.rec_in + 1 not in self.engine.inputs:
            pairs = self.input_pairs()
            t.rec_in = pairs[0] if pairs else t.rec_in
        pr.changed()
        self.mixer_rebuild(); self.refresh()
        self.status.setText((T('A(z) %d. sáv sztereó: két bemenetről vesz fel egy sztereó fájlba.') if t.stereo
                             else T('A(z) %d. sáv mono.')) % (ti + 1))

    def input_pairs(self):
        """A kiválasztott bemenetekből képezhető sztereó párok bal csatornái (k, k+1 mindkettő nyitva), páratlan-páros elöl."""
        ins = set(self.engine.inputs)
        ps = [c for c in sorted(ins) if c + 1 in ins]
        return [c for c in ps if c % 2 == 0] + [c for c in ps if c % 2 == 1]

    # ---------- bounce
    def bounce_track(self, ti):
        """A sáv a pluginjeivel együtt új WAV-ba; új sáv alatta, az eredeti inaktív lesz."""
        from model import Part
        pr = self.project
        if not 0 <= ti < len(pr.tracks):
            return
        if self.engine.recorder.state != 'idle':
            self.status.setText(T('Felvétel közben nem módosíthatók a sávok.')); return
        t = pr.tracks[ti]
        act = [p for p in t.parts if not p.silent and p.length > 0]
        if t.inactive or not act:
            self.status.setText(T('Ez a sáv inaktív – előbb aktiváld (jobb klikk a sávon).') if t.inactive else T('A sávon nincs megszólaló szegmens.')); return
        if len(pr.tracks) >= 256:
            QMessageBox.warning(self, APP, T('Legfeljebb 256 sáv lehet (Soundscape-korlát).')); return
        bad = [T('hiányzó hangfájl: %s') % n for n in sorted({p.name for p in act if audio.get_file(p.path) is None})]
        bad += [T('nem betölthető plugin: %s') % s.name for s in t.inserts if s is not None and s.plugin is None]
        if bad and QMessageBox.question(self, APP, T('Ezek kimaradnának a bounce-ból:\n\n%s\n\nFolytassam így is?') % '\n'.join(bad[:15])) != QMessageBox.Yes:
            return
        self.stop()
        try:
            folder = self.rec_folder()
        except OSError as ex:
            QMessageBox.warning(self, APP, str(ex)); return
        stem = os.path.splitext(os.path.basename(getattr(pr, 'arr_target', None) or pr.path or pr.source or 'Projekt'))[0]
        stem = ''.join(c if (c.isalnum() or c in ' _-') else '_' for c in stem).strip() or 'Projekt'
        n = 1
        while os.path.exists(os.path.join(folder, '%s_S%02d_bounce_%03d.wav' % (stem, ti + 1, n))):
            n += 1
        path = os.path.join(folder, '%s_S%02d_bounce_%03d.wav' % (stem, ti + 1, n))
        name = min(act, key=lambda p: p.pos).name
        name = name if t.bounced else name[:14] + ' (bounce)'          # az ARR-ben a név legfeljebb 23 betű
        fmt, xf = self.rec_fmt(), self.xfade_ms()

        def work(prog, cancel):
            return export.bounce_track(pr, ti, path, fmt, xf, prog, cancel)

        def done(res, err):
            if err is not None and not isinstance(err, export.Cancelled):
                QMessageBox.warning(self, APP, T('Bounce hiba:\n%s') % err); return
            if res is None:
                self.status.setText(T('A bounce megszakítva.')); return
            audio.forget(path)
            pr.checkpoint()
            part = Part(name, path, res['pos'], 0, res['length'])
            new = pr.add_bounced(ti, part, res['pan_mono'])
            pr.tracks[new].stereo = res['channels'] == 2 and not res['pan_mono']
            pr.changed()
            self.view.sel = {part.id}
            self.view.cur_track = new
            msg = T('Bounce kész: %s (%s, %s) – az eredeti sáv inaktív.') % (
                os.path.basename(path), T('mono') if res['channels'] == 1 else T('sztereó'), dict(audio.FORMATS)[res['fmt']])
            if res['fmt'] != fmt:
                msg += T('  A csúcs %+.1f dB, ezért 32 bit float lett.') % db_of(res['peak'])
            self.status.setText(msg)
            self.analyze_peaks([path])
            self.mixer_rebuild(); self.sync_scroll(); self.pool_refresh(); self.refresh()
        tools.run_with_progress(self, T('%d. sáv bounce-olása…') % (ti + 1), work, done)

    def activate_track(self, ti):
        pr = self.project
        if self.engine.recorder.state != 'idle':
            self.status.setText(T('Felvétel közben nem módosíthatók a sávok.')); return
        pr.checkpoint()
        pr.set_active(ti)
        pr.changed()
        self.status.setText(T('%d. sáv aktív, a párja inaktív.') % (ti + 1))
        self.mixer_rebuild(); self.reconfigure_audio(); self.refresh()

    def add_tracks(self):
        n, ok = QInputDialog.getInt(self, APP, T('Hány új sáv legyen?'), 2, 1, 64)
        if ok:
            from model import Track
            pr = self.project
            n = min(n, 256 - len(pr.tracks))
            pr.checkpoint()
            for _ in range(n):
                pr.tracks.append(Track('%d' % (len(pr.tracks) + 1)))
            self.mixer_rebuild(); self.refresh()

    def delete_track(self, ti):
        pr = self.project
        if self.engine.recorder.state != 'idle':
            self.status.setText(T('Felvétel közben nem módosíthatók a sávok.')); return
        t = pr.tracks[ti]
        if t.parts and QMessageBox.question(self, APP, T(('A(z) %d. sávon %d szegmens van. Biztosan törlöd a sávot?\n'
                                            '(A hangfájlok megmaradnak; Ctrl+Z visszahozza.)')) % (ti + 1, len(t.parts))) != QMessageBox.Yes:
            return
        pr.checkpoint()
        del pr.tracks[ti]
        self.view.sel &= {p.id for _, p in pr.all_parts()}
        self.view.cur_track = max(0, min(ti, len(pr.tracks) - 1))
        self.mixer_rebuild(); self.refresh()

    def trim_empty_tracks(self):
        pr = self.project
        n = 0
        while pr.tracks and not pr.tracks[-1].parts and not pr.tracks[-1].armed:
            if n == 0:
                pr.checkpoint()
            pr.tracks.pop(); n += 1
        self.view.cur_track = max(0, min(self.view.cur_track, len(pr.tracks) - 1))
        self.status.setText(T('%d üres sáv törölve a végéről.') % n)
        self.mixer_rebuild(); self.refresh()

    def delete_files(self, files):
        """Hangfájlok törlése a lemezről (Windowson a Lomtárba), és az őket használó szegmensek eltávolítása."""
        pr = self.project
        if self.engine.recorder.state != 'idle':
            return
        users = sum(1 for _, p in pr.all_parts() if p.path in files)
        names = '\n'.join(os.path.basename(f) for f in files[:15]) + ('\n…' if len(files) > 15 else '')
        if QMessageBox.question(self, APP, T(('Törlöd a lemezről ezt a(z) %d hangfájlt?\n\n%s\n\n'
                                'A projektben %d szegmens használja őket – ezek is eltűnnek.\n'
                                'Windowson a fájlok a Lomtárba kerülnek, onnan visszaállíthatók.')) % (len(files), names, users)) != QMessageBox.Yes:
            return
        self.stop()
        pr.checkpoint()
        for t in pr.tracks:
            t.parts = [p for p in t.parts if p.path not in files]
        self.view.sel &= {p.id for _, p in pr.all_parts()}
        failed = []
        for f in files:
            audio.release_file(f)
            try:
                audio.to_recycle_bin(f)
            except Exception as ex:
                failed.append('%s (%s)' % (os.path.basename(f), ex))
        self.status.setText(T('Törölve: %d fájl, %d szegmens.') % (len(files) - len(failed), users))
        if failed:
            QMessageBox.warning(self, APP, T('Nem sikerült törölni:\n') + '\n'.join(failed))
        self.pool_refresh(); self.refresh()

    def input_menu(self, ti, gpos):
        from PySide6.QtWidgets import QMenu
        e, t = self.engine, self.project.tracks[ti]
        m = QMenu(self)
        if not e.inputs:
            m.addAction(T('Nincs kiválasztott bemenet…')).triggered.connect(self.choose_device)
        names = self.in_names()
        nm = lambda c: names[c] if c < len(names) else T('Be %d') % (c + 1)
        if t.stereo:
            m.addSection(T('Sztereó bemenetpár (bal + jobb)'))
            pairs = self.input_pairs()
            if e.inputs and not pairs:
                m.addAction(T('Nincs két szomszédos bemenet kiválasztva…')).triggered.connect(self.choose_device)
            for ch in pairs:
                a = m.addAction('%s  +  %s' % (nm(ch), nm(ch + 1)))
                a.setCheckable(True); a.setChecked(t.rec_in == ch)
                a.triggered.connect(lambda _=False, ch=ch: self._set_rec_in(ti, ch))
        else:
            for ch in e.inputs:
                a = m.addAction(nm(ch))
                a.setCheckable(True); a.setChecked(t.rec_in == ch)
                a.triggered.connect(lambda _=False, ch=ch: self._set_rec_in(ti, ch))
        m.addSeparator()
        m.addAction(T('Bemenetek beállítása…')).triggered.connect(self.choose_device)
        m.exec(gpos)

    def _set_rec_in(self, ti, ch):
        self.project.tracks[ti].rec_in = ch
        self.project.changed(); self.mixer_sync(); self.refresh()

    def toggle_auto_in(self):
        self.auto_in = not self.auto_in; self.refresh()

    def toggle_auto_out(self):
        self.auto_out = not self.auto_out; self.refresh()

    def record(self):
        pr, e = self.project, self.engine
        rc = e.recorder
        if rc.active:
            self.refresh(); return
        armed = [(ti, t) for ti, t in enumerate(pr.tracks) if t.armed]
        if not armed:
            self.status.setText(T('Nincs élesített sáv – jelöld ki a sávot és nyomd meg a Num * gombot (vagy a sávfejléc R gombját).'))
            self.refresh(); return
        if not e.inputs:
            QMessageBox.information(self, APP, T('Előbb válaszd ki a felvételi bemeneteket:\nBeállítások → Hangkártya – bemenetek, kimenetek…'))
            self.refresh(); return
        used = set()
        for _, t in armed:
            if all(c in e.inputs for c in t.rec_ins()):
                used.update(t.rec_ins())
        for ti, t in armed:
            if t.rec_in is None or not all(c in e.inputs for c in t.rec_ins()):
                if t.stereo:
                    pairs = self.input_pairs()
                    if not pairs:
                        QMessageBox.information(self, APP, T(('A(z) %d. sáv sztereó, de nincs két szomszédos felvételi bemenet kiválasztva.\n'
                                                              'Beállítások → Hangkártya – bemenetek, kimenetek…')) % (ti + 1))
                        self.refresh(); return
                    free = [c for c in pairs if c not in used and c + 1 not in used]
                    t.rec_in = (free or pairs)[0]
                else:
                    free = [c for c in e.inputs if c not in used]
                    t.rec_in = (free or e.inputs)[0]
                used.update(t.rec_ins())
        if not self.check_device_rate():
            self.refresh(); return
        try:
            e.ensure_open()
        except Exception as ex:
            QMessageBox.warning(self, APP, T('A hangkártya nem indítható:\n%s') % ex); self.refresh(); return
        folder = self.rec_folder()
        stem = os.path.splitext(os.path.basename(getattr(pr, 'arr_target', None) or pr.path or pr.source or 'Felvetel'))[0]
        stem = ''.join(c if (c.isalnum() or c in ' _-') else '_' for c in stem).strip() or 'Felvetel'
        takes = []
        for ti, t in armed:
            cols = [e.in_col(c) for c in t.rec_ins()]
            bad = [c for c, k in zip(t.rec_ins(), cols) if k is None]
            if bad:
                QMessageBox.warning(self, APP, T('A(z) %d. bemenet nincs megnyitva.') % (bad[0] + 1)); self.refresh(); return
            col = tuple(cols) if t.stereo else cols[0]
            n = 1
            while True:
                name = '%s_S%02d_%03d' % (stem, ti + 1, n)
                path = os.path.join(folder, name + '.wav')
                if not os.path.exists(path):
                    break
                n += 1
            takes.append((ti, col, path, name))
        comp = (e.latency_samples() + getattr(e.mixer, 'pdc', 0) + fx.chain_latency(pr.master_inserts)) \
            if str(self.settings.value('rec_comp', '1')) == '1' else 0
        punch_in = punch_out = None
        start = None
        if self.auto_in:
            punch_in = pr.loc_l
            if not e.playing:
                start = max(0, pr.loc_l - int(self.preroll() * pr.rate))
        if self.auto_out and pr.loc_r > (punch_in if punch_in is not None else e.pos):
            punch_out = pr.loc_r
        try:
            rc.prepare(takes, pr.rate, self.rec_fmt(), punch_in, punch_out, comp)
        except Exception as ex:
            QMessageBox.warning(self, APP, T('A felvételi fájl nem hozható létre:\n%s') % ex); self.refresh(); return
        e.loop = False                      # felvétel közben nincs ismétlés
        names = self.in_names()
        nm = lambda c: names[c] if c < len(names) else T('Be %d') % (c + 1)
        self.rec_routing = ', '.join(T('%d. sáv ← %s') % (ti + 1, ' + '.join(nm(c) for c in t.rec_ins())) for ti, t in armed)
        self.rec_silence_warned = False
        self.status.setText(T('Felvétel: ') + self.rec_routing)
        self.rec_started_at = e.pos
        if start is not None:
            e.pos = start
        if not e.playing:
            self.play()
        self.refresh()

    def check_device_rate(self):
        """A hangkártya jelenlegi mintavétele (külső, pl. S/PDIF órajelnél ezt a bejövő jel szabja meg)
        egyezik-e a projektével. Ha nem, felajánlja a projekt átállítását."""
        e, pr = self.engine, self.project
        if e.device is None or (e.stream is not None and getattr(e.stream, 'active', False)):
            return True
        try:
            e.close()
            import sounddevice as sd
            sd._terminate(); sd._initialize()            # friss állapot a meghajtótól
            audio._names_cache.clear()
            cur = int(round(sd.query_devices(e.device)['default_samplerate']))
        except Exception:
            return True
        if cur == pr.rate or cur not in audio.RATES:
            return True
        r = QMessageBox.question(self, APP, T(('A hangkártya most %g kHz-en jár (külső órajelnél – pl. S/PDIF – ezt a bejövő jel szabja meg),\n'
                                 'a projekt viszont %g kHz.\n\nAz eltérés miatt a bemenet néma lehet.\n'
                                 'Átállítsam a projektet %g kHz-re?')) % (cur / 1000, pr.rate / 1000, cur / 1000),
                                 QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Yes:
            pr.rate = cur; pr.changed(); self.refresh()
        return True

    def finish_recording(self):
        pr = self.project
        try:
            res = self.engine.recorder.finish()
        except Exception as ex:
            self.status.setText(T('Felvételi hiba: %s') % ex); return
        if not res:
            self.refresh(); return
        pr.checkpoint()
        new = set()
        res = [(ti, os.path.abspath(path), name, pos, ln) for ti, path, name, pos, ln in res]
        for ti, path, name, pos, ln in res:
            prt = Part(name, path, pos, 0, ln)
            pr.add_take(ti, prt)              # új felvételi alsáv; ez az aktív, a régi alatta megmarad
            new.add(prt.id)
            audio.forget(path)
        self.view.sel = new
        threading.Thread(target=lambda: [audio.peaks(p) for _, p, *_ in res], daemon=True).start()
        QTimer.singleShot(800, self.view.update)
        self.status.setText(T('Felvéve: %d sáv, %s (%s)') % (len(res), tc(res[0][4], pr.rate)[3:], ', '.join(os.path.basename(r[1]) for r in res)))
        self.mixer_rebuild()
        self.pool_refresh()
        self.refresh()
        if len(res) >= 2 or any(pr.tracks[r[0]].stereo for r in res):
            self.check_dat_backup([(r[1]) for r in res])

    # ---------- DAT-mentés (Soundscape BUF V1.8) felismerése és kibontása
    def run_bg(self, work, done, msg):
        """Hosszú munka háttérszálon; a felület közben is működik."""
        box = {'res': None, 'err': None}

        def run():
            try:
                box['res'] = work()
            except Exception as e:
                box['err'] = e
        th = threading.Thread(target=run, daemon=True); th.start()
        self.status.setText(msg)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        t = QTimer(self)

        def poll():
            if th.is_alive():
                return
            t.stop(); QApplication.restoreOverrideCursor()
            done(box['res'], box['err'])
        t.timeout.connect(poll); t.start(150)
        self._bg_timer = t

    def check_dat_backup(self, paths):
        """Felvétel után: ha két egyszerre felvett sáv egy Soundscape DAT-mentés, felajánlja a kibontást."""
        def work():
            files = [audio.AudioFile(p) for p in paths]
            for p, f in zip(paths, files):                 # sztereó sávra felvett szalag
                if f.channels >= 2:
                    a, b = datrestore.as_int16(f, 0), datrestore.as_int16(f, 1)
                    if datrestore.find_preamble(a, b) is not None or datrestore.find_preamble(b, a) is not None:
                        return (p,)
            mono = [(p, f) for p, f in zip(paths, files) if f.channels == 1]
            for i in range(len(mono)):
                for j in range(i + 1, len(mono)):
                    a, b = datrestore.as_int16(mono[i][1]), datrestore.as_int16(mono[j][1])
                    if datrestore.find_preamble(a, b) is not None or datrestore.find_preamble(b, a) is not None:
                        return (mono[i][0], mono[j][0])
            return None

        def done(pair, err):
            if pair and not err:
                if QMessageBox.question(self, APP, T(('A felvétel egy Soundscape DAT-mentésnek látszik.\n\n'
                                        'Kibontsam a take-eket és megnyissam az arrangementet?'))) == QMessageBox.Yes:
                    self.open_dat_backup(list(pair))
            else:
                self.status.setText(self.status.text())
        self.run_bg(work, done, T('Felvétel ellenőrzése (DAT-mentés?)…'))

    def open_dat_dialog(self):
        d = self.settings.value('last_dir', '')
        ps, _ = QFileDialog.getOpenFileNames(self, T('DAT-mentés: egy sztereó vagy két mono WAV (bal és jobb)'), d, 'WAV (*.wav *.WAV)')
        if not ps:
            return
        if len(ps) > 2:
            QMessageBox.warning(self, APP, T('Egy sztereó vagy két mono WAV-fájlt válassz.')); return
        self.open_dat_backup(ps)

    def open_dat_backup(self, paths):
        if not self.confirm_discard():
            return

        def work():
            fs = [audio.AudioFile(p) for p in paths]
            if len(fs) == 1:
                if fs[0].channels < 2:
                    raise datrestore.DatError(T('Egy fájl esetén sztereó WAV kell (vagy válassz két mono fájlt).'))
                L, R = datrestore.as_int16(fs[0], 0), datrestore.as_int16(fs[0], 1)
            else:
                L, R = datrestore.as_int16(fs[0]), datrestore.as_int16(fs[1])
            res, swapped = datrestore.decode_any(L, R, fs[0].rate)
            if swapped:
                res['warnings'].insert(0, T('A bal és a jobb csatorna fel volt cserélve; javítottam.'))
            return res

        def decoded(res, err):
            if err:
                QMessageBox.warning(self, APP, T('Ez nem bontható ki DAT-mentésként:\n\n%s') % err); self.status.setText(''); return
            name = res['session_name'] or os.path.splitext(res['arrange_file'])[0]
            dates = sorted(t['recorded'] for t in res['takes'])
            info = (T('Soundscape DAT-mentés: %s\nArrange: %s   Mentve: %s\nFelvételek: %s – %s\n%d take, %d part, %d virtuális sáv, %d Hz%s')
                    % (name, res['arrange_file'], res['backup_date'], dates[0][:10], dates[-1][:10], len(res['takes']), res['nparts'],
                       len(res['tracks']), res['sample_rate'], ('\n\n' + '\n'.join(res['warnings'])) if res['warnings'] else ''))
            base = os.path.dirname(os.path.abspath(paths[0]))
            QMessageBox.information(self, APP, info + T('\n\nA következő ablakban válaszd ki, hová kerüljenek a take-ek (WAV).'))
            out = QFileDialog.getExistingDirectory(self, T('Hová kerüljön a kibontott projekt? (ebben új mappa készül: %s)')
                                                   % datrestore.folder_name(res), base)
            if not out:
                self.status.setText(T('A kibontás megszakítva.')); return
            folder = os.path.join(out, datrestore.folder_name(res))
            if os.path.isdir(folder) and os.listdir(folder):
                if QMessageBox.question(self, APP, T('A mappa már létezik és nem üres:\n%s\n\nFelülírjam a take-eket?') % folder) != QMessageBox.Yes:
                    return
            self.run_bg(lambda: datrestore.extract(res, folder), lambda m, e: self.dat_extracted(m, e, res, folder),
                        T('Take-ek kiírása: %s …') % folder)
        self.run_bg(work, decoded, T('DAT-mentés keresése és dekódolása…'))

    def dat_extracted(self, m, err, res, folder):
        if err:
            QMessageBox.critical(self, APP, T('Hiba a kibontás közben:\n%s') % err); return
        pr = Project.from_arr(m, None)
        for t in m['tracks']:
            pr.tracks[t['track'] - 1].pan = t['pan']
        pr.arr_suggest = os.path.join(folder, os.path.splitext(res['arrange_file'])[0] + '.ARR')
        pr.rec_fmt = '16'
        pr.dirty = True
        self.engine.set_project(pr)
        self.project = pr
        self.view.sel.clear(); self.view.y0 = 0
        self.view.zoom_all(); self.mixer_rebuild()
        self.pool.extra = []; self.pool_refresh(); self.start_peaks(); self.video.from_project()
        self.status.setText(T('DAT-mentés megnyitva: %s – %d take, %d part. Mentés Soundscape 7.2 ARR-be: Ctrl+S')
                            % (res['arrange_file'], len(res['takes']), res['nparts']))
        self.refresh()

    # ---------- hangoskönyves eszközök
    def xfade_ms(self):
        try:
            return float(self.settings.value('xfade_ms', 3.0))
        except (TypeError, ValueError):
            return 3.0

    def set_xfade(self, v):
        self.settings.setValue('xfade_ms', v)
        self.engine.mixer.xfade_ms = float(v)
        self.engine.mixer._ver = -1
        self.status.setText(T('Mini-áttűnés a vágásoknál: %s') % (T('ki') if not v else '%d ms' % v))

    def punch_back(self):
        try:
            return float(self.settings.value('punch_back', 1.5))
        except (TypeError, ValueError):
            return 1.5

    def set_punch_back(self):
        from PySide6.QtWidgets import QInputDialog
        v, ok = QInputDialog.getDouble(self, APP, T('Punch and roll: ennyi másodpercet lép vissza a gomb megnyomásától\n'
                                                     '(onnan a legközelebbi szünetet keresi; az előfutás a hangkártya-beállításoknál):'),
                                       self.punch_back(), 0.0, 10.0, 1)
        if ok:
            self.settings.setValue('punch_back', v)

    def export_dialog(self, mode='project'):
        if not self.project.tracks:
            QMessageBox.information(self, APP, T('Nincs mit exportálni.')); return
        tools.ExportDialog(self, mode).exec()

    def show_loudness(self):
        if self.loudwin is None:
            self.loudwin = tools.LoudnessWindow(self)
        if self.loudwin.isVisible():
            self.loudwin.hide()
        else:
            self.loudwin.show(); self.loudwin.raise_()

    def show_notes(self):
        if self.noteswin is None:
            self.noteswin = tools.NotesWindow(self)
        self.noteswin.show(); self.noteswin.raise_(); self.noteswin.activateWindow()

    def notes_refresh(self):
        if self.noteswin is not None and self.noteswin.isVisible():
            self.noteswin.refresh()

    def _text_anchor(self):
        tw = self.textwin
        return tw.anchor() if tw is not None else None

    def _anchor_marker(self, n):
        a = self._text_anchor()
        if a:
            self.project.marker_anchor[n] = a

    def _sync_text(self, a):
        if a and self.textwin is not None and self.textwin.isVisible():
            self.textwin.goto_anchor(a, show=False)

    def add_note(self, text=None):
        """Javítandó-jelölő: a hiba általában a gombnyomás előtt hallatszott, ezért kicsit visszább kerül."""
        pr = self.project
        pos = self.engine.pos
        if self.engine.playing:
            pos = max(0, pos - int(pr.rate * 1.0))
        pr.checkpoint()
        n = dict(pos=pos, text=text or T('Javítandó'), done=False, kind='note')
        a = self._text_anchor()
        if a:
            n['anchor'] = a
        pr.notes.append(n)
        pr.changed()
        self.status.setText(T('Javítandó-jelölő: %s  (Shift+N: lista, megjegyzés írható)') % tc(pos, pr.rate))
        self.view.update(); self.notes_refresh()

    def _sorted_notes(self, open_only=True):
        return sorted([i for i, n in enumerate(self.project.notes) if not (open_only and n.get('done'))],
                      key=lambda i: self.project.notes[i]['pos'])

    def jump_note(self, d):
        pr = self.project
        idx = self._sorted_notes()
        if not idx:
            self.status.setText(T('Nincs nyitott javítandó-jelölő.')); return
        cur = self.engine.pos + (int(pr.rate * 2.0) if self.engine.playing else 0)
        if d > 0:
            nxt = [i for i in idx if pr.notes[i]['pos'] > cur + 10]
            i = nxt[0] if nxt else idx[0]
        else:
            prv = [i for i in idx if pr.notes[i]['pos'] < cur - int(pr.rate * 2.0) - 10]
            i = prv[-1] if prv else idx[-1]
        self.goto_note(i)

    def goto_note(self, i):
        pr = self.project
        if i is None or i >= len(pr.notes):
            return
        n = pr.notes[i]
        playing = self.engine.playing
        self.locate(max(0, n['pos'] - int(pr.rate * 2.0)) if playing else n['pos'])
        self.view.ensure_visible(n['pos'], center=True)
        if n.get('anchor'):
            tw = self._text_window()
            if not tw.isVisible():
                tw.show()
            tw.goto_anchor(n['anchor'], show=False)
        self.status.setText('%s  –  %s' % (tc(n['pos'], pr.rate), n.get('text', '')))

    def goto_marker(self, n):
        pr = self.project
        if n in pr.markers:
            self.locate(pr.markers[n]); self.view.ensure_visible(pr.markers[n], center=True)
            self._sync_text(pr.marker_anchor.get(n))
            if pr.marker_anchor.get(n) and self.textwin is not None and not self.textwin.isVisible():
                self.textwin.goto_anchor(pr.marker_anchor[n])

    def follow_text(self):
        """Lejátszás közben a szövegablak követi a felvételt (beszédfelismerésből, különben a jelölőkből)."""
        tw = self.textwin
        if tw is None or not tw.isVisible() or str(self.settings.value('text_follow', '1')) != '1':
            return
        pr = self.project
        pos = self.engine.pos
        if pr.text_map and pr.text_map_doc and tw.path and os.path.abspath(pr.text_map_doc) == tw.path:
            import bisect
            k = bisect.bisect_right(pr.text_map, [pos, 1 << 60]) - 1
            if k >= 0 and pos - pr.text_map[k][0] < pr.rate * 8:
                ch = pr.text_map[k][1]
                if ch != self._follow_last:
                    self._follow_last = ch
                    tw.follow_char(ch)
            return
        best = None
        for n, s in pr.markers.items():
            if s <= pos and pr.marker_anchor.get(n) and (best is None or s > best[0]):
                best = (s, pr.marker_anchor[n])
        for nt in pr.notes:
            if nt['pos'] <= pos and nt.get('anchor') and (best is None or nt['pos'] > best[0]):
                best = (nt['pos'], nt['anchor'])
        if best and best[0] != self._follow_last:
            self._follow_last = best[0]
            tw.goto_anchor(best[1], show=False)

    def text_marks_refresh(self):
        tw = self.textwin
        if tw is None or not tw.path:
            return
        cols = {'skip': '#e05050', 'diff': '#e0a020', 'repeat': '#a070e0', 'extra': '#a070e0'}
        marks = []
        for n in self.project.notes:
            sp = n.get('span'); a = n.get('anchor') or {}
            if sp and not n.get('done') and a.get('doc') and os.path.abspath(a['doc']) == tw.path:
                marks.append((sp[0], max(sp[1], sp[0] + 1), cols.get(n.get('kind'), '#e0a020')))
        tw.set_marks(marks)

    def clear_text_marks(self):
        if self.textwin is not None:
            self.textwin.set_marks([])

    def punch_roll(self):
        """Punch and roll: felvétel közben a hiba után megnyomva visszalép (a legközelebbi szünethez),
        előfutással visszajátssza, és onnan új felvételi alsávra vesz fel. Álló helyzetben: innen."""
        pr, e = self.project, self.engine
        rc = e.recorder
        if not any(t.armed for t in pr.tracks):
            self.status.setText(T('Punch and roll: nincs élesített sáv (Num *).')); return
        if rc.active or rc.state in ('rec', 'wait', 'rec_now'):
            press = e.pos
            take_start = rc.start_pos
            self.stop()                                  # a felvétel lezárul (új alsáv)
            target = max(0, press - int(self.punch_back() * pr.rate))
            if take_start is not None:
                target = max(target, take_start)
            ti = next(ti for ti, t in enumerate(pr.tracks) if t.armed)
            target = self._nearest_pause(ti, target)
        else:
            if e.playing:
                self.stop()
            target = e.pos
        old_in, old_out = self.auto_in, self.auto_out
        pr.loc_l = target
        self.auto_in, self.auto_out = True, False
        e.pos = target
        try:
            self.record()
        finally:
            self.auto_in, self.auto_out = old_in, old_out
        self.status.setText(T('Punch and roll: előfutás, a felvétel itt indul: %s') % tc(target, pr.rate))
        self.refresh()

    def _nearest_pause(self, ti, s):
        """A legcsendesebb 60 ms-os hely s környékén (−1,2 s … +0,3 s), hogy a vágás szünetbe essen."""
        pr = self.project
        a, b = max(0, s - int(pr.rate * 1.2)), s + int(pr.rate * 0.3)
        try:
            import speech
            x = speech.track_audio(pr, ti, a, b, sr=pr.rate)
        except Exception:
            return s
        if len(x) < pr.rate // 10:
            return s
        w = int(pr.rate * 0.06)
        e2 = np.convolve(x * x, np.ones(w) / w, 'valid')
        if not len(e2):
            return s
        dist = np.abs(np.arange(len(e2)) + w // 2 - (s - a)) / pr.rate      # közelebbi szünet előnyben
        k = int(np.argmin(10 * np.log10(e2 + 1e-12) + dist * 6))
        return a + k + w // 2

    def pause_dialog(self):
        if not self.project.tracks:
            return
        self.stop()
        tools.PauseDialog(self).exec()

    def set_room_tone_sel(self):
        sel = self.selected()
        if len(sel) != 1:
            QMessageBox.information(self, APP, T('Jelölj ki egyetlen szegmenst, ami csak szobahangot tartalmaz (zaj, beszéd nélkül).')); return
        p = sel[0][1]
        self.project.room_tone = dict(path=p.path, src=p.src, length=p.length)
        self.project.changed()
        self.status.setText(T('Szobahang beállítva: %s, %.1f s') % (p.name, p.length / self.project.rate))

    def set_room_tone_lr(self):
        pr = self.project
        ti = self.view.cur_track
        if pr.loc_r <= pr.loc_l or not (0 <= ti < len(pr.tracks)):
            QMessageBox.information(self, APP, T('Állítsd az L–R lokátorokat a szobahangra (az aktuális sávon).')); return
        hit = [p for p in pr.tracks[ti].parts if not p.off and p.pos <= pr.loc_l and p.end >= pr.loc_r]
        if not hit:
            QMessageBox.information(self, APP, T('Az L–R tartományt egyetlen szegmensnek kell lefednie az aktuális sávon.')); return
        p = hit[0]
        pr.room_tone = dict(path=p.path, src=p.src + pr.loc_l - p.pos, length=pr.loc_r - pr.loc_l)
        pr.changed()
        self.status.setText(T('Szobahang beállítva: %.1f s (%s)') % ((pr.loc_r - pr.loc_l) / pr.rate, p.name))

    def fill_room_tone(self):
        pr = self.project
        if not pr.room_tone:
            QMessageBox.information(self, APP, T('Előbb állíts be szobahangot (Eszközök menü).')); return
        ti = self.view.cur_track
        if not (0 <= ti < len(pr.tracks)):
            return
        a, b = (pr.loc_l, pr.loc_r) if pr.loc_r > pr.loc_l else (0, export.project_end(pr))
        pr.checkpoint()
        n = tools.fill_room_tone(pr, ti, a, b)
        pr.changed(); self.refresh()
        self.status.setText(T('%d hézag kitöltve szobahanggal a(z) %d. sávon.') % (n, ti + 1))

    def _tts_fix(self, ti, part, text):
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(self, APP, T('A mondat szövege (így mondja ki – pl. számok betűvel, idegen név kiejtés szerint):'), text=text)
        if ok and t.strip():
            tools.tts_regen(self, ti, part, t.strip())

    def match_dialog(self):
        if not self.selected():
            QMessageBox.information(self, APP, T('Jelöld ki az illesztendő szegmens(eke)t (pl. a javítófelvételt).')); return
        tools.MatchDialog(self).exec()

    def tts_dialog(self):
        tools.TtsDialog(self).exec()

    def speech_dialog(self):
        import speech
        if not speech.available():
            QMessageBox.information(self, APP, T(
                'A beszédfelismerő (faster-whisper) nincs telepítve.\n\n'
                'Pythonos indításnál a SoundPicture.bat telepíti; a portable változatnál futtasd újra a Keszits_exe.bat-ot, '
                'az beleteszi. Első használatkor a kiválasztott modellt letölti az internetről (0,5–3 GB).'))
            return
        if not self.project.tracks:
            return
        if self.textwin is None or not self.textwin.path:
            QMessageBox.information(self, APP, T('Előbb nyisd meg a szöveget a szövegablakban (T).')); return
        tools.SpeechDialog(self).exec()

    # ---------- szövegablak
    def _text_window(self):
        if self.textwin is None:
            self.textwin = textdoc.TextWindow(self)
        return self.textwin

    def open_text(self, path=None):
        tw = self._text_window()
        if path:
            tw.load(path)
        else:
            tw.show(); tw.raise_(); tw.activateWindow()
            tw.open_dialog()

    def toggle_text(self):
        tw = self._text_window()
        if tw.isVisible():
            tw.hide(); return
        doc = getattr(self.project, 'text_doc', None)
        if doc and os.path.isfile(doc) and tw.path != os.path.abspath(doc):
            if tw.load(doc):
                return
        tw.show(); tw.raise_(); tw.activateWindow()

    def export_dawproject(self):
        pr = self.project
        if not pr.tracks:
            return
        src = getattr(pr, 'arr_target', None) or pr.path or pr.source
        d = os.path.splitext(src)[0] + '.dawproject' if src else os.path.join(self.settings.value('last_dir', ''), 'SoundPicture.dawproject')
        p, _ = QFileDialog.getSaveFileName(self, T('DAWproject export'), d, 'DAWproject (*.dawproject)')
        if not p:
            return
        if not p.lower().endswith('.dawproject'):
            p += '.dawproject'
        emb = QMessageBox.question(self, APP, T('Csomagoljam bele a hangfájlokat is?\n\nIgen: egyetlen, hordozható fájl (nagy lehet).\n'
                                                'Nem: a hangfájlokra csak hivatkozik (gyors; ugyanazon a gépen ajánlott).')) == QMessageBox.Yes
        try:
            r = dawproject.save_dawproject(pr, p, embed=emb)
        except Exception as e:
            QMessageBox.warning(self, APP, T('DAWproject export hiba:\n%s') % e); return
        msg = T('DAWproject mentve: %s (%d klip)') % (os.path.basename(p), r['clips'])
        if r['gain_lost']:
            msg += T(' – %d klip egyedi hangereje nem fér bele a formátumba') % r['gain_lost']
        self.status.setText(msg)

    def import_aaf_dialog(self):
        if not self.confirm_discard():
            return
        d = self.settings.value('last_dir', '')
        p, _ = QFileDialog.getOpenFileName(self, T('Importálás'), d, T('AAF, DAWproject, Pro Tools (*.aaf *.AAF *.dawproject *.ptx *.ptf);;Minden fájl (*.*)'))
        if p:
            self.open_path(p)

    def import_video(self):
        d = self.settings.value('last_dir', '')
        flt = T('Videó (%s);;Minden fájl (*.*)') % ' '.join('*' + e for e in video.VIDEO_EXT)
        p, _ = QFileDialog.getOpenFileName(self, T('Videó importálása'), d, flt)
        if p:
            self.load_video(p)

    def load_video(self, p, offset=0):
        self.video.load(p, offset)
        self.project.dirty = True
        self.status.setText(T('Videó betöltve: %s – a videósáv húzásával mozgatható, V: videóablak · a hang kibontása…') % os.path.basename(p))
        self.refresh()
        self.extract_video_audio(p, offset)

    def extract_video_audio(self, p, offset):
        """Ha a videónak van hangja, WAV-ba bontja, és egy új sávra teszi a videóval egy vonalba."""
        pr = self.project
        folder = self.rec_folder()
        stem = ''.join(c if (c.isalnum() or c in '_-') else '_' for c in os.path.splitext(os.path.basename(p))[0]).strip('_') or 'video'
        n = 1
        while os.path.exists(os.path.join(folder, '%s_hang%s.wav' % (stem, '' if n == 1 else '_%d' % n))):
            n += 1
        out = os.path.join(folder, '%s_hang%s.wav' % (stem, '' if n == 1 else '_%d' % n))

        def done(path, frames, err):
            self._extractor = None
            if not path:
                msg = T('A videónak nincs hangja.') if (err and 'audio stream' in err) or not err else T('A videó hangja nem bontható ki: %s') % err
                self.status.setText(T('Videó betöltve: %s – %s') % (os.path.basename(p), msg)); return
            from model import Track
            pr.checkpoint()
            t = Track(T('%s (videó hang)') % stem[:12]); t.out = 'M'
            pr.tracks.append(t)
            name = (T('%s hang') % stem)[:23]
            off = pr.video['offset'] if pr.video else offset
            t.parts.append(Part(name, os.path.abspath(path), off, 0, frames))
            if pr.video is not None:
                pr.video['audio'] = os.path.abspath(path)
            self.analyze_peaks([path], T('Videó hangja egy új sávra került (%d. sáv) – a videóval együtt mozog.') % len(pr.tracks))
            self.status.setText(T('Videó hangja egy új sávra került (%d. sáv) – a videóval együtt mozog.  · hullámforma elemzése…') % len(pr.tracks))
            self.mixer_rebuild(); self.pool_refresh(); self.refresh()
        self._extractor = video.AudioExtractor(p, out, pr.rate, self.rec_fmt(), done)

    def move_video_to(self, new):
        """A videó áthelyezése; a belőle kibontott hangsáv vele együtt mozog."""
        pr = self.project
        if not pr.video:
            return
        new = max(0, int(new))
        d = new - pr.video['offset']
        pr.video['offset'] = new
        ap = pr.video.get('audio')
        if d and ap:
            k = audio.key(ap)
            for _, q in pr.all_parts():
                if q.path and audio.key(q.path) == k:
                    q.pos = max(0, q.pos + d)
            for t in pr.tracks:
                t.sort()
            pr.changed()
        pr.dirty = True
        self.video.sync(force=True)
        self.view.update(); self.update_title()

    def remove_video(self):
        self.video.unload()
        self.project.dirty = True
        self.refresh()

    def new_project(self):
        if not self.confirm_discard():
            return
        items = ['%d Hz' % r for r in audio.RATES]
        it, ok = QInputDialog.getItem(self, APP, T('Új projekt mintavételi frekvenciája:'), items, 1, False)
        if not ok:
            return
        pr = Project(audio.RATES[items.index(it)])
        self.engine.set_project(pr)
        self.project = pr
        self.view.sel.clear(); self.view.y0 = 0; self.view.cur_track = 0
        self.view.zoom_all(); self.mixer_rebuild(); self.video.from_project()
        self.status.setText(T('Új projekt, %d Hz. Mentés: Ctrl+S (ARR) – az első mentéskor kérdezi a helyét.') % pr.rate)
        self.refresh()

    def insert_files(self, paths, ti, pos, new_track=False):
        """Hangfájlok beszúrása egymás után a megadott pozíciótól. new_track: új sávot nyit nekik
        (a sáv a Master kimenetre szól, így azonnal hallható), és kiszámolja a hullámformát."""
        from model import Track
        pr = self.project
        ok, bad = [], []
        for p in paths:
            af = audio.get_file(p)
            (ok if af else bad).append((p, af))
        if not ok:
            if bad:
                QMessageBox.warning(self, APP, T('Nem olvasható WAV fájl:\n') + '\n'.join(p for p, _ in bad))
            return
        if len(pr.tracks) >= 256 and (new_track or not pr.tracks):
            QMessageBox.warning(self, APP, T('Legfeljebb 256 sáv lehet.')); return
        adapted = ''
        rates = {af.rate for _, af in ok}
        if not any(True for _ in pr.all_parts()) and len(rates) == 1 and pr.rate not in rates:
            # üres projekt: a mintavétel igazodjon az első behúzott fájlhoz (különben rossz sebességgel szólna)
            self.engine.stop()
            pr.rate = rates.pop(); adapted = T('  · projekt mintavétel a fájlhoz igazítva: %g kHz') % (pr.rate / 1000)
            self.reconfigure_audio()
        pr.checkpoint()
        if new_track or not pr.tracks:
            t = Track(os.path.splitext(os.path.basename(ok[0][0]))[0][:23])
            t.out = 'M'; t.pan = 0.0; t.gain = 1.0
            pr.tracks.append(t)
            ti = len(pr.tracks) - 1
        ti = max(0, min(ti if ti is not None else 0, len(pr.tracks) - 1))
        new = set()
        for p, af in ok:
            name = os.path.splitext(os.path.basename(p))[0][:23]
            part = Part(name, os.path.abspath(p), pos, 0, af.frames)
            pr.tracks[ti].parts.append(part); new.add(part.id)
            pos += af.frames
        pr.tracks[ti].sort()
        self.view.sel = new
        self.view.cur_track = ti
        # a sáv legyen látható
        v = self.view
        y = v.y_of(ti)
        if y < RULER_H or y + v.h(ti) > v.height():
            v.y0 = max(0, v.offsets()[0][ti] - (v.height() - RULER_H) // 2)
        mism = [os.path.basename(p) for p, af in ok if af.rate != pr.rate]
        notes = []
        if mism:
            notes.append(T('FIGYELEM: eltérő mintavétel (%s) – más sebességgel szól') % ', '.join(mism))
        if audio.any_solo(pr) and not pr.tracks[ti].solo:
            notes.append(T('szóló be van kapcsolva egy másik sávon, ezért ez most nem hallható'))
        msg = T('Beszúrva: %d fájl a(z) %d. sávra (Master kimenet)%s%s') % (len(ok), ti + 1, adapted, ('  — ' + '; '.join(notes)) if notes else '')
        self.status.setText(msg + T('  · hullámforma elemzése…'))
        self.analyze_peaks([p for p, _ in ok], msg)
        self.mixer_rebuild(); self.pool_refresh(); self.refresh()

    def analyze_peaks(self, paths, done_msg=''):
        """Hullámforma kiszámolása háttérben; amint kész, kirajzolja."""
        errs = []

        def run():
            for p in paths:
                try:
                    if audio.peaks(p) is None:
                        errs.append(os.path.basename(p))
                except Exception as ex:
                    errs.append('%s (%s)' % (os.path.basename(p), ex))
        th = threading.Thread(target=run, daemon=True)
        th.start()
        t = QTimer(self)

        def poll():
            self.view.update()
            if not th.is_alive():
                t.stop()
                if errs:
                    self.status.setText(T('A hullámforma nem készült el: ') + ', '.join(errs))
                elif done_msg and self.status.text().endswith(T('hullámforma elemzése…')):
                    self.status.setText(done_msg)
        t.timeout.connect(poll); t.start(250)
        self._peak_timers = [x for x in getattr(self, '_peak_timers', []) if x.isActive()] + [t]

    def pool_refresh(self):
        if self.pool.isVisible():
            self.pool.refresh()

    def _pool_vis(self, vis):
        try:
            if self.isVisible():
                self.settings.setValue('pool_visible', '1' if vis else '0')
        except RuntimeError:
            pass

    def toggle_pool(self):
        self.pool.setVisible(not self.pool.isVisible())
        if self.pool.isVisible():
            self.pool.refresh()

    def mixer_sync(self):
        mw = getattr(self, 'mixer_win', None)
        if mw is not None:
            mw.sync()

    # ---------- pluginok (insert)
    def vst3_dirs(self):
        v = str(self.settings.value('vst3_dirs', '') or '')
        return [d for d in v.split(';') if d.strip()] or list(fx.DEFAULT_DIRS)

    def set_vst3_dirs(self):
        t, ok = QInputDialog.getMultiLineText(self, APP, T('VST3 plugin mappák (soronként egy):'), '\n'.join(self.vst3_dirs()))
        if ok:
            self.settings.setValue('vst3_dirs', ';'.join(l.strip() for l in t.splitlines() if l.strip()))
            self._vst3 = None

    def vst3_list(self, rescan=False):
        if rescan or getattr(self, '_vst3', None) is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._vst3 = fx.scan_vst3(self.vst3_dirs())
            finally:
                QApplication.restoreOverrideCursor()
        return self._vst3

    def insert_menu(self, slots, k, strip):
        from PySide6.QtWidgets import QMenu
        if not fx.available():
            QMessageBox.warning(self, APP, T('A pluginokhoz a pedalboard csomag kell.\nIndítsd újra a SoundPicture.bat-tal, az telepíti.\n\n%s') % fx.IMPORT_ERROR)
            return
        m = QMenu(self)
        cur = slots[k]
        if cur is not None:
            a_ed = m.addAction(T('Plugin saját ablaka') if cur.kind == 'vst3' else T('Beállítások')); a_ed.triggered.connect(lambda: self.open_editor(cur))
            if cur.kind == 'vst3':
                m.addAction(T('Paraméterek a SoundPicture ablakában (mozgatható, nem állítja meg a programot)')).triggered.connect(
                    lambda: self.open_param_window(cur))
            a_by = m.addAction('Bypass'); a_by.setCheckable(True); a_by.setChecked(cur.bypass)
            a_by.triggered.connect(lambda on: self._set_bypass(cur, on))
            a_rm = m.addAction(T('Eltávolítás')); a_rm.triggered.connect(lambda: self._set_slot(slots, k, None))
            m.addSeparator()
        mb = m.addMenu(T('Beépített effekt'))
        for ident, (label, _c, _p) in fx.BUILTIN.items():
            a = mb.addAction(label); a.triggered.connect(lambda _=False, ident=ident: self._load_slot(slots, k, fx.Slot('builtin', ident)))
        mv = m.addMenu('VST3 plugin')
        lst = self.vst3_list()
        if not lst:
            na = mv.addAction(T('(nincs VST3 a megadott mappákban)')); na.setEnabled(False)
        for path in lst:
            a = mv.addAction(os.path.splitext(os.path.basename(path))[0])
            a.setToolTip(path)
            a.triggered.connect(lambda _=False, path=path: self._choose_vst3(slots, k, path))
        mv.addSeparator()
        mv.addAction(T('Újrakeresés')).triggered.connect(lambda: self.vst3_list(rescan=True))
        mv.addAction(T('VST3 mappák…')).triggered.connect(self.set_vst3_dirs)
        m.exec(strip.ins_btns[k].mapToGlobal(strip.ins_btns[k].rect().bottomLeft()))

    def _choose_vst3(self, slots, k, path):
        names = fx.plugin_names(path)
        name = None
        if len(names) > 1:
            name, ok = QInputDialog.getItem(self, APP, T('Melyik plugin ebből a fájlból?'), names, 0, False)
            if not ok:
                return
        elif names:
            name = names[0]
        self._load_slot(slots, k, fx.Slot('vst3', (path, name)))

    def _load_slot(self, slots, k, slot):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok = slot.load()
        finally:
            QApplication.restoreOverrideCursor()
        if not ok:
            QMessageBox.warning(self, APP, T('A plugin nem tölthető be:\n%s\n\n%s') % (slot.name, slot.error)); return
        self._set_slot(slots, k, slot)
        self.open_editor(slot)

    def _set_slot(self, slots, k, slot):
        slots[k] = slot
        self.project.changed()
        self.mixer_sync(); self.refresh()

    def _set_bypass(self, slot, on):
        slot.bypass = on
        self.project.changed(); self.mixer_sync()

    def open_editor(self, slot):
        if slot.plugin is None:
            return
        if slot.kind == 'builtin':
            d = BuiltinFxDialog(self, slot); d.setModal(False); d.show()
            self._fx_windows = [w for w in getattr(self, '_fx_windows', []) if w.isVisible()] + [d]
            return
        self.open_native_editor(slot)

    def open_param_window(self, slot):
        if slot.plugin is None:
            return
        w = ParamWindow(self, slot); w.show()
        self._fx_windows = [x for x in getattr(self, '_fx_windows', []) if x.isVisible()] + [w]

    def open_native_editor(self, slot):
        self.status.setText(T('%s ablaka nyitva – a lejátszás megy, a SoundPicture a plugin ablakának bezárásáig vár.') % slot.name)
        QApplication.processEvents()
        fx.fix_editor_window()          # címsor + képernyőre hozás, hogy mozgatható legyen
        try:
            slot.plugin.show_editor()
        except Exception as e:
            QMessageBox.warning(self, APP, T('A plugin ablaka nem nyitható meg:\n%s') % e)
        slot.snapshot_state()
        self.project.dirty = True
        self.status.setText('')
        self.refresh()

    # ---------- időnyújtás
    def stretch_part(self, pid, edge, new_pos, new_len):
        pr = self.project
        ti, p = pr.find(pid)
        if p is None or new_len < 64:
            return
        af = audio.get_file(p.path)
        if af is None:
            return
        if not fx.available():
            QMessageBox.warning(self, APP, T('Az időnyújtáshoz a pedalboard csomag kell.\nIndítsd újra a SoundPicture.bat-tal, az telepíti.')); return
        folder = self.rec_folder()
        stem = ''.join(c if (c.isalnum() or c in '_-') else '_' for c in p.name).strip('_') or 'stretch'
        n = 1
        while os.path.exists(os.path.join(folder, '%s_ts%03d.wav' % (stem, n))):
            n += 1
        out = os.path.join(folder, '%s_ts%03d.wav' % (stem, n))
        fmt = self.rec_fmt()
        src, ln, rate = p.src, p.length, af.rate

        def work():
            x = af.read(src, ln)
            y = fx.time_stretch(x, rate, new_len)
            w = audio.WavWriter(out, rate, fmt, y.shape[1])
            w.write(y if y.shape[1] > 1 else y[:, 0]); w.close()
            return out

        def done(path, err):
            if err:
                QMessageBox.warning(self, APP, T('Időnyújtási hiba:\n%s') % err); return
            tj, q = pr.find(pid)
            if q is None:
                return
            pr.checkpoint()
            q.path, q.src, q.length, q.pos = path, 0, new_len, new_pos
            pr.tracks[tj].sort()
            audio.forget(path)
            threading.Thread(target=lambda: audio.peaks(path), daemon=True).start()
            QTimer.singleShot(500, self.view.update)
            self.status.setText(T('Időnyújtás kész: %.1f%% → %s') % (100.0 * new_len / ln, os.path.basename(path)))
            self.pool_refresh(); self.refresh()
        self.run_bg(work, done, T('Időnyújtás (%.1f%%)…') % (100.0 * new_len / ln))

    # ---------- keverő
    def show_mixer(self, width=None, toggle=False):
        mw = getattr(self, 'mixer_win', None)
        if mw is None:
            mw = self.mixer_win = MixerWindow(self)
        if toggle and mw.isVisible() and (width is None or width == mw.strip_w):
            mw.hide(); return
        if width and width != mw.strip_w:
            mw.set_width(width)
        mw.show(); mw.raise_()
        if self.engine.inputs:
            try:
                self.engine.ensure_open()       # bemenetfigyelés
            except Exception as ex:
                self.status.setText(T('Hangkártya: %s') % ex)
        self.activateWindow()

    def mixer_rebuild(self):
        mw = getattr(self, 'mixer_win', None)
        if mw is not None:
            mw.rebuild()

    def reconfigure_audio(self):
        e = self.engine
        if e.stream is not None and e._cfg != e.config_key():
            try:
                e.open()
            except Exception as ex:
                self.status.setText(T('Hangkártya: %s') % ex)

    # ---------- ARR mentés
    def save_arr(self):
        pr = self.project
        target = getattr(pr, 'arr_target', None)
        if not target:
            return self.save_arr_as()
        if not getattr(pr, 'arr_confirmed', False):
            r = QMessageBox.question(self, APP, T(('Felülírjam ezt az ARR-t?\n%s\n\n(Az előző változat .bak néven megmarad.)'
                                     '\nNem = mentés más néven')) % target,
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                return False
            if r == QMessageBox.No:
                return self.save_arr_as()
            pr.arr_confirmed = True
        return self.write_arr(target)

    def save_arr_as(self):
        pr = self.project
        if getattr(pr, 'arr_suggest', None):
            d = pr.arr_suggest
        elif pr.source and pr.source.lower().endswith('.arr'):
            d = os.path.splitext(pr.source)[0] + '_soundpicture.ARR'
        else:
            d = os.path.splitext(pr.path or 'projekt')[0] + '.ARR'
        p, _ = QFileDialog.getSaveFileName(self, T('ARR mentése (Soundscape 7.2)'), d, 'Soundscape ARR (*.ARR *.arr)')
        if not p:
            return False
        if not p.lower().endswith('.arr'):
            p += '.ARR'
        return self.write_arr(p)

    def write_arr(self, p):
        pr = self.project
        muted = sum(1 for _, q in pr.all_parts() if q.muted)
        if len(pr.tracks) > 256 and any(t.parts for t in pr.tracks[256:]):
            QMessageBox.warning(self, APP, T('A Soundscape legfeljebb 256 sávot kezel.')); return False
        try:
            if os.path.exists(p):
                import shutil
                shutil.copy2(p, p + '.bak')
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                n = arrio.save_arr(pr, p, log=self._log_status)
            finally:
                QApplication.restoreOverrideCursor()
            pr.arr_target = p; pr.arr_confirmed = True
            pr.save(os.path.splitext(p)[0] + '.hkp')      # a keverő és a markerek a társ-fájlban
        except Exception as e:
            QMessageBox.critical(self, APP, T('ARR mentési hiba:\n%s') % e); return False
        msg = T('ARR mentve: %s (%d szegmens)') % (p, n)
        if muted:
            msg += T(' — %d némított szegmens nem került az ARR-be (a .hkp-ben megvan)') % muted
        if getattr(pr, 'last_split', 0):
            msg += T(' — %d sztereó sáv két mono sávként (a Soundscape mono sávokkal dolgozik; a SoundPicture a .hkp-ből sztereóként nyitja)') % pr.last_split
        self.status.setText(msg); self.refresh()
        return True

    # ---------- beállítások
    def device_by_name(self, name):
        if not name:
            return None
        try:
            for i, n in audio.list_devices():
                if n == name:
                    return i
        except Exception:
            pass
        return None

    def default_device(self):
        try:
            for i, name in audio.list_devices():
                if 'ASIO' in name:
                    return i
        except Exception:
            pass
        return None

    def choose_device(self):
        AudioSetupDialog(self).exec()
        self.mixer_rebuild()
        self.refresh()

    def save_audio_settings(self):
        e = self.engine
        try:
            name = dict(audio.list_devices()).get(e.device, '')
        except Exception:
            name = ''
        st = self.settings
        st.setValue('device_name', name)
        st.setValue('blocksize', e.blocksize)
        st.setValue('master_out', '%d,%d' % tuple(e.mixer.master_out))
        st.setValue('inputs', ','.join(str(i) for i in e.inputs))

    def load_audio_settings(self):
        st, e = self.settings, self.engine
        e.device = self.device_by_name(st.value('device_name', '')) or self.default_device()
        try:
            e.blocksize = int(st.value('blocksize', 0) or 0)
            mo = [int(x) for x in str(st.value('master_out', '0,1')).split(',')]
            e.mixer.master_out = (mo[0], mo[1])
            e.inputs = [int(x) for x in str(st.value('inputs', '') or '').split(',') if x.strip()]
        except Exception:
            pass
        self.load_talkback()

    # ---------- talkback
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.KeyPress, QEvent.KeyRelease) and ev.key() in (Qt.Key_Period, Qt.Key_Delete, Qt.Key_Comma) \
                and ev.modifiers() & Qt.KeypadModifier:
            if ev.isAutoRepeat():
                return True
            if self.talkback_ready():
                self.engine.tb_ptt = (t == QEvent.KeyPress)
                if self.engine.tb_ptt:
                    try:
                        self.engine.ensure_open()
                    except Exception:
                        pass
                return True
        return False

    def load_talkback(self):
        st, e = self.settings, self.engine
        try:
            ti = st.value('tb/input', '')
            e.tb_input = int(ti) if str(ti) not in ('', 'None') else None
            e.tb_outs = tuple(int(x) for x in str(st.value('tb/outs', '') or '').split(',') if x.strip())
            e.tb_gain = 10 ** (float(st.value('tb/gain_db', 0.0)) / 20)
            e.tb_play = str(st.value('tb/play', '0')) == '1'
            e.tb_enabled = str(st.value('tb/on', '0')) == '1' and e.tb_input is not None and bool(e.tb_outs)
        except Exception:
            e.tb_enabled = False

    def talkback_ready(self):
        e = self.engine
        return e.tb_input is not None and bool(e.tb_outs)

    def toggle_talkback(self, on=None):
        e = self.engine
        if not self.talkback_ready():
            self.b_tb.setChecked(False)
            self.talkback_dialog(); return
        e.tb_enabled = (not e.tb_enabled) if on is None else bool(on)
        self.settings.setValue('tb/on', '1' if e.tb_enabled else '0')
        self.b_tb.setChecked(e.tb_enabled)
        if e.tb_enabled:
            try:
                e.ensure_open()
            except Exception as ex:
                self.status.setText(T('Hangkártya: %s') % ex)
        self.status.setText(T('Talkback: %s') % (T('be – szól, ha áll a felvétel') if e.tb_enabled else T('ki')))

    def talkback_dialog(self):
        from PySide6.QtWidgets import QDialog, QGridLayout, QDialogButtonBox, QCheckBox, QDoubleSpinBox, QComboBox
        e, st = self.engine, self.settings
        d = QDialog(self); d.setWindowTitle(T('Talkback'))
        g = QGridLayout(d)
        info = QLabel(T('A rendező mikrofonja (a hangkártya egyik bemenete) a színész fejhallgató-kimenetére megy, '
                        'amikor áll a felvétel. Felvétel alatt mindig némít. Nyomva tartott Num , (tizedesjel): mindig szól (push-to-talk).'))
        info.setWordWrap(True); g.addWidget(info, 0, 0, 1, 2)
        ins, outs = self.in_names(), self.out_names()
        g.addWidget(QLabel(T('Talkback-mikrofon (bemenet):')), 1, 0)
        cb_in = QComboBox()
        for i, n in enumerate(ins):
            cb_in.addItem(n, i)
        if e.tb_input is not None and e.tb_input < len(ins):
            cb_in.setCurrentIndex(e.tb_input)
        g.addWidget(cb_in, 1, 1)
        g.addWidget(QLabel(T('A színész fejhallgatója (kimenet):')), 2, 0)
        cb_out = QComboBox()
        for i in range(0, len(outs) - 1, 2):
            cb_out.addItem('%s + %s' % (outs[i], outs[i + 1]), (i, i + 1))
        for i, n in enumerate(outs):
            cb_out.addItem(n, (i,))
        want = tuple(e.tb_outs)
        if not want:                                       # alapból az első fejhallgató-kimenet (Apollo: HP 1 L / R)
            import re as _re
            hp = [i for i, n in enumerate(outs) if _re.search(r'\b(HP|PHONES?|HEADPHONES?)\s*1\b', n, _re.I)]
            if len(hp) >= 2:
                want = (hp[0], hp[1])
            elif hp:
                want = (hp[0],)
        for i in range(cb_out.count()):
            if tuple(cb_out.itemData(i)) == want:
                cb_out.setCurrentIndex(i)
        g.addWidget(cb_out, 2, 1)
        g.addWidget(QLabel(T('Szint:')), 3, 0)
        sp = QDoubleSpinBox(); sp.setRange(-40, 12); sp.setSuffix(' dB'); sp.setSingleStep(1)
        sp.setValue(float(st.value('tb/gain_db', 0.0))); g.addWidget(sp, 3, 1)
        cb_play = QCheckBox(T('Lejátszás közben is szóljon (felvétel alatt soha)')); cb_play.setChecked(e.tb_play)
        g.addWidget(cb_play, 4, 1)
        cb_on = QCheckBox(T('Talkback bekapcsolva')); cb_on.setChecked(e.tb_enabled or not self.talkback_ready())
        g.addWidget(cb_on, 5, 1)
        note = QLabel(T('Ha a kimenet a hangkártya saját keverőjében (pl. UA Console) is a fejhallgatóra van kötve, ott ne legyen egyszerre bekapcsolva a mikrofon monitorozása, különben duplán szól.'))
        note.setWordWrap(True); note.setStyleSheet('color:#8a929c'); g.addWidget(note, 6, 0, 1, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); g.addWidget(bb, 7, 0, 1, 2)
        if d.exec() != QDialog.Accepted:
            return
        st.setValue('tb/input', cb_in.currentData())
        st.setValue('tb/outs', ','.join(str(x) for x in cb_out.currentData()))
        st.setValue('tb/gain_db', sp.value())
        st.setValue('tb/play', '1' if cb_play.isChecked() else '0')
        st.setValue('tb/on', '1' if cb_on.isChecked() else '0')
        self.load_talkback()
        self.b_tb.setChecked(e.tb_enabled)
        try:
            e.ensure_open()
        except Exception as ex:
            QMessageBox.warning(self, APP, T('A hangkártya nem indítható:\n%s') % ex)

    def out_names(self):
        try:
            if self.engine.device is not None:
                return audio.channel_names(self.engine.device)[1]
        except Exception:
            pass
        return [T('Ki %d') % (i + 1) for i in range(16)]

    def in_names(self):
        try:
            if self.engine.device is not None:
                return audio.channel_names(self.engine.device)[0]
        except Exception:
            pass
        return [T('Be %d') % (i + 1) for i in range(16)]

    def show_keys(self):
        QMessageBox.information(self, T('Billentyűk'), KEYS_HELP)

    def closeEvent(self, e):
        if not self.confirm_discard():
            e.ignore(); return
        self.engine.stop(); self.engine.close()
        if self.textwin is not None:
            self.textwin.close()
        try:
            self.settings.setValue('win_geometry', self.saveGeometry())
            self.settings.setValue('win_state', self.saveState())
        except Exception:
            pass
        e.accept()


# =====================================================================================
import math
from PySide6.QtWidgets import QDial, QSlider, QScrollArea, QCheckBox


def db_of(g):
    return 20 * math.log10(g) if g > 1e-6 else -120.0


def pan_text(p):
    v = int(round(p * 100))
    return 'C' if v == 0 else ('L%d' % -v if v < 0 else 'R%d' % v)


class Meter(QWidget):
    def __init__(self):
        super().__init__()
        self.v = 0.0; self.hold = 0.0
        self.setFixedWidth(8)

    def set(self, v):
        self.v = max(v, self.v * 0.8)
        self.hold = max(self.hold * 0.995, self.v)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#0b0d10'))
        h = self.height()
        y = lambda v: h - h * max(0.0, min(1.0, (db_of(v) + 60) / 66))
        top = y(self.v)
        col = QColor('#e04848') if self.v >= 1.0 else QColor('#e0c040') if self.v > 0.5 else QColor('#58c060')
        p.fillRect(QRectF(1, top, self.width() - 2, h - top), col)
        p.fillRect(QRectF(1, y(self.hold), self.width() - 2, 2), QColor('#ffffff'))


class Strip(QWidget):
    """Csatornasáv: panoráma (folyamatos), fader dB-ben, M / S, szintjelző."""

    def __init__(self, mixer, ti, master=False):
        super().__init__()
        self.mx, self.ti, self.master = mixer, ti, master
        self.setFixedWidth(mixer.strip_w)
        v = QVBoxLayout(self); v.setContentsMargins(2, 2, 2, 2); v.setSpacing(2)
        self.lab = QLabel('MASTER' if master else str(ti + 1)); self.lab.setAlignment(Qt.AlignCenter)
        self.lab.setStyleSheet('color:#ffd27a;font-weight:bold;' if master else 'color:#dfe5ec;font-weight:bold;')
        v.addWidget(self.lab)
        self.ins_btns = []
        for k in range(fx.N_INSERTS):
            b = QPushButton('·'); b.setFocusPolicy(Qt.NoFocus); b.setFixedHeight(18)
            b.setMinimumWidth(10); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, k=k: self.mx.win.insert_menu(self.slots(), k, self))
            v.addWidget(b); self.ins_btns.append(b)
        self.dial = QDial(); self.dial.setRange(-100, 100); self.dial.setNotchesVisible(True)
        self.dial.setFixedSize(min(48, mixer.strip_w - 10), min(48, mixer.strip_w - 10)); self.dial.setFocusPolicy(Qt.NoFocus)
        self.dial.setToolTip(T('Panoráma (dupla kattintás: közép)'))
        self.pan_lab = QLabel('C'); self.pan_lab.setAlignment(Qt.AlignCenter); self.pan_lab.setStyleSheet('color:#7fd3ff;')
        if not master:
            v.addWidget(self.dial, 0, Qt.AlignHCenter); v.addWidget(self.pan_lab)
            self.dial.valueChanged.connect(self.on_pan)
            self.dial.mouseDoubleClickEvent = lambda e: self.dial.setValue(0)
        mid = QHBoxLayout(); mid.setSpacing(2)
        self.fader = QSlider(Qt.Vertical); self.fader.setRange(-600, 120); self.fader.setFocusPolicy(Qt.NoFocus)
        self.fader.setToolTip(T('Hangerő (dupla kattintás: 0 dB)'))
        self.fader.valueChanged.connect(self.on_fader)
        self.fader.mouseDoubleClickEvent = lambda e: self.fader.setValue(0)
        self.meter = Meter()
        mid.addWidget(self.fader); mid.addWidget(self.meter)
        v.addLayout(mid, 1)
        self.db_lab = QLabel('0.0'); self.db_lab.setAlignment(Qt.AlignCenter); self.db_lab.setStyleSheet('color:#ffb000;')
        v.addWidget(self.db_lab)
        from PySide6.QtWidgets import QComboBox
        self.cb_out = QComboBox(); self.cb_out.setFocusPolicy(Qt.NoFocus)
        self.cb_out.setStyleSheet('QComboBox{background:#323945;font-size:7pt;padding:0 2px;}')
        self.cb_out.setFixedWidth(mixer.strip_w - 4)
        names = mixer.win.out_names()
        if master:
            for k in range(0, len(names) - 1, 2):
                self.cb_out.addItem('%d-%d' % (k + 1, k + 2), (k, k + 1))
                self.cb_out.setItemData(self.cb_out.count() - 1, '%s + %s' % (names[k], names[k + 1]), Qt.ToolTipRole)
        else:
            self.cb_out.addItem('Master', 'M')
            for k in range(0, len(names) - 1, 2):
                self.cb_out.addItem('%d-%d' % (k + 1, k + 2), (k, k + 1))
                self.cb_out.setItemData(self.cb_out.count() - 1, '%s + %s' % (names[k], names[k + 1]), Qt.ToolTipRole)
            for k in range(len(names)):
                self.cb_out.addItem('%d' % (k + 1), (k,))
                self.cb_out.setItemData(self.cb_out.count() - 1, names[k], Qt.ToolTipRole)
        self.cb_out.setToolTip(T('Kimenet'))
        self.cb_out.currentIndexChanged.connect(self.on_out)
        v.addWidget(self.cb_out)
        if not master:
            row = QHBoxLayout(); row.setSpacing(2)
            self.b_m = QPushButton('M'); self.b_s = QPushButton('S'); self.b_r = QPushButton('R')
            self.b_r.setToolTip(T('Felvételre élesítés (Num *)'))
            for b, c in ((self.b_m, '#e05555'), (self.b_s, '#e0c040'), (self.b_r, '#ff3030')):
                b.setCheckable(True); b.setFocusPolicy(Qt.NoFocus); b.setFixedHeight(22); b.setMinimumWidth(10)
                b.setStyleSheet('QPushButton{padding:0px;} QPushButton:checked{background:%s;color:#000;}' % c)
                row.addWidget(b)
            self.b_m.clicked.connect(self.on_mute); self.b_s.clicked.connect(self.on_solo)
            self.b_r.clicked.connect(lambda: self.mx.win.arm(self.ti, self.b_r.isChecked()))
            v.addLayout(row)
            from PySide6.QtWidgets import QComboBox
            self.cb_in = QComboBox(); self.cb_in.setFocusPolicy(Qt.NoFocus)
            self.cb_in.setStyleSheet('QComboBox{background:#3a2a2a;font-size:7pt;padding:0 2px;}')
            self.cb_in.setFixedWidth(mixer.strip_w - 4); self.cb_in.setToolTip(T('Felvételi bemenet'))
            self.cb_in.addItem(T('Be: –'), None)
            inames = mixer.win.in_names()
            iname = lambda c: inames[c] if c < len(inames) else ''
            if mixer.win.project.tracks[ti].stereo:
                for ch in mixer.win.input_pairs():
                    self.cb_in.addItem(T('Be %d+%d') % (ch + 1, ch + 2), ch)
                    self.cb_in.setItemData(self.cb_in.count() - 1, '%s + %s' % (iname(ch), iname(ch + 1)), Qt.ToolTipRole)
            else:
                for ch in mixer.win.engine.inputs:
                    self.cb_in.addItem(T('Be %d') % (ch + 1), ch)
                    self.cb_in.setItemData(self.cb_in.count() - 1, iname(ch), Qt.ToolTipRole)
            self.cb_in.currentIndexChanged.connect(self.on_in)
            v.addWidget(self.cb_in)
        self.sync()

    def track(self):
        return self.mx.win.project.tracks[self.ti]

    def slots(self):
        return self.mx.win.project.master_inserts if self.master else self.track().inserts

    def sync_inserts(self):
        for k, b in enumerate(self.ins_btns):
            sl = self.slots()[k]
            if sl is None:
                b.setText('·'); b.setToolTip(T('Üres insert – kattints plugin betöltéséhez'))
                b.setStyleSheet('QPushButton{background:#20252c;color:#6f7a86;font-size:7pt;padding:0;border:1px solid #333a44;}')
            else:
                col = '#7a2a2a' if sl.plugin is None else ('#3a3f47' if sl.bypass else '#2f5d4a')
                b.setText(sl.name[:12]); b.setToolTip('%s%s%s' % (sl.name, '  (bypass)' if sl.bypass else '',
                                                                 (T('\nNem tölthető be: ') + sl.error) if sl.error else ''))
                b.setStyleSheet('QPushButton{background:%s;color:#e8eef4;font-size:7pt;padding:0;border:1px solid #4b5562;}' % col)

    def sync(self):
        pr = self.mx.win.project
        self.sync_inserts()
        for w in (self.dial, self.fader):
            w.blockSignals(True)
        self.cb_out.blockSignals(True)
        want = tuple(self.mx.win.engine.mixer.master_out) if self.master else self.track().out
        for k in range(self.cb_out.count()):
            d = self.cb_out.itemData(k)
            if (d == 'M' and want == 'M') or (d != 'M' and want != 'M' and tuple(d) == tuple(want)):
                self.cb_out.setCurrentIndex(k)
        self.cb_out.blockSignals(False)
        if self.master:
            g = pr.master
        else:
            t = self.track(); g = t.gain
            self.dial.setValue(int(round(t.pan * 100))); self.pan_lab.setText(pan_text(t.pan))
            self.b_m.setChecked(t.mute); self.b_s.setChecked(t.solo); self.b_r.setChecked(t.armed)
            self.cb_in.blockSignals(True)
            k = self.cb_in.findData(t.rec_in)
            self.cb_in.setCurrentIndex(k if k >= 0 else 0)
            self.cb_in.blockSignals(False)
        self.fader.setValue(int(round(max(-60.0, min(12.0, db_of(g))) * 10)))
        self.db_lab.setText('%+.1f' % db_of(g) if g > 1e-6 else '-inf')
        for w in (self.dial, self.fader):
            w.blockSignals(False)

    def on_pan(self, v):
        self.track().pan = v / 100.0
        self.pan_lab.setText(pan_text(v / 100.0))
        self.mx.changed()

    def on_fader(self, v):
        db = v / 10.0
        g = 0.0 if v <= -600 else 10 ** (db / 20)
        if self.master:
            self.mx.win.project.master = g
        else:
            self.track().gain = g
        self.db_lab.setText('%+.1f' % db if v > -600 else '-inf')
        self.mx.changed()

    def on_out(self, k):
        d = self.cb_out.itemData(k)
        if self.master:
            self.mx.win.engine.mixer.master_out = tuple(d)
            self.mx.win.save_audio_settings()
        else:
            self.track().out = 'M' if d == 'M' else tuple(d)
            self.dial.setEnabled(d == 'M' or len(d) == 2)
        self.mx.changed()
        self.mx.win.reconfigure_audio()

    def on_in(self, k):
        self.track().rec_in = self.cb_in.itemData(k)
        self.mx.win.project.changed(); self.mx.win.refresh()

    def on_mute(self):
        self.track().mute = self.b_m.isChecked(); self.mx.changed()

    def on_solo(self):
        t = self.track()
        if not (QApplication.keyboardModifiers() & Qt.ControlModifier):
            on = self.b_s.isChecked()
            for o in self.mx.win.project.tracks:
                o.solo = False
            t.solo = on
        else:
            t.solo = self.b_s.isChecked()
        self.mx.changed(); self.mx.sync()


class MixerWindow(QWidget):
    """Keverő ablak (Q: keskeny, X: széles csatornasávok)."""

    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setWindowTitle(T('SoundPicture – Keverő'))
        self.strip_w = 64
        self.all_tracks = False
        self.setStyleSheet('QWidget{background:#262b33;color:#dfe5ec;} QPushButton{background:#323945;border:1px solid #4b5562;}'
                           'QSlider::groove:vertical{background:#14171b;width:6px;border-radius:3px;}'
                           'QSlider::handle:vertical{background:#c8d0da;height:26px;margin:0 -9px;border-radius:2px;}'
                           'QDial{background:#3d6683;}')
        v = QVBoxLayout(self); v.setContentsMargins(4, 4, 4, 4)
        top = QHBoxLayout()
        self.cb_all = QCheckBox(T('Üres sávok is')); self.cb_all.setFocusPolicy(Qt.NoFocus)
        self.cb_all.toggled.connect(self.toggle_all)
        top.addWidget(self.cb_all); top.addStretch(1)
        v.addLayout(top)
        self.area = QScrollArea(); self.area.setWidgetResizable(True); self.area.setFocusPolicy(Qt.NoFocus)
        row = QHBoxLayout(); row.addWidget(self.area, 1)
        self.master_box = QHBoxLayout(); row.addLayout(self.master_box)
        v.addLayout(row, 1)
        self.strips = []
        self.master = None
        self.resize(900, 460)
        self.rebuild()
        self.timer = QTimer(self); self.timer.timeout.connect(self.meters); self.timer.start(50)

    def toggle_all(self, on):
        self.all_tracks = on; self.rebuild()

    def set_width(self, w):
        self.strip_w = w; self.rebuild()

    def rebuild(self):
        pr = self.win.project
        box = QWidget(); h = QHBoxLayout(box); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(3)
        self.strips = []
        self.in_meters = []
        ins = self.win.engine.inputs
        if ins:
            names = self.win.in_names()
            ib = QWidget(); ib.setStyleSheet('background:#1f242b;')
            iv = QVBoxLayout(ib); iv.setContentsMargins(3, 2, 3, 2)
            lab = QLabel(T('BEMENET')); lab.setStyleSheet('color:#9be37a;font-weight:bold;'); iv.addWidget(lab)
            row = QHBoxLayout(); row.setSpacing(4)
            for ch in ins:
                col = QVBoxLayout(); m = Meter(); m.setFixedWidth(10); col.addWidget(m, 1, Qt.AlignHCenter)
                l = QLabel(str(ch + 1)); l.setAlignment(Qt.AlignCenter)
                l.setToolTip(names[ch] if ch < len(names) else ''); col.addWidget(l)
                row.addLayout(col); self.in_meters.append((ch, m))
            iv.addLayout(row, 1)
            h.addWidget(ib)
        for ti, t in enumerate(pr.tracks):
            if (t.parts and not t.inactive) or t.armed or self.all_tracks:
                s = Strip(self, ti); self.strips.append(s); h.addWidget(s)
        h.addStretch(1)
        self.area.setWidget(box)
        if getattr(self, 'master', None) is not None:
            self.master.setParent(None); self.master.deleteLater()
        self.master = Strip(self, -1, master=True); self.master_box.addWidget(self.master)

    def sync(self):
        for s in self.strips + [self.master]:
            s.sync()

    def changed(self):
        self.win.project.changed()
        self.win.view.update(); self.win.update_title()

    def meters(self):
        if not self.isVisible():
            return
        lv = self.win.engine.mixer.levels
        playing = self.win.engine.playing
        for s in self.strips:
            s.meter.set(lv.get(s.ti, 0.0) if playing else 0.0)
        lv.clear()
        e = self.win.engine
        self.master.meter.set(getattr(e, 'master_level', 0.0) if playing else 0.0)
        e.master_level = 0.0
        lv = getattr(self.win, 'in_now', {})
        for ch, m in self.in_meters:
            m.set(lv.get(ch, 0.0))

    def keyPressEvent(self, e):
        if not self.win.handle_key(e):
            super().keyPressEvent(e)


# =====================================================================================
from PySide6.QtWidgets import QDockWidget, QTreeWidget, QTreeWidgetItem, QAbstractItemView, QMenu


class PoolTree(QTreeWidget):
    def mimeData(self, items):
        from PySide6.QtCore import QMimeData, QUrl
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(it.data(0, Qt.UserRole)) for it in items if it.data(0, Qt.UserRole)])
        return md


class FilePool(QDockWidget):
    """A projekt hangfájljai (jobb oldali ablak): a projekt hangfájl-mappái és a felvételi mappa.
    Dupla kattintás: beszúrás az aktuális sávra az aktuális pozícióhoz. Húzással is a sávokra tehető."""

    def __init__(self, win):
        super().__init__(T('Hangfájlok'), win)
        self.win = win
        self.setObjectName('pool')
        self.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetFloatable)
        box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(4, 4, 4, 4); v.setSpacing(4)
        row = QHBoxLayout()
        b1 = QPushButton(T('+ Mappa')); b1.setToolTip(T('Mappa hozzáadása…')); b1.clicked.connect(self.add_folder); b1.setFocusPolicy(Qt.NoFocus)
        b2 = QPushButton(T('Frissítés')); b2.clicked.connect(self.refresh); b2.setFocusPolicy(Qt.NoFocus)
        for b in (b1, b2):
            b.setMinimumWidth(10); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        row.addWidget(b1); row.addWidget(b2)
        v.addLayout(row)
        self.tree = PoolTree(); self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([T('Fájl'), T('Hossz'), T('Formátum')])
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setDragEnabled(True); self.tree.setDragDropMode(QAbstractItemView.DragOnly)
        self.tree.setRootIsDecorated(True); self.tree.setFocusPolicy(Qt.ClickFocus)
        self.tree.setColumnWidth(0, 200); self.tree.setColumnWidth(1, 64)
        self.tree.setMinimumWidth(40)
        self.tree.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.tree.itemDoubleClicked.connect(self.on_double)
        self.tree.itemClicked.connect(self.on_click)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        self.tree.setStyleSheet('QTreeWidget{background:#1d2127;color:#dfe5ec;border:none;} '
                                'QTreeWidget::item:selected{background:#3d6683;} QHeaderView::section{background:#2b313b;color:#aab4c0;border:none;padding:2px;}')
        v.addWidget(self.tree, 1)
        self.info = QLabel(); self.info.setStyleSheet('color:#7d8794;'); self.info.setWordWrap(True)
        self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.info.setMinimumWidth(10)
        v.addWidget(self.info)
        box.setMinimumWidth(60)
        self.setWidget(box)
        self.setMinimumWidth(70)
        self.extra = []

    def folders(self):
        pr = self.win.project
        ds = []
        rd = self.win.rec_folder(create=False)
        if rd:
            ds.append(rd)
        for _, p in pr.all_parts():
            if p.path:
                d = os.path.dirname(p.path)
                if d not in ds:
                    ds.append(d)
        for d in self.extra:
            if d not in ds:
                ds.append(d)
        out, seen = [], set()
        for d in ds:
            d = os.path.abspath(d)
            k = os.path.normcase(d)
            if k not in seen and os.path.isdir(d):
                seen.add(k); out.append(d)
        return out

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, T('Hangfájl-mappa'), self.folders()[0] if self.folders() else '')
        if d and d not in self.extra:
            self.extra.append(d); self.refresh()

    def refresh(self):
        pr = self.win.project
        used = {}
        for _, p in pr.all_parts():
            if p.path:
                used[os.path.normcase(os.path.abspath(p.path))] = used.get(os.path.normcase(os.path.abspath(p.path)), 0) + 1
        self.tree.clear()
        nfiles = 0
        bold = QFont(); bold.setBold(True)
        for d in self.folders():
            top = QTreeWidgetItem([d, '', ''])
            top.setForeground(0, QColor('#ffd27a'))
            top.setFlags(top.flags() & ~Qt.ItemIsDragEnabled)
            try:
                names = sorted(f for f in os.listdir(d) if f.lower().endswith(audio.AUDIO_EXT))
            except OSError:
                names = []
            for f in names:
                path = os.path.join(d, f)
                try:
                    af = audio.get_file(path)
                    ln = tc(af.frames, af.rate)[:8] if af else '?'
                    fmt = ('%g kHz %s' % (af.rate / 1000, '32f' if af.float else '%d bit' % af.bits)) + (T(' st') if af.channels > 1 else '') if af else ''
                except Exception:
                    af, ln, fmt = None, '?', ''
                it = QTreeWidgetItem([f, ln, fmt])
                it.setData(0, Qt.UserRole, path)
                n = used.get(os.path.normcase(os.path.abspath(path)), 0)
                if n:
                    for c in range(3):
                        it.setFont(c, bold)
                    it.setToolTip(0, T('%s\\nA projektben: %d szegmens') % (path, n))
                else:
                    it.setForeground(0, QColor('#9aa6b4')); it.setToolTip(0, path + T('\\n(nincs a projektben)'))
                if af and af.rate != pr.rate:
                    it.setForeground(2, QColor('#ff7070'))
                    it.setToolTip(2, T('Eltér a projekt mintavételétől (%d Hz)!') % pr.rate)
                top.addChild(it); nfiles += 1
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        self.info.setText(T('%d fájl, ebből %d a projektben  ·  dupla kattintás: új sávra; húzás: sávra vagy alá (új sáv)') % (nfiles, len(used)))

    def on_click(self, it, col):
        path = it.data(0, Qt.UserRole)
        if not path:
            return
        key = os.path.normcase(os.path.abspath(path))
        sel = {p.id for _, p in self.win.project.all_parts() if p.path and os.path.normcase(os.path.abspath(p.path)) == key}
        if sel:
            self.win.view.sel = sel; self.win.view.update()

    def on_double(self, it, col):
        path = it.data(0, Qt.UserRole)
        if path:
            self.win.insert_files([path], None, self.win.engine.pos, new_track=True)

    def menu(self, pos):
        it = self.tree.itemAt(pos)
        m = QMenu(self)
        a_new = m.addAction(T('Beszúrás új sávra'))
        a_ins = m.addAction(T('Beszúrás az aktuális sávra'))
        a_exp = m.addAction(T('Mappa megnyitása az Intézőben'))
        a_del = m.addAction(T('Törlés a lemezről (Lomtár)…'))
        a = m.exec(self.tree.viewport().mapToGlobal(pos))
        if it is None or a is None:
            return
        path = it.data(0, Qt.UserRole) or it.text(0)
        if a in (a_ins, a_new) and it.data(0, Qt.UserRole):
            paths = [i.data(0, Qt.UserRole) for i in self.tree.selectedItems() if i.data(0, Qt.UserRole)]
            self.win.insert_files(paths, self.win.view.cur_track, self.win.engine.pos, new_track=(a == a_new))
        elif a == a_del:
            paths = [i.data(0, Qt.UserRole) for i in self.tree.selectedItems() if i.data(0, Qt.UserRole)]
            if paths:
                self.win.delete_files(paths)
        elif a == a_exp:
            d = path if os.path.isdir(path) else os.path.dirname(path)
            try:
                os.startfile(d)
            except Exception:
                pass


# =====================================================================================
class InputPanel(QWidget):
    """Bal oldali bemeneti szintjelző: minden felvételre élesített sáv bemenete, dB-skálával,
    csúcstartással és túlvezérlés-jelzéssel (kattintásra törlődik)."""
    MW = 30          # egy jelző szélessége
    SCALE = (0, -3, -6, -9, -12, -15, -18, -21, -24, -30, -40, -60)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.state = {}      # sáv -> dict(v, hold, hold_t, clip, maxdb)
        self.setMouseTracking(True)
        self.setToolTip(T(('Bemeneti szint az élesített sávokon.\nPiros négyzet felül: túlvezérlés volt – kattints rá a törléshez.\n'
                        'Alul: az eddigi legnagyobb szint (dB); kattintás: törlés.')))
        self.hide()

    def tracks(self):
        return [(ti, t) for ti, t in enumerate(self.win.project.tracks) if t.armed]

    def update_visibility(self):
        tr = self.tracks()
        want = bool(tr)
        self.setFixedWidth(34 + self.MW * max(1, len(tr)))
        if want != self.isVisible():
            self.setVisible(want)
        if want:
            e = self.win.engine
            if e.inputs and (e.stream is None or e._cfg != e.config_key()):
                try:
                    e.ensure_open()
                except Exception as ex:
                    self.win.status.setText(T('Hangkártya: %s') % ex)

    def tick(self):
        if not self.isVisible():
            return
        now = time.time()
        lv = getattr(self.win, 'in_now', {})
        for ti, t in self.tracks():
            st = self.state.setdefault(ti, dict(v=0.0, hold=0.0, hold_t=0.0, clip=False, maxdb=None))
            x = max([lv.get(c, 0.0) for c in t.rec_ins()] or [0.0])
            st['v'] = max(x, st['v'] * 0.82)
            if x >= st['hold'] or now - st['hold_t'] > 1.5:
                st['hold'], st['hold_t'] = max(x, st['v']), now
            if x >= 0.999:
                st['clip'] = True
            if x > 0:
                d = db_of(x)
                st['maxdb'] = d if st['maxdb'] is None else max(st['maxdb'], d)
        self.update()

    def y_db(self, db, top, bot):
        # a fontos felső tartomány (-24…0 dB) kapja a magasság 70%-át
        db = max(-60.0, min(0.0, db))
        f = (db + 60) / 36 * 0.3 if db < -24 else 0.3 + (db + 24) / 24 * 0.7
        return bot - (bot - top) * f

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#1a1e24'))
        tr = self.tracks()
        if not tr:
            return
        H = self.height()
        top, bot = 44, H - 40
        p.setPen(QColor('#9be37a')); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
        p.drawText(QRectF(0, 2, self.width(), 14), Qt.AlignCenter, T('BEMENET'))
        # skála
        p.setFont(QFont('Segoe UI', 6))
        for db in self.SCALE:
            y = self.y_db(db, top, bot)
            p.setPen(QColor('#7d8794'))
            p.drawText(QRectF(0, y - 6, 24, 12), Qt.AlignRight | Qt.AlignVCenter, str(db))
            p.setPen(QColor('#2f3640'))
            p.drawLine(QLineF(27, y, self.width(), y))
        for k, (ti, t) in enumerate(tr):
            x = 30 + k * self.MW
            st = self.state.get(ti, dict(v=0.0, hold=0.0, clip=False, maxdb=None))
            bw = self.MW - 10
            p.fillRect(QRectF(x, top, bw, bot - top), QColor('#0b0d10'))
            v = st['v']
            if v > 0:
                yv = self.y_db(db_of(v), top, bot)
                # színsávok: zöld -18 dB-ig, sárga -6-ig, narancs -3-ig, felette piros
                for lo, hi, col in ((-60, -18, '#3fbf5a'), (-18, -6, '#c8d040'), (-6, -3, '#f0a030'), (-3, 0, '#f04040')):
                    y1, y2 = self.y_db(hi, top, bot), self.y_db(lo, top, bot)
                    yy = max(y1, yv)
                    if yy < y2:
                        p.fillRect(QRectF(x + 1, yy, bw - 2, y2 - yy), QColor(col))
            if st['hold'] > 0:
                yh = self.y_db(db_of(st['hold']), top, bot)
                p.fillRect(QRectF(x + 1, yh - 1, bw - 2, 2), QColor('#ffffff'))
            # túlvezérlés-jelző
            r = QRectF(x, top - 12, bw, 9)
            p.fillRect(r, QColor('#ff2020') if st['clip'] else QColor('#3a2020'))
            # felirat: sáv és bemenet
            p.setPen(QColor('#dfe5ec')); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
            p.drawText(QRectF(x - 4, bot + 2, bw + 8, 12), Qt.AlignCenter, str(ti + 1))
            p.setPen(QColor('#ff8080')); p.setFont(QFont('Segoe UI', 6))
            p.drawText(QRectF(x - 4, bot + 13, bw + 8, 11), Qt.AlignCenter,
                       ((T('Be%d+%d') % (t.rec_in + 1, t.rec_in + 2)) if t.stereo else (T('Be%d') % (t.rec_in + 1))) if t.rec_in is not None else '–')
            md = st.get('maxdb')
            p.setPen(QColor('#ff5050') if (md is not None and md > -1) else QColor('#ffb000'))
            p.drawText(QRectF(x - 5, bot + 24, bw + 10, 11), Qt.AlignCenter, ('%.1f' % md) if md is not None else '')

    def mousePressEvent(self, e):
        k = int((e.position().x() - 30) // self.MW)
        tr = self.tracks()
        if 0 <= k < len(tr):
            st = self.state.get(tr[k][0])
            if st:
                st['clip'] = False; st['maxdb'] = None; st['hold'] = 0.0
        else:
            for st in self.state.values():
                st['clip'] = False; st['maxdb'] = None; st['hold'] = 0.0
        self.update()


# =====================================================================================
class BuiltinFxDialog(QDialog):
    """Beépített effekt paraméterei csúszkákkal (élőben hallható)."""

    def __init__(self, win, slot):
        super().__init__(win)
        from PySide6.QtWidgets import QGridLayout
        self.win, self.slot = win, slot
        self.setWindowTitle(slot.name)
        self.setStyleSheet('QDialog{background:#262b33;color:#dfe5ec;} QLabel{color:#dfe5ec;}')
        g = QGridLayout(self)
        label, cls, ps = fx.BUILTIN[slot.ident]
        for r, (attr, lab, lo, hi, dflt, unit) in enumerate(ps):
            val = float(slot.params.get(attr, dflt))
            g.addWidget(QLabel(lab), r, 0)
            sl = QSlider(Qt.Horizontal); sl.setRange(0, 1000); sl.setMinimumWidth(260)
            log = lo > 0 and hi / lo >= 50          # frekvencia, idő: logaritmikus csúszka
            to_v = (lambda k, lo=lo, hi=hi: lo * (hi / lo) ** (k / 1000)) if log else (lambda k, lo=lo, hi=hi: lo + (hi - lo) * k / 1000)
            to_k = (lambda v, lo=lo, hi=hi: int(round(1000 * math.log(v / lo) / math.log(hi / lo)))) if log else (lambda v, lo=lo, hi=hi: int(round(1000 * (v - lo) / (hi - lo))))
            sl.setValue(to_k(min(max(val, lo), hi)))
            vl = QLabel(); vl.setMinimumWidth(80)
            def upd(k, attr=attr, to_v=to_v, vl=vl, unit=unit):
                v = to_v(k); self.slot.set_param(attr, v)
                vl.setText(('%.0f' % v if abs(v) >= 100 else '%.2f' % v) + ' ' + unit)
                self.win.project.dirty = True
            sl.valueChanged.connect(upd); upd(sl.value())
            g.addWidget(sl, r, 1); g.addWidget(vl, r, 2)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); bb.accepted.connect(self.accept)
        g.addWidget(bb, len(ps), 0, 1, 3)


# =====================================================================================
class ParamWindow(QWidget):
    """Plugin paraméterei a SoundPicture saját, szabadon mozgatható ablakában (nem állítja meg a programot)."""

    def __init__(self, win, slot):
        super().__init__(win, Qt.Window)
        from PySide6.QtWidgets import QGridLayout, QLineEdit
        self.win, self.slot = win, slot
        self.setWindowTitle(T('%s – paraméterek') % slot.name)
        self.setStyleSheet('QWidget{background:#262b33;color:#dfe5ec;} QLineEdit{background:#1d2127;border:1px solid #4b5562;padding:3px;}')
        self.resize(560, 620)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.flt = QLineEdit(); self.flt.setPlaceholderText(T('Szűrés név szerint…')); self.flt.textChanged.connect(self.filter)
        top.addWidget(self.flt)
        b = QPushButton(T('Plugin saját ablaka')); b.clicked.connect(lambda: self.win.open_native_editor(self.slot)); top.addWidget(b)
        v.addLayout(top)
        area = QScrollArea(); area.setWidgetResizable(True); v.addWidget(area, 1)
        box = QWidget(); self.g = QGridLayout(box); area.setWidget(box)
        self.rows = []
        for r, (name, p) in enumerate(fx.raw_params(slot.plugin)):
            lab = QLabel(name); lab.setMinimumWidth(150)
            sl = QSlider(Qt.Horizontal); sl.setRange(0, 1000)
            try:
                sl.setValue(int(round(float(p.raw_value) * 1000)))
                txt = str(p.string_value)
            except Exception:
                txt = ''
            val = QLabel(txt); val.setMinimumWidth(90)
            def upd(k, p=p, val=val):
                try:
                    with self.slot.lock:
                        p.raw_value = k / 1000.0
                    val.setText(str(p.string_value))
                except Exception:
                    pass
                self.win.project.dirty = True
            sl.valueChanged.connect(upd)
            self.g.addWidget(lab, r, 0); self.g.addWidget(sl, r, 1); self.g.addWidget(val, r, 2)
            self.rows.append((name.lower(), lab, sl, val))
        if not self.rows:
            self.g.addWidget(QLabel(T('Ez a plugin nem ad ki állítható paramétert – használd a saját ablakát.')), 0, 0)

    def filter(self, t):
        t = t.lower()
        for name, *ws in self.rows:
            for w in ws:
                w.setVisible(t in name)

    def closeEvent(self, e):
        self.slot.snapshot_state()
        super().closeEvent(e)


KEYS_HELP = T(("""Lejátszás: ↑ vagy szóköz    Stop: ↓ vagy szóköz
Vissza / előre: ← / →    Elejére / végére: Home / End
Előző / következő szegmenshatár: Ctrl+← / Ctrl+→
Előző / következő illesztési pont: Shift+← / Shift+→
L / R lokátor az aktuális pozícióra: L / R    Ugrás: Alt+L / Alt+R
Loop: Y    Aktuális pozíció középre: C    Illesztés: H    Követés: J
Vonalzó: bal klikk = L, jobb klikk = R, Shift+bal klikk = aktuális pozíció

Eszközök (bal egérgombra): Ctrl+M Move, Ctrl+C Copy, Ctrl+X Cut, Ctrl+T Trim,
Ctrl+E Fade In, Ctrl+F Fade Out, Ctrl+V Volume, Ctrl+U Mute, Ctrl+D Delete
Az eszközgombon bal klikk: bal egérgombra, jobb klikk: jobb egérgombra.

Shift+F vágás az aktuális pozíciónál    Shift+D L–R törlése, rés zárása
Shift+I L–R szünet beszúrása    Shift+C L–R kivágása és kijelölése
Shift+Q / Shift+W kijelöltek mozgatása / másolása az L lokátorra
Shift+A mind, Shift+U semmi, Shift+X fordított, Shift+V azonos sáv,
Shift+G innen a végéig, Shift+M némítottak, Shift+S L–R között, Shift+R L-től a végéig
Shift+L L+R a kijelölés elejére/végére, Shift+E L = kijelölés vége, Shift+B R = kijelölés eleje
Ctrl+G ragasztás    Del törlés    Ctrl+Z / Ctrl+Y visszavonás / újra
Időnyújtás: Stretch eszköz (Ctrl+Shift+T) vagy Trim + Alt: a szegmens végét/elejét húzd (25–400%)
Jobb egérgomb a szerkesztőben: egér menü (sávok hozzáadása/törlése, hangerő, némítás, törlés) –
ha a jobb gombra más eszközt teszel, Ctrl+jobb klikk hozza elő
Ctrl+S ARR mentése    Ctrl+Q keverő mentése (.hkp)    Ctrl+O megnyitás
Felvétel: Num * élesítés (aktuális sáv), Num / mind ki, Num + felvétel, Stop: ↓ / szóköz
Ctrl+Alt+I Auto Punch In (L), Ctrl+Alt+O Auto Punch Out (R); Auto In-nél előgörgetéssel indul
Keverő: Q keskeny, X széles (még egyszer: bezár). Panoráma és fader: dupla kattintás = alaphelyzet

Zoom: Alt+← / Alt+→ vízszintes, Alt+↑ / Alt+↓ minden sáv magassága, Z mindent, Shift+Z előző
Egy sáv magassága: a sávfejléc alsó szélét húzd egérrel; dupla kattintás a szélén: alapméret
Vonalzó: B vált (idő / ütem / mindkettő); tempó, ütemmutató és rács alul; ütemnél a rácsra illeszt (H)
Videó: Fájl → Videó importálása (vagy behúzás); a videósáv húzásával mozgatható; V: videóablak be/ki
Szöveg: T szövegablak be/ki (PDF, TXT, DOC, DOCX – Fájl menü vagy behúzás); F11 teljes képernyő, Ctrl+görgő betűméret; a szóköz ott is indít/állít
Hangoskönyv: P vagy Num − punch and roll (felvétel közben: vissza a hiba előtti szünetig, előfutás, új felvétel);
N javítandó-jelölő, Shift+N jelölők és fejezetek listája, F2 / Shift+F2 következő / előző jelölő;
K hangerőmérő (LUFS), Ctrl+Shift+E keverés exportálása (WAV / MP3, fejezetenként is); Eszközök menü: szünetek, szobahang, beszédfelismerés
Hangfájlok ablak: F (dupla kattintás vagy húzás: beszúrás; Intézőből is behúzható WAV)
Görgetés: Ctrl+Alt+nyilak, egérgörgő (Shift: vízszintes, Ctrl: zoom)
Markerek: Insert új marker; szám + Insert számozott marker;
szám + ↓ ugrás, szám + ↑ ugrás és lejátszás, szám + Enter marker ide"""))
