# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – videósáv: egy videó az idővonalon, szabadon mozgatható (más szerkesztés nincs),
külön videóablakkal, amely a lejátszófejet követi. A Qt (FFmpeg) dekódolja: mp4, mov, avi, mkv, mxf, m4v, wmv, mpg…"""
import os, time
from i18n import T
from PySide6.QtCore import Qt, QUrl, QTimer, QRectF, QLineF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QMenu
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink, QAudioDecoder, QAudioFormat
from PySide6.QtMultimediaWidgets import QVideoWidget

VIDEO_EXT = ('.mp4', '.mov', '.avi', '.mkv', '.mxf', '.m4v', '.wmv', '.mpg', '.mpeg', '.webm', '.mts', '.m2ts', '.ts', '.dv', '.flv', '.3gp')
LANE_H = 66
THUMB_MAX = 400


def is_video(path):
    return path.lower().endswith(VIDEO_EXT)


class Thumbnailer:
    """Bélyegképek a filmcsíkhoz: egy rejtett lejátszóval sorban, a háttérben (a felület nem áll meg)."""

    def __init__(self, path, on_update):
        self.path, self.on_update = path, on_update
        self.thumbs = {}          # ms -> QImage
        self.step = 2000
        self.duration = 0
        self.queue = []
        self.pl = QMediaPlayer()
        self.sink = QVideoSink()
        self.pl.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._frame)
        self.pl.mediaStatusChanged.connect(self._status)
        self.waiting = None
        self.t_req = 0
        self.timer = QTimer(); self.timer.timeout.connect(self._watchdog); self.timer.start(300)
        self.pl.setSource(QUrl.fromLocalFile(path))

    def _status(self, st):
        if st == QMediaPlayer.LoadedMedia and not self.queue and not self.thumbs:
            self.duration = max(1, self.pl.duration())
            self.step = max(1000, self.duration // THUMB_MAX)
            # először ritkán végig (gyors áttekintés), aztán a köztes képek
            coarse = list(range(0, self.duration, self.step * 8))
            fine = [t for t in range(0, self.duration, self.step) if t not in set(coarse)]
            self.queue = coarse + fine
            self.pl.pause()
            self._next()

    def _next(self):
        if not self.queue:
            self.waiting = None
            self.pl.stop()
            self.timer.stop()
            return
        self.waiting = self.queue.pop(0)
        self.t_req = time.time()
        self.pl.setPosition(self.waiting)

    def _frame(self, f):
        if self.waiting is None or not f.isValid():
            return
        img = f.toImage()
        if img.isNull():
            return
        self.thumbs[self.waiting] = img.scaledToHeight(LANE_H - 14, Qt.SmoothTransformation)
        self.on_update()
        self._next()

    def _watchdog(self):
        if self.waiting is not None and time.time() - self.t_req > 2.0:   # elakadt keresés: tovább
            self._next()

    def nearest(self, ms):
        if not self.thumbs:
            return None
        k = int(round(ms / self.step)) * self.step
        if k in self.thumbs:
            return self.thumbs[k]
        best = min(self.thumbs, key=lambda t: abs(t - ms))
        return self.thumbs[best]

    def close(self):
        self.timer.stop()
        self.queue = []
        try:
            self.pl.stop(); self.pl.setSource(QUrl())
        except Exception:
            pass


class AudioExtractor:
    """A videó hangsávjának kibontása WAV-ba a projekt mintavételén (a Qt FFmpeg-dekóderével, átmintavételezve)."""

    def __init__(self, src, out, rate, fmt, done):
        import audio
        self.out, self.rate, self.fmt, self.done = out, rate, fmt, done
        self.writer = None
        self.wrong_rate = None
        self.audio = audio
        self.dec = QAudioDecoder()
        f = QAudioFormat(); f.setSampleRate(rate); f.setChannelCount(2); f.setSampleFormat(QAudioFormat.Float)
        self.dec.setAudioFormat(f)
        self.dec.setSource(QUrl.fromLocalFile(src))
        self.dec.bufferReady.connect(self._buf)
        self.dec.finished.connect(self._fin)
        self.dec.error.connect(self._err)
        self.dec.start()

    def _buf(self):
        import numpy as np
        b = self.dec.read()
        if not b.isValid():
            return
        fmt = b.format()
        ch = max(1, fmt.channelCount())
        raw = bytes(b.constData())
        sf = fmt.sampleFormat()
        if sf == QAudioFormat.Float:
            x = np.frombuffer(raw, np.float32)
        elif sf == QAudioFormat.Int16:
            x = np.frombuffer(raw, np.int16) / 32768.0
        elif sf == QAudioFormat.Int32:
            x = np.frombuffer(raw, np.int32) / 2147483648.0
        else:
            x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128.0
        if fmt.sampleRate() != self.rate:
            self.wrong_rate = fmt.sampleRate()
        x = x[:len(x) // ch * ch].astype(np.float32).reshape(-1, ch)
        if ch > 2:
            x = x[:, :2]
        if self.writer is None:
            self.writer = self.audio.WavWriter(self.out, self.rate, self.fmt, x.shape[1])
        self.writer.write(x if x.shape[1] > 1 else x[:, 0])

    def _fin(self):
        n = 0
        if self.writer is not None:
            n = self.writer.frames; self.writer.close()
        self.done(self.out if n else None, n, None)

    def _err(self, e):
        if self.writer is not None:
            try:
                self.writer.close(); os.remove(self.out)
            except Exception:
                pass
        self.done(None, 0, self.dec.errorString())


class VideoWindow(QWidget):
    """A videó képe (külön, mozgatható, átméretezhető ablak), hang nélkül."""

    def __init__(self, mgr):
        super().__init__(mgr.win, Qt.Window)
        self.mgr = mgr
        self.setWindowTitle(T('SoundPicture – Videó'))
        self.resize(640, 400)
        self.setStyleSheet('background:#000;')
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.vw = QVideoWidget(); v.addWidget(self.vw, 1)
        self.info = QLabel(); self.info.setStyleSheet('color:#ffb000;background:#0b0d10;padding:2px 6px;font-family:Consolas;')
        v.addWidget(self.info)

    def keyPressEvent(self, e):
        if not self.mgr.win.handle_key(e):
            super().keyPressEvent(e)


class VideoManager:
    """A projekt videója: lejátszó, szinkron a lejátszófejhez, bélyegképek."""

    def __init__(self, win):
        self.win = win
        self.player = QMediaPlayer()            # hang nélkül: nincs QAudioOutput
        self.window = VideoWindow(self)
        self.player.setVideoOutput(self.window.vw)
        self.player.errorOccurred.connect(lambda e, s: self.win.status.setText(T('Videó hiba: %s') % s))
        self.thumbs = None
        self.path = None
        self.duration = 0
        self.player.durationChanged.connect(self._dur)
        self._last_set = -1

    def _dur(self, d):
        self.duration = d
        self.win.video_lane.update()

    @property
    def pr(self):
        return self.win.project

    def load(self, path, offset=0):
        self.unload(keep_project=True)
        self.path = os.path.abspath(path)
        self.pr.video = dict(path=self.path, offset=int(offset))
        self.player.setSource(QUrl.fromLocalFile(self.path))
        self.player.pause()
        self.thumbs = Thumbnailer(self.path, self.win.video_lane.update)
        self.win.video_lane.show()
        self.window.setWindowTitle(T('SoundPicture – Videó: %s') % os.path.basename(self.path))
        self.window.show()
        self._last_set = -1
        self.sync(force=True)

    def unload(self, keep_project=False):
        if self.thumbs:
            self.thumbs.close(); self.thumbs = None
        self.player.stop(); self.player.setSource(QUrl())
        self.path = None; self.duration = 0
        if not keep_project:
            self.pr.video = None
            self.window.hide()
        self.win.video_lane.setVisible(keep_project)

    def from_project(self):
        v = getattr(self.pr, 'video', None)
        if v and v.get('path') and os.path.isfile(v['path']):
            self.load(v['path'], v.get('offset', 0))
        else:
            if self.path:
                self.unload(keep_project=True)
            self.win.video_lane.setVisible(False)
            self.window.hide()

    def offset(self):
        v = getattr(self.pr, 'video', None)
        return v['offset'] if v else 0

    def target_ms(self):
        return (self.win.engine.pos - self.offset()) * 1000.0 / self.pr.rate

    def sync(self, force=False):
        """A videó követi a lejátszófejet. Lejátszáskor csak akkor ugrik, ha 80 ms-nál jobban eltér."""
        if not self.path:
            return
        t = self.target_ms()
        dur = self.duration or self.player.duration()
        inside = 0 <= t <= max(dur, 1)
        st = self.player.playbackState()
        if self.win.engine.playing and inside:
            if st != QMediaPlayer.PlayingState:
                self.player.setPosition(int(t)); self.player.play()
            elif abs(self.player.position() - t) > 80:
                self.player.setPosition(int(t))
        else:
            if st == QMediaPlayer.PlayingState:
                self.player.pause()
            tt = int(min(max(t, 0), max(dur - 1, 0)))
            if force or abs(tt - self._last_set) > 15:
                self.player.setPosition(tt); self._last_set = tt
        if self.window.isVisible():
            from ui import tc
            self.window.info.setText('%s   %s' % (tc(int(max(t, 0) * self.pr.rate / 1000), self.pr.rate),
                                                  '' if inside else T('(a videón kívül)')))

    def toggle_window(self):
        if not self.path:
            self.win.status.setText(T('Nincs videó. Húzz be egy videót a szerkesztőablakba (vagy Fájl → Videó importálása).')); return
        self.window.setVisible(not self.window.isVisible())


class VideoLane(QWidget):
    """A videósáv az idővonalon: filmcsík, húzással mozgatható. Jobb klikk: menü."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setFixedHeight(LANE_H)
        self.drag = None
        self.setMouseTracking(True)
        self.hide()

    def paintEvent(self, ev):
        from ui import HEAD_W, tc
        p = QPainter(self)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor('#1a1e24'))
        v, mgr, pr = self.win.view, self.win.video, self.win.project
        p.fillRect(0, 0, HEAD_W, H, QColor('#2b313b'))
        p.setPen(QColor('#c8d0da')); p.setFont(QFont('Segoe UI', 8, QFont.Bold))
        p.drawText(QRectF(6, 4, HEAD_W - 8, 14), Qt.AlignLeft, T('VIDEÓ'))
        p.setFont(QFont('Segoe UI', 7)); p.setPen(QColor('#9aa6b4'))
        name = os.path.basename(mgr.path) if mgr.path else ''
        p.drawText(QRectF(6, 20, HEAD_W - 8, H - 22), Qt.TextWordWrap, name)
        p.setClipRect(HEAD_W, 0, W - HEAD_W, H)
        if mgr.path:
            off = mgr.offset()
            dur_s = int(mgr.duration * pr.rate / 1000)
            x1, x2 = v.x_of(off), v.x_of(off + dur_s)
            r = QRectF(x1, 3, max(2.0, x2 - x1), H - 6)
            p.fillRect(r, QColor('#30343c'))
            th = mgr.thumbs
            if th and th.thumbs and mgr.duration:
                sample = next(iter(th.thumbs.values()))
                tw = max(24, sample.width())
                x = max(int(x1), HEAD_W)
                x -= int((x - x1) % tw) if x > x1 else 0
                while x < min(x2, W):
                    ms = (v.s_of(x) - off) * 1000.0 / pr.rate
                    img = th.nearest(max(0, min(ms, mgr.duration - 1)))
                    if img is not None:
                        w = min(tw, int(x2 - x))
                        p.drawImage(QRectF(x, 7, w, H - 14), img, QRectF(0, 0, w * img.width() / tw, img.height()))
                    x += tw
            p.setPen(QPen(QColor('#ffd27a') if self.drag else QColor('#87b4d2'), 1)); p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            if x2 - max(x1, HEAD_W) > 240:
                p.fillRect(QRectF(max(x1, HEAD_W) + 2, 4, 230, 13), QColor(0, 0, 0, 150))
                p.setPen(QColor('#ffffff')); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
                p.drawText(QPointF(max(x1, HEAD_W) + 5, 14), T('%s  ·  kezdete %s') % (name[:22], tc(off, pr.rate)))
        x = v.x_of(self.win.engine.pos)
        if HEAD_W <= x <= W:
            p.setPen(QPen(QColor('#ff4d4d'), 2)); p.drawLine(QLineF(int(x) + 0.5, 0, int(x) + 0.5, H))

    def mousePressEvent(self, e):
        from ui import HEAD_W
        mgr = self.win.video
        if e.button() == Qt.RightButton or e.position().x() < HEAD_W:
            self.menu(e.globalPosition().toPoint()); return
        if mgr.path and e.button() == Qt.LeftButton:
            self.drag = (e.position().x(), mgr.offset())

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        v, mgr = self.win.view, self.win.video
        x0, off0 = self.drag
        new = int(off0 + (e.position().x() - x0) * v.spp)
        new = v.snap(new)
        self.win.move_video_to(new)
        self.win.project.dirty = True
        from ui import tc
        self.win.status_hover(T('Videó kezdete: %s') % tc(max(0, new), self.win.project.rate))
        mgr.sync(force=True)
        self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.update(); self.win.update_title()

    def mouseDoubleClickEvent(self, e):
        self.win.video.toggle_window()

    def menu(self, gpos):
        mgr = self.win.video
        m = QMenu(self)
        m.addAction(T('Videó betöltése…')).triggered.connect(self.win.import_video)
        if mgr.path:
            m.addAction(T('Videóablak be / ki  (V)')).triggered.connect(mgr.toggle_window)
            m.addAction(T('Videó kezdete az aktuális pozícióra')).triggered.connect(self._to_cursor)
            m.addAction(T('Videó kezdete a projekt elejére')).triggered.connect(lambda: self._set_off(0))
            m.addSeparator()
            m.addAction(T('Videó eltávolítása')).triggered.connect(self.win.remove_video)
        m.exec(gpos)

    def _to_cursor(self):
        self._set_off(self.win.engine.pos)

    def _set_off(self, s):
        self.win.move_video_to(int(s))
        self.win.video.sync(force=True); self.update(); self.win.refresh()
