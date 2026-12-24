# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – hangoskönyves eszközök: kevert és fejezetenkénti export, hangerőmérő (LUFS),
javítandó-jelölők és fejezetek listája, szünetek kezelése, beszédfelismerés és szövegösszevetés."""
import math, os, threading, collections
import numpy as np
from i18n import T
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, QPushButton,
                               QLineEdit, QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
                               QProgressDialog, QDoubleSpinBox, QCheckBox, QTabWidget, QAbstractItemView, QDialogButtonBox,
                               QRadioButton, QButtonGroup, QApplication)
import audio, export, loudness, model

APP = 'SoundPicture'


def tc(samples, rate):
    if samples < 0:
        samples = 0
    s = samples / rate
    return '%02d:%02d:%02d.%d' % (int(s // 3600), int(s % 3600 // 60), int(s % 60), int((s - int(s)) * 10))


def fmt_db(v, unit=''):
    return '−∞' if v == -math.inf else ('%.1f' % v) + unit


# ------------------------------------------------------------------ háttérmunka folyamatjelzővel
def run_with_progress(parent, title, work, done):
    """work(progress(f), cancel()) háttérszálon; done(eredmény, hiba) a felület szálán."""
    box = {'res': None, 'err': None, 'p': 0.0, 'msg': '', 'cancel': False}

    def prog(f, msg=None):
        box['p'] = max(0.0, min(1.0, f))
        if msg:
            box['msg'] = msg

    def run():
        try:
            box['res'] = work(prog, lambda: box['cancel'])
        except Exception as e:
            box['err'] = e
    dlg = QProgressDialog(title, T('Mégse'), 0, 1000, parent)
    dlg.setWindowTitle(APP); dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0); dlg.setMinimumWidth(460)
    dlg.canceled.connect(lambda: box.__setitem__('cancel', True))
    th = threading.Thread(target=run, daemon=True); th.start()
    t = QTimer(parent)

    def poll():
        dlg.setValue(int(box['p'] * 1000))
        if box['msg']:
            dlg.setLabelText(title + '\n' + box['msg'])
        if th.is_alive():
            return
        t.stop(); dlg.reset(); dlg.close()
        if box['cancel'] and box['err'] is not None:
            done(None, None)
        else:
            done(box['res'], box['err'])
    t.timeout.connect(poll); t.start(120)
    parent._prog_timer = t
    return box


def check_rows(res):
    rows = []
    for name, val, ok in loudness.check(res):
        lab = {'RMS': T('RMS (−23 … −18 dB)'), 'peak': T('Csúcs (legfeljebb −3 dB)'), 'noise': T('Zajszint (legfeljebb −60 dB)')}[name]
        rows.append((lab, val, ok))
    return rows


def result_text(res, check=True):
    s = [T('Integrált hangerő: %s LUFS') % fmt_db(res['integrated']),
         T('Hangerő-tartomány (LRA): %.1f LU') % res['lra'],
         T('RMS: %s dB') % fmt_db(res['rms']),
         T('Csúcs: %s dBFS   valódi csúcs: %s dBTP') % (fmt_db(res['peak']), fmt_db(res['true_peak'])),
         T('Zajszint (leghalkabb 0,5 s): %s dB') % fmt_db(res['noise'])]
    if check:
        s.append('')
        s.append(T('Hangoskönyv-kiadói előírás (ACX / Audible):'))
        for lab, val, ok in check_rows(res):
            s.append(('✔ ' if ok else '✘ ') + lab + ': ' + val)
        if res.get('digital_silence'):
            s.append(T('Figyelem: tiszta digitális csend is van benne (a kiadók ezt nem szeretik – szobahang javasolt).'))
    return '\n'.join(s)


# ------------------------------------------------------------------ export
class ExportDialog(QDialog):
    PRESETS = {
        'acx': dict(fmt='mp3_192', rate=44100, ch=1, norm='rms:-20', peak=-3.0, head=0.75, tail=2.0),
        'master': dict(fmt='wav24', rate=0, ch=2, norm='none', peak=None, head=0.0, tail=0.0),
    }

    def __init__(self, win, mode='project'):
        super().__init__(win)
        self.win = win
        pr = win.project
        self.setWindowTitle(T('Keverés exportálása'))
        self.resize(720, 560)
        st = win.settings
        lay = QVBoxLayout(self)
        g = QGridLayout(); lay.addLayout(g)
        r = 0
        g.addWidget(QLabel(T('Mit:')), r, 0)
        self.rb_proj = QRadioButton(T('Az egész projekt')); self.rb_lr = QRadioButton(T('L–R tartomány'))
        self.rb_chap = QRadioButton(T('Fejezetenként (a markerek szerint)'))
        bg = QButtonGroup(self)
        hb = QHBoxLayout()
        for b in (self.rb_proj, self.rb_lr, self.rb_chap):
            bg.addButton(b); hb.addWidget(b)
        hb.addStretch(1); g.addLayout(hb, r, 1, 1, 3); r += 1
        self.rb_lr.setEnabled(pr.loc_r > pr.loc_l)
        self.rb_chap.setEnabled(bool(pr.markers))
        {'project': self.rb_proj, 'lr': self.rb_lr if pr.loc_r > pr.loc_l else self.rb_proj,
         'chapters': self.rb_chap if pr.markers else self.rb_proj}[mode].setChecked(True)
        g.addWidget(QLabel(T('Előbeállítás:')), r, 0)
        hb = QHBoxLayout()
        b = QPushButton(T('Hangoskönyv-kiadó (ACX / Audible)')); b.clicked.connect(lambda: self.preset('acx')); hb.addWidget(b)
        b = QPushButton(T('Stúdió-master (WAV 24 bit)')); b.clicked.connect(lambda: self.preset('master')); hb.addWidget(b)
        hb.addStretch(1); g.addLayout(hb, r, 1, 1, 3); r += 1
        g.addWidget(QLabel(T('Formátum:')), r, 0)
        self.cb_fmt = QComboBox()
        for k, n in export.FORMATS:
            if k.startswith('mp3') and not export.mp3_available():
                continue
            self.cb_fmt.addItem(n, k)
        g.addWidget(self.cb_fmt, r, 1)
        g.addWidget(QLabel(T('Mintavétel:')), r, 2)
        self.cb_rate = QComboBox()
        self.cb_rate.addItem(T('a projekté (%g kHz)') % (pr.rate / 1000), 0)
        for v in (44100, 48000):
            if v != pr.rate:
                self.cb_rate.addItem('%g kHz' % (v / 1000), v)
        g.addWidget(self.cb_rate, r, 3); r += 1
        g.addWidget(QLabel(T('Csatornák:')), r, 0)
        self.cb_ch = QComboBox(); self.cb_ch.addItem(T('Sztereó'), 2); self.cb_ch.addItem(T('Mono'), 1)
        g.addWidget(self.cb_ch, r, 1)
        g.addWidget(QLabel(T('Mini-áttűnés a vágásoknál:')), r, 2)
        self.lab_xf = QLabel('%g ms' % win.xfade_ms()); g.addWidget(self.lab_xf, r, 3); r += 1
        g.addWidget(QLabel(T('Normalizálás:')), r, 0)
        self.cb_norm = QComboBox()
        self.cb_norm.addItem(T('nincs'), 'none')
        for v in (-16, -18, -19, -20, -23):
            self.cb_norm.addItem(T('%d LUFS (integrált)') % v + (T('  – EBU R128') if v == -23 else ''), 'lufs:%d' % v)
        for v in (-18, -20, -22):
            self.cb_norm.addItem(T('RMS %d dB (hangoskönyv-kiadó)') % v, 'rms:%d' % v)
        g.addWidget(self.cb_norm, r, 1)
        g.addWidget(QLabel(T('Csúcskorlát:')), r, 2)
        self.cb_peak = QComboBox(); self.cb_peak.addItem(T('nincs'), None)
        for v in (-1.0, -2.0, -3.0):
            self.cb_peak.addItem(T('%g dB (limiter)') % v, v)
        g.addWidget(self.cb_peak, r, 3); r += 1
        g.addWidget(QLabel(T('Szobahang az elején / végén (s):')), r, 0)
        hb = QHBoxLayout()
        self.sp_head = QDoubleSpinBox(); self.sp_head.setRange(0, 10); self.sp_head.setSingleStep(0.25)
        self.sp_tail = QDoubleSpinBox(); self.sp_tail.setRange(0, 10); self.sp_tail.setSingleStep(0.25)
        hb.addWidget(self.sp_head); hb.addWidget(QLabel('/')); hb.addWidget(self.sp_tail)
        rt = T('szobahang beállítva') if pr.room_tone else T('nincs szobahang beállítva – csend lesz')
        hb.addWidget(QLabel('  (' + rt + ')')); hb.addStretch(1)
        g.addLayout(hb, r, 1, 1, 3); r += 1
        g.addWidget(QLabel(T('Hová:')), r, 0)
        self.ed_path = QLineEdit()
        b = QPushButton(T('Tallózás…')); b.clicked.connect(self.browse)
        hb = QHBoxLayout(); hb.addWidget(self.ed_path, 1); hb.addWidget(b); g.addLayout(hb, r, 1, 1, 3); r += 1
        self.lab_hint = QLabel(); self.lab_hint.setStyleSheet('color:#8a929c'); g.addWidget(self.lab_hint, r, 1, 1, 3); r += 1
        # fejezetek
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels([T('Export'), T('Kezdet'), T('Hossz'), T('Fejezetcím (fájlnév)')])
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        lay.addWidget(self.tbl, 1)
        self.chaps = export.chapters(pr)
        self.tbl.setRowCount(len(self.chaps))
        for i, (n, s, e, name) in enumerate(self.chaps):
            it = QTableWidgetItem(); it.setCheckState(Qt.Checked); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            self.tbl.setItem(i, 0, it)
            for c, txt in ((1, tc(s, pr.rate)), (2, tc(e - s, pr.rate))):
                x = QTableWidgetItem(txt); x.setFlags(Qt.ItemIsEnabled); self.tbl.setItem(i, c, x)
            self.tbl.setItem(i, 3, QTableWidgetItem(name))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T('Exportálás'))
        bb.accepted.connect(self.go); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for w in (self.rb_proj, self.rb_lr, self.rb_chap):
            w.toggled.connect(self.update_mode)
        self.cb_fmt.currentIndexChanged.connect(self.update_mode)
        # korábbi beállítások
        self._set_combo(self.cb_fmt, st.value('exp/fmt', 'wav24'))
        self._set_combo(self.cb_rate, int(st.value('exp/rate', 0) or 0))
        self._set_combo(self.cb_ch, int(st.value('exp/ch', 2) or 2))
        self._set_combo(self.cb_norm, st.value('exp/norm', 'none'))
        pk = st.value('exp/peak', None)
        self._set_combo(self.cb_peak, float(pk) if pk not in (None, '', 'None') else None)
        self.sp_head.setValue(float(st.value('exp/head', 0) or 0)); self.sp_tail.setValue(float(st.value('exp/tail', 0) or 0))
        self.update_mode(first=True)

    @staticmethod
    def _set_combo(cb, data):
        for i in range(cb.count()):
            if cb.itemData(i) == data or str(cb.itemData(i)) == str(data):
                cb.setCurrentIndex(i); return

    def preset(self, k):
        p = self.PRESETS[k]
        self._set_combo(self.cb_fmt, p['fmt']); self._set_combo(self.cb_rate, p['rate']); self._set_combo(self.cb_ch, p['ch'])
        self._set_combo(self.cb_norm, p['norm']); self._set_combo(self.cb_peak, p['peak'])
        self.sp_head.setValue(p['head']); self.sp_tail.setValue(p['tail'])
        self.update_mode()

    def base_name(self):
        pr = self.win.project
        src = getattr(pr, 'arr_target', None) or pr.path or pr.source
        return os.path.splitext(os.path.basename(src))[0] if src else 'SoundPicture_export'

    def base_dir(self):
        pr = self.win.project
        src = getattr(pr, 'arr_target', None) or pr.path or pr.source
        return os.path.join(os.path.dirname(src), 'Export') if src else os.path.expanduser('~')

    def update_mode(self, *_a, first=False):
        chap = self.rb_chap.isChecked()
        self.tbl.setVisible(chap)
        ext = export.ext_of(self.cb_fmt.currentData() or 'wav24')
        cur = self.ed_path.text().strip()
        if chap:
            if first or not cur or os.path.splitext(cur)[1]:
                self.ed_path.setText(self.win.settings.value('exp/dir', '') or self.base_dir())
            self.lab_hint.setText(T('Mappa; a fájlok neve: 01_Fejezetcím%s, 02_…') % ext)
        else:
            if first or not cur or not os.path.splitext(cur)[1]:
                d = self.win.settings.value('exp/dir', '') or self.base_dir()
                self.ed_path.setText(os.path.join(d, self.base_name() + ext))
            else:
                self.ed_path.setText(os.path.splitext(cur)[0] + ext)
            self.lab_hint.setText(T('A kész fájl teljes útvonala.'))

    def browse(self):
        if self.rb_chap.isChecked():
            d = QFileDialog.getExistingDirectory(self, T('Export mappa'), self.ed_path.text())
            if d:
                self.ed_path.setText(d)
        else:
            ext = export.ext_of(self.cb_fmt.currentData())
            p, _ = QFileDialog.getSaveFileName(self, T('Export fájl'), self.ed_path.text(), '*' + ext)
            if p:
                self.ed_path.setText(p if p.lower().endswith(ext) else p + ext)

    def go(self):
        win, pr = self.win, self.win.project
        st = win.settings
        fmt = self.cb_fmt.currentData(); rate = self.cb_rate.currentData() or None; ch = self.cb_ch.currentData()
        norm = self.cb_norm.currentData(); peak = self.cb_peak.currentData()
        head, tail = self.sp_head.value(), self.sp_tail.value()
        st.setValue('exp/fmt', fmt); st.setValue('exp/rate', rate or 0); st.setValue('exp/ch', ch); st.setValue('exp/norm', norm)
        st.setValue('exp/peak', '' if peak is None else peak); st.setValue('exp/head', head); st.setValue('exp/tail', tail)
        mode, target = ('lufs', None) if norm == 'none' else (norm.split(':')[0], float(norm.split(':')[1]))
        ext = export.ext_of(fmt)
        jobs = []
        dest = self.ed_path.text().strip()
        if self.rb_chap.isChecked():
            names = {}
            for i, (n, s, e, _nm) in enumerate(self.chaps):
                if self.tbl.item(i, 0).checkState() != Qt.Checked:
                    continue
                name = self.tbl.item(i, 3).text().strip() or T('%d. fejezet') % (i + 1)
                pr.marker_names[n] = name
                jobs.append((s, e, os.path.join(dest, '%02d_%s%s' % (i + 1, export.safe_name(name), ext)), name))
                names[n] = name
            st.setValue('exp/dir', dest)
            if not jobs:
                return
        else:
            if self.rb_lr.isChecked():
                a, b = pr.loc_l, pr.loc_r
            else:
                a, b = 0, export.project_end(pr)
            if b <= a:
                QMessageBox.information(self, APP, T('Nincs mit exportálni (üres a tartomány).')); return
            if not dest.lower().endswith(ext):
                dest += ext
            jobs.append((a, b, dest, os.path.basename(dest)))
            st.setValue('exp/dir', os.path.dirname(dest))
        try:
            os.makedirs(os.path.dirname(jobs[0][2]) or '.', exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, APP, str(e)); return
        exist = [j[2] for j in jobs if os.path.exists(j[2])]
        if exist and QMessageBox.question(self, APP, T('%d fájl már létezik (pl. %s). Felülírod?') % (len(exist), os.path.basename(exist[0]))) != QMessageBox.Yes:
            return
        win.stop()
        xf = win.xfade_ms()
        total = sum(b - a for a, b, _, _ in jobs) or 1

        def work(prog, cancel):
            res, done = [], 0
            for a, b, path, name in jobs:
                def p(f, a=a, b=b, name=name):
                    prog((done + f * (b - a)) / total, name)
                r = export.export_range(pr, a, b, path, fmt, rate, ch, target, peak, head, tail, xf, p, cancel, norm_mode=mode)
                res.append((path, r))
                done += b - a
            return res

        def finished(res, err):
            if err is not None:
                if isinstance(err, export.Cancelled):
                    win.status.setText(T('Az export megszakítva.')); return
                QMessageBox.warning(self, APP, T('Export hiba:\n%s') % err); return
            if res is None:
                return
            self.accept()
            ResultDialog(win, res).exec()
        run_with_progress(self, T('Exportálás…'), work, finished)


class ResultDialog(QDialog):
    def __init__(self, win, res):
        super().__init__(win)
        self.setWindowTitle(T('Export kész'))
        self.resize(820, 300 + 24 * min(len(res), 12))
        lay = QVBoxLayout(self)
        tbl = QTableWidget(len(res), 7)
        tbl.setHorizontalHeaderLabels([T('Fájl'), T('Hossz'), 'LUFS', 'RMS', T('Csúcs'), T('Zajszint'), T('Kiadói előírás')])
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i, (path, r) in enumerate(res):
            rows = check_rows(r)
            ok = all(x[2] for x in rows)
            vals = [os.path.basename(path), '%d:%02d' % (r['seconds'] // 60, r['seconds'] % 60), fmt_db(r['integrated']),
                    fmt_db(r['rms']), fmt_db(r['true_peak']), fmt_db(r['noise']), '✔' if ok else '✘ ' + ', '.join(x[0].split(' (')[0] for x in rows if not x[2])]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 6:
                    it.setForeground(QColor('#40c060') if ok else QColor('#e05050'))
                tbl.setItem(i, c, it)
        lay.addWidget(tbl, 1)
        folder = os.path.dirname(res[0][0]) if res else ''
        lay.addWidget(QLabel(T('Kész: %d fájl – %s') % (len(res), folder)))
        hb = QHBoxLayout(); hb.addStretch(1)
        b = QPushButton(T('Mappa megnyitása')); b.clicked.connect(lambda: _open_folder(folder)); hb.addWidget(b)
        b = QPushButton(T('Bezárás')); b.clicked.connect(self.accept); hb.addWidget(b)
        lay.addLayout(hb)


def _open_folder(d):
    import subprocess, sys
    try:
        if sys.platform == 'win32':
            os.startfile(d)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', d])
        else:
            subprocess.Popen(['xdg-open', d])
    except Exception:
        pass


# ------------------------------------------------------------------ hangerőmérő
class LoudnessWindow(QWidget):
    def __init__(self, win):
        super().__init__(None, Qt.Window)
        self.win = win
        self.setWindowTitle(T('SoundPicture – Hangerőmérő (LUFS)'))
        self.resize(430, 520)
        self.setStyleSheet('QWidget{background:#1b1f26;color:#d8dee6;} QPushButton{background:#2f3540;border:1px solid #485160;padding:5px 10px;}'
                           'QLabel#big{font:bold 26pt "Segoe UI";color:#ffb000;} QLabel#cap{color:#8a929c;font:8pt "Segoe UI";}')
        lay = QVBoxLayout(self)
        g = QGridLayout(); lay.addLayout(g)
        self.vals = {}
        for i, (k, cap) in enumerate((('M', T('Pillanatnyi (400 ms)')), ('S', T('Rövid távú (3 s)')),
                                      ('I', T('Integrált (a nullázás óta)')), ('TP', T('Valódi csúcs (max.)')),
                                      ('LRA', T('Hangerő-tartomány')), ('RMS', 'RMS'))):
            box = QVBoxLayout()
            c = QLabel(cap); c.setObjectName('cap'); box.addWidget(c)
            v = QLabel('—'); v.setObjectName('big'); box.addWidget(v)
            self.vals[k] = v
            g.addLayout(box, i // 2, i % 2)
        hb = QHBoxLayout()
        b = QPushButton(T('Nullázás')); b.clicked.connect(self.reset); hb.addWidget(b)
        hb.addStretch(1); lay.addLayout(hb)
        lay.addWidget(QLabel(T('Elemzés (offline, a teljes keverésen):')))
        hb = QHBoxLayout()
        for txt, fn in ((T('Projekt'), lambda: self.analyze('project')), (T('L–R'), lambda: self.analyze('lr')),
                        (T('Fejezetek'), lambda: self.analyze('chapters'))):
            b = QPushButton(txt); b.clicked.connect(fn); hb.addWidget(b)
        lay.addLayout(hb)
        self.out = QLabel(T('A mérő lejátszás közben a Master kimenetet méri.')); self.out.setWordWrap(True)
        self.out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.out.setStyleSheet('background:#13161b;padding:8px;font:9pt "Consolas","Segoe UI";')
        lay.addWidget(self.out, 1)
        self.meter = None
        self.q = collections.deque(maxlen=400)
        self.timer = QTimer(self); self.timer.timeout.connect(self.poll)

    def showEvent(self, e):
        self.reset()
        self.win.engine.mixer.meter_q = self.q
        self.timer.start(100)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        self.win.engine.mixer.meter_q = None
        super().hideEvent(e)

    def reset(self):
        self.meter = loudness.Meter(self.win.project.rate)
        self.q.clear()
        for v in self.vals.values():
            v.setText('—')

    def poll(self):
        if self.meter is None or self.meter.fs != self.win.project.rate:
            self.reset()
        blocks = []
        while self.q:
            blocks.append(self.q.popleft())
        if not blocks:
            return
        self.meter.feed(np.concatenate(blocks))
        m = self.meter
        res = m.result()
        self.vals['M'].setText(fmt_db(m.momentary()))
        self.vals['S'].setText(fmt_db(m.short_term()))
        self.vals['I'].setText(fmt_db(res['integrated']))
        self.vals['TP'].setText(fmt_db(res['true_peak']))
        self.vals['LRA'].setText('%.1f' % res['lra'])
        self.vals['RMS'].setText(fmt_db(res['rms']))
        st = m.short_term()
        col = '#40c060' if -23 <= st <= -16 else ('#e0a020' if st > -16 else '#6a8fb0')
        self.vals['S'].setStyleSheet('color:%s' % col)
        self.vals['TP'].setStyleSheet('color:%s' % ('#e05050' if res['true_peak'] > -3 else '#ffb000'))

    def analyze(self, what):
        win, pr = self.win, self.win.project
        if what == 'lr':
            if pr.loc_r <= pr.loc_l:
                QMessageBox.information(self, APP, T('Nincs L–R tartomány.')); return
            jobs = [(pr.loc_l, pr.loc_r, 'L–R')]
        elif what == 'chapters':
            ch = export.chapters(pr)
            if not ch:
                QMessageBox.information(self, APP, T('Nincsenek markerek (fejezetek).')); return
            jobs = [(s, e, name) for _, s, e, name in ch]
        else:
            jobs = [(0, export.project_end(pr), T('Projekt'))]
        win.stop()
        xf = win.xfade_ms()
        total = sum(b - a for a, b, _ in jobs) or 1

        def work(prog, cancel):
            out, done = [], 0
            for a, b, name in jobs:
                r = export.analyze(pr, a, b, lambda f, a=a, b=b, name=name: prog((done + f * (b - a)) / total, name), cancel, xf)
                out.append((name, r)); done += b - a
            return out

        def finished(res, err):
            if err is not None:
                if not isinstance(err, export.Cancelled):
                    QMessageBox.warning(self, APP, str(err))
                return
            if not res:
                return
            if len(res) == 1:
                self.out.setText(result_text(res[0][1]))
            else:
                lines = []
                for name, r in res:
                    ok = all(x[2] for x in check_rows(r))
                    lines.append(('%s %-28s %6s LUFS  RMS %6s  TP %6s  ' + T('zaj') + ' %6s') % ('✔' if ok else '✘', name[:28], fmt_db(r['integrated']),
                                                                                  fmt_db(r['rms']), fmt_db(r['true_peak']), fmt_db(r['noise'])))
                self.out.setText('\n'.join(lines) + '\n\n' + T('✔ = megfelel a hangoskönyv-kiadói előírásnak (ACX / Audible)'))
        run_with_progress(self, T('Hangerő elemzése…'), work, finished)


# ------------------------------------------------------------------ jelölők és fejezetek
class NotesWindow(QWidget):
    KIND = {'note': '', 'skip': '⟂', 'repeat': '↺', 'extra': '+', 'diff': '≠', 'pause': '…'}

    def __init__(self, win):
        super().__init__(None, Qt.Window)
        self.win = win
        self.setWindowTitle(T('SoundPicture – Jelölők és fejezetek'))
        self.resize(720, 520)
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget(); lay.addWidget(self.tabs, 1)
        # javítandók
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(4, 4, 4, 4)
        self.tn = QTableWidget(0, 4)
        self.tn.setHorizontalHeaderLabels([T('Kész'), T('Idő'), '', T('Megjegyzés')])
        self.tn.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tn.verticalHeader().setVisible(False)
        self.tn.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tn.cellDoubleClicked.connect(lambda r, c: self.goto_note(r) if c != 3 else None)
        self.tn.itemChanged.connect(self.note_edited)
        v.addWidget(self.tn, 1)
        hb = QHBoxLayout()
        for txt, fn in ((T('◀ Előző  (Shift+F2)'), lambda: win.jump_note(-1)), (T('Következő ▶  (F2)'), lambda: win.jump_note(1)),
                        (T('Új jelölő itt  (N)'), lambda: win.add_note()), (T('Törlés'), self.delete_notes),
                        (T('A készek törlése'), self.delete_done)):
            b = QPushButton(txt); b.clicked.connect(fn); hb.addWidget(b)
        hb.addStretch(1)
        self.cb_hide = QCheckBox(T('Készek elrejtése')); self.cb_hide.toggled.connect(self.refresh); hb.addWidget(self.cb_hide)
        v.addLayout(hb)
        self.tabs.addTab(w, T('Javítandók'))
        # fejezetek
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(4, 4, 4, 4)
        self.tm = QTableWidget(0, 4)
        self.tm.setHorizontalHeaderLabels([T('Marker'), T('Kezdet'), T('Hossz'), T('Fejezetcím')])
        self.tm.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tm.verticalHeader().setVisible(False)
        self.tm.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tm.cellDoubleClicked.connect(lambda r, c: self.goto_marker(r) if c != 3 else None)
        self.tm.itemChanged.connect(self.marker_edited)
        v.addWidget(self.tm, 1)
        hb = QHBoxLayout()
        for txt, fn in ((T('Új fejezet itt  (Insert)'), lambda: win.marker_key('insert')), (T('Törlés'), self.delete_markers),
                        (T('Fejezetek exportálása…'), lambda: win.export_dialog('chapters'))):
            b = QPushButton(txt); b.clicked.connect(fn); hb.addWidget(b)
        hb.addStretch(1)
        v.addLayout(hb)
        self.tabs.addTab(w, T('Fejezetek (markerek)'))
        lay.addWidget(QLabel(T('Dupla kattintás: odaugrik (a szövegablak is). A megjegyzés és a fejezetcím átírható.')))
        self._busy = False
        self._ver = -1
        self.t = QTimer(self); self.t.timeout.connect(self._check); self.t.start(500)

    def _check(self):
        if self.isVisible() and self._ver != self.win.project.version:
            self.refresh()

    def showEvent(self, e):
        self.refresh(); super().showEvent(e)

    def notes_view(self):
        pr = self.win.project
        idx = sorted(range(len(pr.notes)), key=lambda i: pr.notes[i]['pos'])
        if self.cb_hide.isChecked():
            idx = [i for i in idx if not pr.notes[i].get('done')]
        return idx

    def refresh(self):
        pr = self.win.project
        self._ver = pr.version
        self._busy = True
        idx = self.notes_view()
        self.tn.setRowCount(len(idx))
        for r, i in enumerate(idx):
            n = pr.notes[i]
            it = QTableWidgetItem(); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked if n.get('done') else Qt.Unchecked); it.setData(Qt.UserRole, i)
            self.tn.setItem(r, 0, it)
            x = QTableWidgetItem(tc(n['pos'], pr.rate)); x.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.tn.setItem(r, 1, x)
            x = QTableWidgetItem(self.KIND.get(n.get('kind', 'note'), '')); x.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.tn.setItem(r, 2, x)
            x = QTableWidgetItem(n.get('text', ''))
            if n.get('done'):
                x.setForeground(QColor('#7d8794'))
            self.tn.setItem(r, 3, x)
        self.tn.resizeColumnsToContents(); self.tn.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        ms = sorted(pr.markers.items(), key=lambda kv: kv[1])
        ch = {n: (s, e) for n, s, e, _ in export.chapters(pr)}
        self.tm.setRowCount(len(ms))
        for r, (n, s) in enumerate(ms):
            x = QTableWidgetItem(str(n)); x.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); x.setData(Qt.UserRole, n); self.tm.setItem(r, 0, x)
            x = QTableWidgetItem(tc(s, pr.rate)); x.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.tm.setItem(r, 1, x)
            se = ch.get(n)
            x = QTableWidgetItem(tc(se[1] - se[0], pr.rate) if se else ''); x.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable); self.tm.setItem(r, 2, x)
            self.tm.setItem(r, 3, QTableWidgetItem(pr.marker_names.get(n, '')))
        self.tm.resizeColumnsToContents(); self.tm.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tabs.setTabText(0, T('Javítandók') + ' (%d)' % sum(1 for n in pr.notes if not n.get('done')))
        self._busy = False

    def note_edited(self, it):
        if self._busy:
            return
        pr = self.win.project
        i = self.tn.item(it.row(), 0).data(Qt.UserRole)
        if i is None or i >= len(pr.notes):
            return
        if it.column() == 0:
            pr.notes[i]['done'] = it.checkState() == Qt.Checked
        elif it.column() == 3:
            pr.notes[i]['text'] = it.text()
        pr.changed(); self.win.view.update()
        if it.column() == 0:
            QTimer.singleShot(0, self.refresh)

    def marker_edited(self, it):
        if self._busy or it.column() != 3:
            return
        n = self.tm.item(it.row(), 0).data(Qt.UserRole)
        self.win.project.marker_names[n] = it.text().strip()
        self.win.project.changed(); self.win.view.update()

    def goto_note(self, r):
        i = self.tn.item(r, 0).data(Qt.UserRole)
        self.win.goto_note(i)

    def goto_marker(self, r):
        n = self.tm.item(r, 0).data(Qt.UserRole)
        self.win.goto_marker(n)

    def delete_notes(self):
        pr = self.win.project
        rows = sorted({i.row() for i in self.tn.selectedIndexes()})
        idx = [self.tn.item(r, 0).data(Qt.UserRole) for r in rows]
        if not idx:
            return
        pr.checkpoint()
        pr.notes = [n for i, n in enumerate(pr.notes) if i not in set(idx)]
        pr.changed(); self.refresh(); self.win.view.update()

    def delete_done(self):
        pr = self.win.project
        if any(n.get('done') for n in pr.notes):
            pr.checkpoint()
            pr.notes = [n for n in pr.notes if not n.get('done')]
            pr.changed(); self.refresh(); self.win.view.update()

    def delete_markers(self):
        pr = self.win.project
        rows = sorted({i.row() for i in self.tm.selectedIndexes()})
        ns = [self.tm.item(r, 0).data(Qt.UserRole) for r in rows]
        if not ns:
            return
        pr.checkpoint()
        for n in ns:
            pr.markers.pop(n, None); pr.marker_names.pop(n, None); pr.marker_anchor.pop(n, None)
        pr.changed(); self.refresh(); self.win.refresh()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_F2) or (e.modifiers() & Qt.KeypadModifier and e.key() in (Qt.Key_Plus, Qt.Key_Minus, Qt.Key_Asterisk)):
            self.win.handle_key(e); return
        super().keyPressEvent(e)


# ------------------------------------------------------------------ szünetek
def find_pauses(project, ti, a, b, thr_db=-45.0, min_s=2.0, progress=None):
    """Hosszú szünetek egy sávon: [(kezdet, vég)] mintában."""
    import speech
    x = speech.track_audio(project, ti, a, b, sr=project.rate, progress=progress)
    if not len(x):
        return []
    hop = max(1, project.rate // 100)                   # 10 ms
    n = len(x) // hop
    e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-20)
    quiet = 20 * np.log10(e) < thr_db
    out, i = [], 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * hop >= min_s * project.rate:
                out.append((a + i * hop, a + j * hop))
            i = j
        else:
            i += 1
    return out


class PauseDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        pr = win.project
        self.setWindowTitle(T('Hosszú szünetek'))
        self.resize(560, 520)
        lay = QVBoxLayout(self)
        g = QGridLayout(); lay.addLayout(g)
        g.addWidget(QLabel(T('Sáv:')), 0, 0)
        self.cb_tr = QComboBox()
        for ti, t in enumerate(pr.tracks):
            self.cb_tr.addItem('%d. %s' % (ti + 1, t.name), ti)
        self.cb_tr.setCurrentIndex(min(win.view.cur_track, max(0, len(pr.tracks) - 1)))
        g.addWidget(self.cb_tr, 0, 1)
        g.addWidget(QLabel(T('Csendnek számít:')), 1, 0)
        self.sp_thr = QDoubleSpinBox(); self.sp_thr.setRange(-80, -20); self.sp_thr.setValue(float(win.settings.value('pause/thr', -45))); self.sp_thr.setSuffix(' dB')
        g.addWidget(self.sp_thr, 1, 1)
        g.addWidget(QLabel(T('Ennél hosszabb szünet:')), 2, 0)
        self.sp_min = QDoubleSpinBox(); self.sp_min.setRange(0.3, 30); self.sp_min.setSingleStep(0.5); self.sp_min.setValue(float(win.settings.value('pause/min', 2.0))); self.sp_min.setSuffix(' s')
        g.addWidget(self.sp_min, 2, 1)
        g.addWidget(QLabel(T('Rövidítés erre:')), 3, 0)
        self.sp_to = QDoubleSpinBox(); self.sp_to.setRange(0.1, 10); self.sp_to.setSingleStep(0.1); self.sp_to.setValue(float(win.settings.value('pause/to', 1.2))); self.sp_to.setSuffix(' s')
        g.addWidget(self.sp_to, 3, 1)
        self.lr = QCheckBox(T('Csak az L–R tartományban')); self.lr.setEnabled(pr.loc_r > pr.loc_l); g.addWidget(self.lr, 4, 1)
        b = QPushButton(T('Keresés')); b.clicked.connect(self.search); g.addWidget(b, 4, 0)
        self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels(['', T('Kezdet'), T('Hossz')])
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.cellDoubleClicked.connect(lambda r, c: win.locate(self.found[r][0]))
        lay.addWidget(self.tbl, 1)
        lay.addWidget(QLabel(T('A rövidítés az összes sávon törli a szünet közepét (az utána levő anyag előrecsúszik, a markerek és jelölők is).')))
        hb = QHBoxLayout()
        b = QPushButton(T('Jelölőként felvenni')); b.clicked.connect(self.as_notes); hb.addWidget(b)
        b = QPushButton(T('A kijelöltek rövidítése')); b.clicked.connect(self.shorten); hb.addWidget(b)
        hb.addStretch(1)
        b = QPushButton(T('Bezárás')); b.clicked.connect(self.accept); hb.addWidget(b)
        lay.addLayout(hb)
        self.found = []

    def search(self):
        win, pr = self.win, self.win.project
        ti = self.cb_tr.currentData()
        if ti is None:
            return
        a, b = (pr.loc_l, pr.loc_r) if self.lr.isChecked() else (0, export.project_end(pr))
        thr, mn = self.sp_thr.value(), self.sp_min.value()
        win.settings.setValue('pause/thr', thr); win.settings.setValue('pause/min', mn); win.settings.setValue('pause/to', self.sp_to.value())

        def work(prog, cancel):
            return find_pauses(pr, ti, a, b, thr, mn, progress=lambda f: prog(f / 0.05 if f < 0.05 else 1))

        def done(res, err):
            if err is not None:
                QMessageBox.warning(self, APP, str(err)); return
            self.found = res or []
            self.tbl.setRowCount(len(self.found))
            for r, (s, e) in enumerate(self.found):
                it = QTableWidgetItem(); it.setCheckState(Qt.Checked); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                self.tbl.setItem(r, 0, it)
                self.tbl.setItem(r, 1, QTableWidgetItem(tc(s, pr.rate)))
                self.tbl.setItem(r, 2, QTableWidgetItem('%.1f s' % ((e - s) / pr.rate)))
            win.status.setText(T('%d hosszú szünet.') % len(self.found))
        run_with_progress(self, T('Szünetek keresése…'), work, done)

    def chosen(self):
        return [self.found[r] for r in range(self.tbl.rowCount()) if self.tbl.item(r, 0).checkState() == Qt.Checked]

    def as_notes(self):
        pr = self.win.project
        ch = self.chosen()
        if not ch:
            return
        pr.checkpoint()
        for s, e in ch:
            pr.notes.append(dict(pos=s, text=T('Hosszú szünet: %.1f s') % ((e - s) / pr.rate), done=False, kind='pause'))
        pr.changed(); self.win.view.update(); self.win.notes_refresh()
        self.win.status.setText(T('%d jelölő felvéve.') % len(ch))

    def shorten(self):
        pr = self.win.project
        keep = int(self.sp_to.value() * pr.rate)
        ch = [(s, e) for s, e in self.chosen() if e - s > keep]
        if not ch:
            return
        pr.checkpoint()
        total = 0
        for s, e in sorted(ch, reverse=True):          # hátulról, hogy a korábbi pozíciók ne mozduljanak
            a = s + keep // 2
            b = e - (keep - keep // 2)
            pr.delete_range(a, b, None, close_gap=True)
            total += b - a
        pr.changed()
        self.win.refresh(); self.win.notes_refresh()
        self.win.status.setText(T('%d szünet rövidítve, összesen %.1f s-mal.') % (len(ch), total / pr.rate))
        self.found = []; self.tbl.setRowCount(0)


def fill_room_tone(project, ti, a, b):
    """A sáv hézagai (ahol nincs szegmens) a [a, b) tartományban szobahanggal kitöltve. Vissza: a darabok száma."""
    from model import Part
    rt = project.room_tone
    if not rt or rt['length'] <= int(project.rate * 0.1):
        return 0
    t = project.tracks[ti]
    act = sorted([(p.pos, p.end) for p in t.parts if not p.off and not p.muted and p.end > a and p.pos < b])
    gaps, cur = [], a
    for x, y in act:
        if x > cur:
            gaps.append((cur, x))
        cur = max(cur, y)
    if cur < b:
        gaps.append((cur, b))
    n = 0
    rng = np.random.default_rng(len(t.parts))
    L = rt['length']
    for ga, gb in gaps:
        pos = ga
        while pos < gb:
            m = min(L, gb - pos)
            off = int(rng.integers(0, max(1, L - m))) if L > m else 0
            p = Part(T('Szobahang'), rt['path'], pos, rt['src'] + off, m)
            if t.lanes():
                p.lane = min(q.lane for q in t.parts)
            t.parts.append(p)
            pos += m; n += 1
    t.sort()
    return n


# ------------------------------------------------------------------ beszédfelismerés
class SpeechDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        import speech
        self.win = win
        pr = win.project
        self.setWindowTitle(T('Beszédfelismerés és szövegösszevetés'))
        self.resize(560, 330)
        lay = QVBoxLayout(self)
        info = QLabel(T('A felvételt a gépeden futó beszédfelismerő (Whisper) leírja, és összeveti a szövegablakban '
                        'megnyitott szöveggel. Az eltérések (kihagyás, betoldás, ismétlés, eltérő szó) javítandó-jelölők lesznek, '
                        'a szövegben kiemelve; lejátszáskor a szövegablak követi a felvételt.\n'
                        'A gép gyorsaságától függően a felvétel hosszának kb. 1/10–1/2-e ideig tart.'))
        info.setWordWrap(True); lay.addWidget(info)
        g = QGridLayout(); lay.addLayout(g)
        g.addWidget(QLabel(T('Sáv:')), 0, 0)
        self.cb_tr = QComboBox()
        for ti, t in enumerate(pr.tracks):
            self.cb_tr.addItem('%d. %s' % (ti + 1, t.name), ti)
        self.cb_tr.setCurrentIndex(min(win.view.cur_track, max(0, len(pr.tracks) - 1)))
        g.addWidget(self.cb_tr, 0, 1)
        g.addWidget(QLabel(T('Tartomány:')), 1, 0)
        self.cb_rng = QComboBox(); self.cb_rng.addItem(T('az egész sáv'), 'all')
        if pr.loc_r > pr.loc_l:
            self.cb_rng.addItem(T('L–R'), 'lr')
            self.cb_rng.setCurrentIndex(1)
        g.addWidget(self.cb_rng, 1, 1)
        g.addWidget(QLabel(T('Modell:')), 2, 0)
        self.cb_model = QComboBox()
        for k, n in speech.MODELS:
            self.cb_model.addItem(T(n), k)
        ExportDialog._set_combo(self.cb_model, win.settings.value('asr/model', 'medium'))
        g.addWidget(self.cb_model, 2, 1)
        self.cb_clear = QCheckBox(T('A korábbi felismerési jelölők törlése ebben a tartományban')); self.cb_clear.setChecked(True)
        g.addWidget(self.cb_clear, 3, 1)
        tw = win.textwin
        doc = tw.path if tw is not None and tw.path else None
        self.lab_doc = QLabel(T('Szöveg: %s') % (os.path.basename(doc) if doc else T('– nincs megnyitva (T: szövegablak)')))
        lay.addWidget(self.lab_doc)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T('Indítás'))
        bb.accepted.connect(self.go); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if not doc:
            bb.button(QDialogButtonBox.Ok).setEnabled(False)

    def go(self):
        import speech
        win, pr = self.win, self.win.project
        tw = win.textwin
        ti = self.cb_tr.currentData()
        if ti is None:
            return
        t = pr.tracks[ti]
        act = [p for p in t.parts if not p.off and not p.muted]
        if not act:
            QMessageBox.information(self, APP, T('A sávon nincs hanganyag.')); return
        if self.cb_rng.currentData() == 'lr':
            a, b = pr.loc_l, pr.loc_r
        else:
            a, b = min(p.pos for p in act), max(p.end for p in act)
        model = self.cb_model.currentData()
        win.settings.setValue('asr/model', model)
        script = tw.plain_text()
        doc = tw.path
        clear = self.cb_clear.isChecked()
        win.stop()

        def work(prog, cancel):
            x = speech.track_audio(pr, ti, a, b, 16000, progress=lambda f: prog(f, T('hang előkészítése')), cancel=cancel)
            words = speech.transcribe(x, 16000, model, progress=lambda f: prog(f, T('felismerés: %d%%') % int(f * 100)),
                                      cancel=cancel, log=lambda m: prog(0.05, m))
            prog(0.97, T('összevetés a szöveggel'))
            issues, tmap = speech.align(words, script, a, pr.rate)
            return words, issues, tmap

        def done(res, err):
            if err is not None:
                if str(err) != 'cancel':
                    QMessageBox.warning(self, APP, T('Beszédfelismerési hiba:\n%s') % err)
                return
            if res is None:
                return
            words, issues, tmap = res
            pr.checkpoint()
            if clear:
                pr.notes = [n for n in pr.notes if not (n.get('kind') in ('skip', 'repeat', 'extra', 'diff') and a <= n['pos'] <= b)]
            for it in issues:
                pr.notes.append(dict(pos=it['pos'], text=it['text'], done=False, kind=it['kind'],
                                     anchor={'doc': doc, 'pos': it['span'][0]}, span=it['span']))
            if pr.text_map_doc != doc:
                pr.text_map = []
            pr.text_map = sorted([m for m in pr.text_map if not (a <= m[0] < b)] + tmap)
            pr.text_map_doc = doc
            pr.changed()
            win.view.update(); win.notes_refresh(); win.text_marks_refresh()
            self.accept()
            QMessageBox.information(win, APP, T('Kész: %d szó felismerve, %d eltérés a szövegtől.\n'
                                                'Az eltérések a Jelölők ablakban (Shift+N) és a szövegben kiemelve; F2: a következőre ugrik.') % (len(words), len(issues)))
            win.show_notes()
        run_with_progress(self, T('Beszédfelismerés…'), work, done)


# ------------------------------------------------------------------ gépi felolvasás (Hangoskönyv-felolvasó motorjaival)
class TtsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        import tts
        self.win = win
        st = win.settings
        self.setWindowTitle(T('Gépi felolvasás (magyar)'))
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        g = QGridLayout(); lay.addLayout(g)
        r = 0
        g.addWidget(QLabel(T('Hangoskönyv-felolvasó mappája:')), r, 0)
        self.ed_dir = QLineEdit(tts.find(st) or ''); b = QPushButton(T('Tallózás…')); b.clicked.connect(self.browse_dir)
        hb = QHBoxLayout(); hb.addWidget(self.ed_dir, 1); hb.addWidget(b); g.addLayout(hb, r, 1); r += 1
        self.lab_dir = QLabel(); self.lab_dir.setStyleSheet('color:#8a929c'); self.lab_dir.setWordWrap(True); g.addWidget(self.lab_dir, r, 1); r += 1
        g.addWidget(QLabel(T('Mit olvasson fel:')), r, 0)
        tw = win.textwin
        sel = tw.reader.textCursor().selectedText() if tw is not None and tw.path else ''
        self.rb_sel = QRadioButton(T('a kijelölt szöveget (%d karakter)') % len(sel))
        self.rb_vis = QRadioButton(T('a szövegablakban látható résztől a végéig'))
        self.rb_all = QRadioButton(T('az egész dokumentumot'))
        self.rb_own = QRadioButton(T('ezt:'))
        bg = QButtonGroup(self)
        v = QVBoxLayout()
        for w in (self.rb_sel, self.rb_vis, self.rb_all, self.rb_own):
            bg.addButton(w); v.addWidget(w)
        has_doc = tw is not None and bool(tw.path)
        self.rb_sel.setEnabled(bool(sel)); self.rb_vis.setEnabled(has_doc); self.rb_all.setEnabled(has_doc)
        (self.rb_sel if sel else self.rb_own).setChecked(True)
        self.ed_own = QLineEdit(); self.ed_own.setPlaceholderText(T('Írj ide egy mondatot…'))
        v.addWidget(self.ed_own)
        g.addLayout(v, r, 1); r += 1
        g.addWidget(QLabel(T('Hangmotor:')), r, 0)
        self.cb_eng = QComboBox(); g.addWidget(self.cb_eng, r, 1); r += 1
        g.addWidget(QLabel(T('Hang (Piper):')), r, 0)
        self.cb_voice = QComboBox(); g.addWidget(self.cb_voice, r, 1); r += 1
        g.addWidget(QLabel(T('Tempó:')), r, 0)
        self.sp_tempo = QDoubleSpinBox(); self.sp_tempo.setRange(0.6, 1.6); self.sp_tempo.setSingleStep(0.05)
        self.sp_tempo.setValue(float(st.value('tts/tempo', 1.0))); g.addWidget(self.sp_tempo, r, 1); r += 1
        g.addWidget(QLabel(T('Referenciahang (XTTS / VoxCPM):')), r, 0)
        self.ed_ref = QLineEdit(str(st.value('tts/ref', '') or ''))
        b1 = QPushButton(T('Fájl…')); b1.clicked.connect(self.browse_ref)
        b2 = QPushButton(T('A kijelölt szegmens')); b2.clicked.connect(self.ref_from_sel)
        hb = QHBoxLayout(); hb.addWidget(self.ed_ref, 1); hb.addWidget(b1); hb.addWidget(b2); g.addLayout(hb, r, 1); r += 1
        g.addWidget(QLabel(T('A referencia szövege (VoxCPM):')), r, 0)
        self.ed_reftext = QLineEdit(str(st.value('tts/reftext', '') or '')); g.addWidget(self.ed_reftext, r, 1); r += 1
        self.cb_lic = QCheckBox(T('Az XTTS licencét (Coqui CPML – csak nem kereskedelmi célra, a kész hangra is) elfogadom'))
        self.cb_lic.setChecked(str(st.value('tts/xtts_lic', '0')) == '1'); g.addWidget(self.cb_lic, r, 1); r += 1
        note = QLabel(T('Hangklónozáshoz csak olyan ember hangját használd, aki ehhez kifejezetten hozzájárult.'))
        note.setStyleSheet('color:#8a929c'); note.setWordWrap(True); g.addWidget(note, r, 1); r += 1
        g.addWidget(QLabel(T('Kiejtési szótár (nem kötelező):')), r, 0)
        self.ed_kiejt = QLineEdit(str(st.value('tts/kiejtes', '') or ''))
        b = QPushButton(T('Fájl…')); b.clicked.connect(self.browse_kiejt)
        hb = QHBoxLayout(); hb.addWidget(self.ed_kiejt, 1); hb.addWidget(b); g.addLayout(hb, r, 1); r += 1
        g.addWidget(QLabel(T('Szünet mondat / bekezdés után (s):')), r, 0)
        self.sp_ps = QDoubleSpinBox(); self.sp_ps.setRange(0.1, 3); self.sp_ps.setSingleStep(0.05); self.sp_ps.setValue(float(st.value('tts/ps', 0.45)))
        self.sp_pp = QDoubleSpinBox(); self.sp_pp.setRange(0.2, 5); self.sp_pp.setSingleStep(0.1); self.sp_pp.setValue(float(st.value('tts/pp', 1.0)))
        hb = QHBoxLayout(); hb.addWidget(self.sp_ps); hb.addWidget(QLabel('/')); hb.addWidget(self.sp_pp); hb.addStretch(1); g.addLayout(hb, r, 1); r += 1
        g.addWidget(QLabel(T('Hová:')), r, 0)
        self.cb_where = QComboBox()
        self.cb_where.addItem(T('új sávra, az aktuális pozíciótól'), 'cur')
        self.cb_where.addItem(T('új sávra, a projekt végére'), 'end')
        g.addWidget(self.cb_where, r, 1); r += 1
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T('Felolvasás'))
        bb.accepted.connect(self.go); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.ok_btn = bb.button(QDialogButtonBox.Ok)
        self.ed_dir.editingFinished.connect(self.load_dir)
        self.cb_eng.currentIndexChanged.connect(self.update_eng)
        self.load_dir()

    def browse_dir(self):
        d = QFileDialog.getExistingDirectory(self, T('A Hangoskönyv-felolvasó mappája (benne a core és a venv mappa)'), self.ed_dir.text())
        if d:
            self.ed_dir.setText(d); self.load_dir()

    def load_dir(self):
        import tts
        d = self.ed_dir.text().strip()
        self.cb_eng.clear(); self.cb_voice.clear()
        if not tts.valid(d):
            self.lab_dir.setText(T('Nem található a felolvasó (core\\motorok.py és venv kell). Először futtasd a felolvasó telepites.bat-ját, '
                                   'majd a hangok_letoltese.bat-ot.'))
            self.ok_btn.setEnabled(False); return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            av = tts.engines_available(d)
        finally:
            QApplication.restoreOverrideCursor()
        for k, n in tts.ENGINES:
            self.cb_eng.addItem(T(n) + ('' if av.get(k) else T('  (nincs telepítve)')), k)
            if not av.get(k):
                it = self.cb_eng.model().item(self.cb_eng.count() - 1); it.setEnabled(False)
        ExportDialog._set_combo(self.cb_eng, self.win.settings.value('tts/engine', 'piper'))
        for v in tts.voices(d):
            nm = os.path.basename(v).replace('.onnx', '')
            self.cb_voice.addItem(nm.replace('hu_HU-', '').replace('-medium', '').capitalize() + '  (' + nm + ')', v)
        ExportDialog._set_combo(self.cb_voice, self.win.settings.value('tts/voice', ''))
        self.lab_dir.setText(T('Telepített hangmotorok: %s;  Piper-hangok: %d') % (
            ', '.join(k for k, ok in av.items() if ok) or '–', self.cb_voice.count()))
        self.ok_btn.setEnabled(any(av.values()))
        self.update_eng()

    def update_eng(self):
        e = self.cb_eng.currentData()
        self.cb_voice.setEnabled(e == 'piper')
        for w in (self.ed_ref, self.cb_lic):
            w.setEnabled(e in ('xtts', 'voxcpm') if w is self.ed_ref else e == 'xtts')
        self.ed_reftext.setEnabled(e == 'voxcpm')

    def browse_ref(self):
        p, _ = QFileDialog.getOpenFileName(self, T('Referenciahang (WAV, 6–30 s tiszta beszéd)'), self.ed_ref.text(), 'WAV (*.wav)')
        if p:
            self.ed_ref.setText(p)

    def browse_kiejt(self):
        p, _ = QFileDialog.getOpenFileName(self, T('Kiejtési szótár (kiejtes.csv)'), self.ed_kiejt.text(), 'CSV (*.csv);;*.*')
        if p:
            self.ed_kiejt.setText(p)

    def ref_from_sel(self):
        """A kijelölt szegmens hangja referenciaként (WAV a projekt felvételi mappájába)."""
        import audio
        sel = self.win.selected()
        if len(sel) != 1:
            QMessageBox.information(self, APP, T('Jelölj ki egyetlen szegmenst (6–30 s tiszta beszéd).')); return
        p = sel[0][1]
        af = audio.get_file(p.path)
        if af is None:
            return
        pr = self.win.project
        n = min(p.length, int(pr.rate * 30))
        x = af.read(p.src, n).mean(1)
        d = os.path.join(self.win.rec_folder(), 'Felolvaso')
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, 'referencia_%s.wav' % export.safe_name(p.name))
        w = audio.WavWriter(out, af.rate, '24'); w.write(x); w.close()
        self.ed_ref.setText(out)

    def text_and_offset(self):
        tw = self.win.textwin
        if self.rb_own.isChecked():
            return self.ed_own.text().strip(), None, 0
        doc = tw.plain_text()
        if self.rb_sel.isChecked():
            c = tw.reader.textCursor()
            return doc[c.selectionStart():c.selectionEnd()], tw.path, c.selectionStart()
        if self.rb_vis.isChecked():
            a = (tw.anchor() or {}).get('pos', 0)
            return doc[a:], tw.path, a
        return doc, tw.path, 0

    def settings_dict(self):
        e = self.cb_eng.currentData()
        b = {'motor': e}
        if e == 'piper':
            b['piper_modell'] = self.cb_voice.currentData() or ''
            b['piper_tempo'] = round(1.0 / self.sp_tempo.value(), 3)
        elif e == 'xtts':
            b['xtts_licenc_elfogadva'] = self.cb_lic.isChecked()
            b['referencia'] = [self.ed_ref.text().strip()] if self.ed_ref.text().strip() else []
            b['xtts_tempo'] = self.sp_tempo.value()
            b['xtts_homerseklet'] = 0.65
        elif e == 'voxcpm':
            b['referencia'] = [self.ed_ref.text().strip()] if self.ed_ref.text().strip() else []
            b['referencia_szoveg'] = self.ed_reftext.text().strip()
        return b

    def go(self):
        import tts
        win, pr = self.win, self.win.project
        st = win.settings
        d = self.ed_dir.text().strip()
        text, doc, off = self.text_and_offset()
        if not text.strip():
            QMessageBox.information(self, APP, T('Nincs felolvasandó szöveg.')); return
        b = self.settings_dict()
        if b['motor'] == 'piper' and not b.get('piper_modell'):
            QMessageBox.information(self, APP, T('Nincs Piper-hang. Futtasd a felolvasó hangok_letoltese.bat-ját.')); return
        if b['motor'] == 'xtts' and not b.get('xtts_licenc_elfogadva'):
            QMessageBox.information(self, APP, T('Az XTTS-hez el kell fogadnod a licencét (nem kereskedelmi célra).')); return
        for k, v in (('tts/dir', d), ('tts/engine', b['motor']), ('tts/voice', self.cb_voice.currentData() or ''),
                     ('tts/tempo', self.sp_tempo.value()), ('tts/ref', self.ed_ref.text()), ('tts/reftext', self.ed_reftext.text()),
                     ('tts/xtts_lic', '1' if self.cb_lic.isChecked() else '0'), ('tts/kiejtes', self.ed_kiejt.text()),
                     ('tts/ps', self.sp_ps.value()), ('tts/pp', self.sp_pp.value())):
            st.setValue(k, v)
        folder = os.path.join(win.rec_folder(), 'Felolvaso')
        k = 1
        while os.path.exists(os.path.join(folder, 'Felolvaso_%03d.wav' % k)):
            k += 1
        out = os.path.join(folder, 'Felolvaso_%03d.wav' % k)
        job = dict(mode='doc', text=text, settings=b, rate=pr.rate, out=out, kiejtes=self.ed_kiejt.text().strip() or None,
                   pause_sentence=self.sp_ps.value(), pause_paragraph=self.sp_pp.value(),
                   cache=os.path.join(folder, 'gyorsitotar'), seed=1)
        start = win.engine.pos if self.cb_where.currentData() == 'cur' else export.project_end(pr)
        voice = self.cb_voice.currentText().split('  (')[0] if b['motor'] == 'piper' else b['motor'].upper()
        win.stop()

        def work(prog, cancel):
            return tts.run(d, job, progress=lambda f, m: prog(f, m), cancel=cancel)

        def done(res, err):
            if err is not None:
                if str(err) != 'cancel':
                    QMessageBox.warning(self, APP, T('Felolvasási hiba:\n%s') % err)
                return
            if res is None:
                return
            place_tts(win, res, out, start, b, job, voice, doc, off, text)
            self.accept()
        run_with_progress(self, T('Gépi felolvasás…'), work, done)


def _words_map(text, a, b, t0, t1):
    """Egy mondat szavainak becsült időpontjai (a szövegablak szóról szóra követéséhez)."""
    import re as _re
    seg = text[a:b]
    ws = [m.start() for m in _re.finditer(r'\w+', seg)]
    if not ws:
        return [[t0, a]]
    L = max(1, len(seg))
    return [[int(t0 + (t1 - t0) * (w / L)), a + w] for w in ws]


def place_tts(win, res, path, start, settings, job, voice, doc, off, text):
    """A felolvasott hang új sávra, mondatonként külön szegmensként (így egy-egy mondat újragenerálható)."""
    from model import Track, Part
    import audio
    pr = win.project
    pr.checkpoint()
    t = Track(T('Felolvasó – %s') % voice)
    t.out = 'M'
    pr.tracks.append(t)
    ti = len(pr.tracks) - 1
    jobs = pr.__dict__.setdefault('tts_jobs', [])
    meta = pr.__dict__.setdefault('tts_meta', {})
    jobs.append(dict(settings=settings, kiejtes=job.get('kiejtes'), cache=job.get('cache'), rate=job['rate']))
    jn = len(jobs) - 1
    tmap = []
    for s in res['sentences']:
        nm = ' '.join(s['norm'].split()[:6])[:40]
        p = Part(nm, os.path.abspath(path), start + s['start'], s['start'], s['length'])
        t.parts.append(p)
        meta['%s|%d' % (p.path, p.src)] = dict(text=s['norm'], seed=s.get('seed', 1), job=jn)
        if doc:
            wm = _words_map(text, s['char'][0], s['char'][1], p.pos, p.end)
            for x in wm:
                x[1] += off
            tmap += wm
    t.sort()
    if doc and tmap:
        if pr.text_map_doc != doc:
            pr.text_map = []
        lo, hi = start, start + res['length']
        pr.text_map = sorted([m for m in pr.text_map if not (lo <= m[0] < hi)] + tmap)
        pr.text_map_doc = doc
    audio.forget(path)
    pr.changed()
    win.view.cur_track = ti
    win.mixer_rebuild(); win.pool_refresh(); win.refresh()
    win.analyze_peaks([path]) if hasattr(win, 'analyze_peaks') else None
    win.status.setText(T('Felolvasva: %d mondat, %s – a(z) %d. sávon. Jobb klikk egy mondaton: új változat.') % (
        len(res['sentences']), tc(res['length'], pr.rate), ti + 1))


def tts_regen(win, ti, part, new_text=None):
    """Egy felolvasott mondat új változata (vagy javított szöveggel újra); a sáv további része igazodik."""
    import tts
    pr = win.project
    meta = getattr(pr, 'tts_meta', {}) or {}
    m = meta.get('%s|%d' % (part.path, part.src))
    if not m:
        return
    jb = pr.tts_jobs[m['job']]
    d = tts.find(win.settings)
    if not d:
        QMessageBox.information(win, APP, T('Nem található a Hangoskönyv-felolvasó.')); return
    seed = m['seed'] + 1 if new_text is None else m['seed']
    folder = os.path.dirname(part.path)
    k = 1
    while os.path.exists(os.path.join(folder, 'Mondat_%04d.wav' % k)):
        k += 1
    out = os.path.join(folder, 'Mondat_%04d.wav' % k)
    job = dict(mode='one', text=new_text if new_text is not None else m['text'], normalized=new_text is None,
               settings=jb['settings'], rate=pr.rate, out=out, kiejtes=jb.get('kiejtes'), cache=jb.get('cache'), seed=seed)
    win.stop()

    def work(prog, cancel):
        return tts.run(d, job, progress=lambda f, msg: prog(f, msg), cancel=cancel)

    def done(res, err):
        if err is not None:
            if str(err) != 'cancel':
                QMessageBox.warning(win, APP, T('Felolvasási hiba:\n%s') % err)
            return
        if res is None:
            return
        from model import Part
        import audio
        pr.checkpoint()
        t = pr.tracks[ti]
        old = next((q for q in t.parts if q.path == part.path and q.src == part.src and q.pos == part.pos), None)
        if old is None:
            return
        L = int(res['length'])
        delta = L - old.length
        for q in t.parts:
            if q is not old and q.pos >= old.end:
                q.pos += delta
        pr.text_map = [[tm + (delta if tm >= old.end else 0), c] for tm, c in pr.text_map]
        np_ = Part(old.name, os.path.abspath(out), old.pos, 0, L)
        np_.lane, np_.off = old.lane, old.off
        t.parts[t.parts.index(old)] = np_
        meta['%s|%d' % (np_.path, 0)] = dict(text=job['text'] if new_text is None else new_text, seed=seed, job=m['job'])
        t.sort()
        audio.forget(out)
        pr.changed(); win.refresh()
        win.analyze_peaks([out]) if hasattr(win, 'analyze_peaks') else None
        win.status.setText(T('Új változat (%d.) – Ctrl+Z: vissza az előzőre.') % seed)
    run_with_progress(win, T('Mondat újragenerálása…'), work, done)


# ------------------------------------------------------------------ hangszín-illesztés és szájzaj
def _new_wav(win, sub, base):
    d = os.path.join(win.rec_folder(), sub)
    os.makedirs(d, exist_ok=True)
    k = 1
    stem = export.safe_name(os.path.splitext(os.path.basename(base))[0])[:40]
    while os.path.exists(os.path.join(d, '%s_%03d.wav' % (stem, k))):
        k += 1
    return os.path.join(d, '%s_%03d.wav' % (stem, k))


def _profile_of_parts(parts, rate):
    import voicefx
    chunks = []
    for p in parts:
        try:
            x, _a, _r = voicefx.read_region(p.path, p.src, p.length)
            chunks.append(x * float((p.g0 + p.g1) / 2))
        except Exception:
            pass
    return voicefx.speech_profile(chunks, rate) if chunks else None


def set_match_ref(win):
    pr = win.project
    sel = [p for _, p in win.selected() if not p.off and not p.muted]
    if not sel:
        QMessageBox.information(win, APP, T('Jelöld ki a referenciának szánt szegmens(eke)t – az eredeti felvételből, ahogy szólnia kell.')); return
    prof = _profile_of_parts(sel, pr.rate)
    if prof is None:
        QMessageBox.information(win, APP, T('A kijelölésben nincs elég beszéd a hangszín méréséhez.')); return
    pr.match_ref = dict(bands=[float(v) for v in prof['bands']], rms_db=prof['rms_db'], rate=prof['rate'],
                        desc='%s (%s)' % (sel[0].name, tc(sum(p.length for p in sel), pr.rate)))
    pr.changed()
    win.status.setText(T('Hangszín-referencia: %s – most jelöld ki a javítást, és: Hangszín illesztése') % pr.match_ref['desc'])


class MatchDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        pr = win.project
        self.setWindowTitle(T('Hangszín és hangerő illesztése'))
        self.resize(520, 260)
        lay = QVBoxLayout(self)
        self.targets = [(ti, p) for ti, p in win.selected() if not p.off]
        ref = getattr(pr, 'match_ref', None)
        txt = (T('Referencia: %s') % ref['desc']) if ref else T('Referencia: nincs beállítva – a sáv előző 60 másodpercének anyaga lesz (a kijelölésen kívül).')
        lab = QLabel(txt + '\n' + T('Illesztendő: %d kijelölt szegmens') % len(self.targets)); lab.setWordWrap(True)
        lay.addWidget(lab)
        g = QGridLayout(); lay.addLayout(g)
        g.addWidget(QLabel(T('Mérték:')), 0, 0)
        self.sp_amt = QDoubleSpinBox(); self.sp_amt.setRange(10, 100); self.sp_amt.setSuffix(' %'); self.sp_amt.setValue(float(win.settings.value('match/amount', 100)))
        g.addWidget(self.sp_amt, 0, 1)
        g.addWidget(QLabel(T('Legnagyobb hangszín-korrekció:')), 1, 0)
        self.sp_max = QDoubleSpinBox(); self.sp_max.setRange(2, 18); self.sp_max.setSuffix(' dB'); self.sp_max.setValue(float(win.settings.value('match/max', 10)))
        g.addWidget(self.sp_max, 1, 1)
        self.cb_loud = QCheckBox(T('A hangerőt is illessze')); self.cb_loud.setChecked(str(win.settings.value('match/loud', '1')) == '1')
        g.addWidget(self.cb_loud, 2, 1)
        note = QLabel(T('Új hangfájl készül (az eredeti megmarad); Ctrl+Z visszaállítja.')); note.setStyleSheet('color:#8a929c')
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T('Illesztés'))
        bb.accepted.connect(self.go); bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        bb.button(QDialogButtonBox.Ok).setEnabled(bool(self.targets))

    def go(self):
        import voicefx
        win, pr = self.win, self.win.project
        st = win.settings
        amt, mx, loud = self.sp_amt.value() / 100, self.sp_max.value(), self.cb_loud.isChecked()
        st.setValue('match/amount', self.sp_amt.value()); st.setValue('match/max', mx); st.setValue('match/loud', '1' if loud else '0')
        ref = getattr(pr, 'match_ref', None)
        if ref:
            ref = dict(ref, bands=np.array(ref['bands']))
        else:
            ti0, p0 = min(self.targets, key=lambda tp: tp[1].pos)
            ids = {p.id for _, p in self.targets}
            a = max(0, p0.pos - 60 * pr.rate)
            near = [q for q in pr.tracks[ti0].parts if q.id not in ids and not q.off and not q.muted and q.end > a and q.pos < p0.pos]
            ref = _profile_of_parts(near, pr.rate)
            if ref is None:
                QMessageBox.information(self, APP, T('Nincs referencia: állíts be egyet (jobb klikk → Hangszín-referencia), vagy legyen eredeti anyag a javítás előtt ugyanazon a sávon.'))
                return
        jobs = [(ti, p, p.path, p.src, p.length) for ti, p in self.targets]
        outs = [_new_wav(win, 'Illesztett', p.path) for _, p, *_ in jobs]
        win.stop()

        def work(prog, cancel):
            res = []
            for k, ((ti, p, path, src, ln), out) in enumerate(zip(jobs, outs)):
                if cancel():
                    break
                prog(k / len(jobs), p.name)
                try:
                    off, info = voicefx.apply_match(path, src, ln, ref, out, amt, loud, mx)
                    res.append((p, out, off, info, None))
                except Exception as e:
                    res.append((p, None, 0, None, str(e)))
            return res

        def done(res, err):
            if err is not None or res is None:
                if err is not None:
                    QMessageBox.warning(self, APP, str(err))
                return
            pr.checkpoint()
            ok = 0
            ids = {}
            for p, out, off, info, e in res:
                if out is None:
                    continue
                for _ti, q in pr.all_parts():
                    if q.id == p.id:
                        q.path, q.src = os.path.abspath(out), off
                        q.name = (q.name[:19] + ' ≈')[:23]
                        ids[q.id] = info
                        ok += 1
                audio.forget(out)
            pr.changed(); win.refresh(); win.pool_refresh()
            if hasattr(win, 'analyze_peaks'):
                win.analyze_peaks([o for _p, o, *_r in res if o])
            g = [i['gain_db'] for i in ids.values() if i]
            win.status.setText(T('Illesztve: %d szegmens (hangerő-korrekció %s) – Ctrl+Z visszaállítja.') % (
                ok, ', '.join('%+.1f dB' % v for v in g[:4]) + (' …' if len(g) > 4 else '')))
            self.accept()
        run_with_progress(self, T('Hangszín illesztése…'), work, done)


class MouthDialog(QDialog):
    """Szájcsattanások javítása és levegővételek halkítása: előbb listát mutat, a kiválasztottakat hajtja végre."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T('Szájzaj és levegővételek'))
        self.resize(620, 560)
        lay = QVBoxLayout(self)
        g = QGridLayout(); lay.addLayout(g)
        g.addWidget(QLabel(T('Hol:')), 0, 0)
        self.cb_where = QComboBox()
        if win.selected():
            self.cb_where.addItem(T('a kijelölt szegmensekben'), 'sel')
        self.cb_where.addItem(T('az aktuális sávon (L–R, ha van; különben az egészen)'), 'track')
        g.addWidget(self.cb_where, 0, 1)
        self.cb_click = QCheckBox(T('Szájcsattanások, kattanások javítása')); self.cb_click.setChecked(True); g.addWidget(self.cb_click, 1, 1)
        g.addWidget(QLabel(T('Érzékenység:')), 2, 0)
        self.sp_sens = QDoubleSpinBox(); self.sp_sens.setRange(10, 100); self.sp_sens.setSuffix(' %')
        self.sp_sens.setValue(float(win.settings.value('mouth/sens', 50))); g.addWidget(self.sp_sens, 2, 1)
        self.cb_breath = QCheckBox(T('Levegővételek halkítása')); self.cb_breath.setChecked(True); g.addWidget(self.cb_breath, 3, 1)
        g.addWidget(QLabel(T('Levegővétel halkítása:')), 4, 0)
        self.sp_bdb = QDoubleSpinBox(); self.sp_bdb.setRange(-60, -3); self.sp_bdb.setSuffix(' dB')
        self.sp_bdb.setValue(float(win.settings.value('mouth/breath_db', -10))); g.addWidget(self.sp_bdb, 4, 1)
        b = QPushButton(T('Elemzés')); b.clicked.connect(self.analyze); g.addWidget(b, 5, 0)
        self.lab = QLabel(''); g.addWidget(self.lab, 5, 1)
        self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels(['', T('Idő'), T('Típus')])
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.cellDoubleClicked.connect(self.listen)
        lay.addWidget(self.tbl, 1)
        lay.addWidget(QLabel(T('Dupla kattintás: meghallgatás (1 s-mal előtte indul). A pipát vedd ki, amit nem kell javítani.')))
        hb = QHBoxLayout()
        b = QPushButton(T('Mind')); b.clicked.connect(lambda: self.check_all(True)); hb.addWidget(b)
        b = QPushButton(T('Egyik sem')); b.clicked.connect(lambda: self.check_all(False)); hb.addWidget(b)
        hb.addStretch(1)
        self.b_apply = QPushButton(T('Végrehajtás')); self.b_apply.clicked.connect(self.apply); self.b_apply.setEnabled(False); hb.addWidget(self.b_apply)
        b = QPushButton(T('Bezárás')); b.clicked.connect(self.accept); hb.addWidget(b)
        lay.addLayout(hb)
        self.found = []           # (pos, kind, ti, part_id, local_index_or_range)

    def scope(self):
        win, pr = self.win, self.win.project
        if self.cb_where.currentData() == 'sel':
            return [(ti, p) for ti, p in win.selected() if not p.off and not p.muted]
        ti = win.view.cur_track
        if not (0 <= ti < len(pr.tracks)):
            return []
        a, b = (pr.loc_l, pr.loc_r) if pr.loc_r > pr.loc_l else (0, 1 << 62)
        return [(ti, p) for p in pr.tracks[ti].parts if not p.off and not p.muted and p.end > a and p.pos < b]

    def analyze(self):
        import voicefx
        win, pr = self.win, self.win.project
        parts = self.scope()
        if not parts:
            self.lab.setText(T('Nincs mit elemezni.')); return
        sens = self.sp_sens.value() / 100
        win.settings.setValue('mouth/sens', self.sp_sens.value()); win.settings.setValue('mouth/breath_db', self.sp_bdb.value())
        do_c, do_b = self.cb_click.isChecked(), self.cb_breath.isChecked()
        jobs = [(ti, p.id, p.path, p.src, p.length, p.pos) for ti, p in parts]

        def work(prog, cancel):
            out = []
            for k, (ti, pid, path, src, ln, pos) in enumerate(jobs):
                if cancel():
                    break
                prog(k / len(jobs))
                x, a, rate = voicefx.read_region(path, src, ln)
                if do_c:
                    for c in voicefx.find_clicks(x, rate, sens):
                        out.append((pos + c, 'click', ti, pid, c))
                if do_b:
                    for s, e in voicefx.find_breaths(x, rate):
                        out.append((pos + s, 'breath', ti, pid, (s, e)))
            return sorted(out, key=lambda r: r[0])

        def done(res, err):
            if err is not None:
                QMessageBox.warning(self, APP, str(err)); return
            self.found = res or []
            self.tbl.setRowCount(len(self.found))
            for r, (pos, kind, ti, pid, info) in enumerate(self.found):
                it = QTableWidgetItem(); it.setCheckState(Qt.Checked); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                self.tbl.setItem(r, 0, it)
                self.tbl.setItem(r, 1, QTableWidgetItem(tc(pos, pr.rate)))
                lab = T('szájcsattanás') if kind == 'click' else T('levegővétel (%.2f s)') % ((info[1] - info[0]) / pr.rate)
                self.tbl.setItem(r, 2, QTableWidgetItem('%d. %s – %s' % (ti + 1, T('sáv'), lab)))
            nc = sum(1 for f in self.found if f[1] == 'click')
            self.lab.setText(T('%d csattanás, %d levegővétel') % (nc, len(self.found) - nc))
            self.b_apply.setEnabled(bool(self.found))
        run_with_progress(self, T('Elemzés…'), work, done)

    def check_all(self, on):
        for r in range(self.tbl.rowCount()):
            self.tbl.item(r, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def listen(self, r, _c=0):
        win = self.win
        pos = self.found[r][0]
        win.stop(); win.locate(max(0, pos - win.project.rate)); win.view.ensure_visible(pos, center=True); win.play()

    def apply(self):
        import voicefx
        win, pr = self.win, self.win.project
        chosen = [f for r, f in enumerate(self.found) if self.tbl.item(r, 0).checkState() == Qt.Checked]
        if not chosen:
            return
        win.stop()
        pr.checkpoint()
        byid = {q.id: (ti, q) for ti, q in pr.all_parts()}
        clicks, breaths = {}, []
        for pos, kind, ti, pid, info in chosen:
            if kind == 'click':
                clicks.setdefault(pid, []).append(info)
            else:
                breaths.append((ti, pid, pos, pos + (info[1] - info[0])))
        nc = nb = 0
        for pid, cl in clicks.items():
            if pid not in byid:
                continue
            ti, p = byid[pid]
            m = int(voicefx.MARGIN_S * pr.rate)
            x, a, rate = voicefx.read_region(p.path, p.src - m, p.length + 2 * m)
            off = p.src - a
            y = voicefx.repair_clicks(x, rate, [c + off for c in cl])
            out = _new_wav(win, 'Javitott', p.path)
            w = audio.WavWriter(out, rate, '32f', y.shape[1]); w.write(y if y.shape[1] > 1 else y[:, 0]); w.close()
            audio.forget(out)
            p.path, p.src = os.path.abspath(out), off
            nc += len(cl)
        gain = 10 ** (self.sp_bdb.value() / 20)
        for ti, pid, a, b in sorted(breaths, key=lambda r: -r[2]):
            t = pr.tracks[ti]
            host = next((q for q in t.parts if not q.off and q.pos <= a and q.end >= b), None)
            if host is not None and voicefx.duck_breath(pr, ti, host, a, b, gain):
                nb += 1
        pr.changed(); win.refresh(); win.pool_refresh()
        new = sorted({q.path for _t, q in pr.all_parts() if q.path and audio.cached_peaks(q.path) is None})
        if new:
            win.analyze_peaks(new)                        # a javított fájlok hullámformája
        self.win.status.setText(T('Javítva: %d csattanás, %d levegővétel halkítva (%g dB) – Ctrl+Z visszaállítja.') % (nc, nb, self.sp_bdb.value()))
        self.found = []; self.tbl.setRowCount(0); self.b_apply.setEnabled(False)
        self.lab.setText(T('Kész.'))


# ======================================================================================
# Kijelölt szegmensek bounce-olása egyetlen szegmensbe (vágások, fade-ek, hangerők „beégetve”)
def render_parts(parts, rate, path, fmt, xfade_ms=3.0, prog=None, cancel=None):
    """A szegmensek (egy sávról) összeszámolása egy fájlba, pontosan úgy, ahogy a lejátszás szól:
    hangerő-rámpák, fade-ek és a nem folytatólagos illesztéseken az automatikus áttűnés.
    A sáv fadere, panorámája és pluginjei nincsenek benne. Visszaad: (kezdet, hossz, csatornák, csúcs)."""
    import numpy as np
    act = sorted([p for p in parts if not p.muted and not p.off and p.path and audio.get_file(p.path) is not None],
                 key=lambda p: p.pos)
    if not act:
        raise RuntimeError(T('A kijelölésben nincs megszólaló szegmens.'))
    a = min(p.pos for p in act)
    b = max(p.end for p in act)
    ch = 2 if any(audio.get_file(p.path).channels >= 2 for p in act) else 1
    F = int(rate * xfade_ms / 1000)
    items = []
    for k, p in enumerate(act):
        fi = fo = F
        if F:
            q = act[k - 1] if k else None
            if q is not None and q.end == p.pos and q.path == p.path and q.src + q.length == p.src:
                fi = 0
            r = act[k + 1] if k + 1 < len(act) else None
            if r is not None and r.pos == p.end and r.path == p.path and p.src + p.length == r.src:
                fo = 0
            fi, fo = min(fi, p.length // 2), min(fo, p.length // 2)
            if p.pos == a:
                fi = 0                 # a bounce széleit a lejátszás úgyis áttűnteti, ne legyen kétszer
            if p.end == b:
                fo = 0
        items.append((p, fi, fo))
    w = audio.WavWriter(path, rate, fmt, ch)
    peak = 0.0
    step = rate * 10
    try:
        for c0 in range(a, b, step):
            if cancel and cancel():
                raise RuntimeError(T('Megszakítva.'))
            if prog:
                prog((c0 - a) / max(1, b - a))
            c1 = min(b, c0 + step)
            out = np.zeros((c1 - c0, ch), np.float32)
            for p, fi, fo in items:
                s0, s1 = max(p.pos, c0), min(p.end, c1)
                if s1 <= s0:
                    continue
                af = audio.get_file(p.path)
                x = af.read(p.src + (s0 - p.pos), s1 - s0)
                t = np.arange(s0 - p.pos, s1 - p.pos, dtype=np.float64)
                g = p.g0 + (p.g1 - p.g0) * t / max(1, p.length)
                if fi:
                    g = g * np.minimum(1.0, (t + 0.5) / fi)
                if fo:
                    g = g * np.minimum(1.0, (p.length - t - 0.5) / fo)
                g = g.astype(np.float32)[:, None]
                n = len(x)
                if x.shape[1] >= ch:
                    out[s0 - c0:s0 - c0 + n] += x[:, :ch] * g
                else:                                     # mono szegmens sztereó bounce-ban: mindkét oldalra
                    out[s0 - c0:s0 - c0 + n] += x[:, :1] * g
            if len(out):
                peak = max(peak, float(np.abs(out).max()))
            w.write(out if ch > 1 else out[:, 0])
    except Exception:
        w.close()
        try:
            os.remove(path)
        except OSError:
            pass
        raise
    w.close()
    audio.forget(path)
    return a, b - a, ch, peak


def bounce_selection(win):
    """A kijelölt szegmensek sávonként egy-egy új szegmenssé számolva (mint a Cubase „Bounce Selection”)."""
    pr = win.project
    sel = [(ti, p) for ti, p in win.selected() if not p.off]
    if not sel:
        QMessageBox.information(win, APP, T('Jelölj ki egy vagy több szegmenst (pl. egy összevágott, formázott zenét).'))
        return
    if win.engine.recorder.state != 'idle':
        return
    by = {}
    for ti, p in sel:
        by.setdefault(ti, []).append(p)
    fmt = win.rec_fmt()
    xf = win.xfade_ms()
    jobs = []
    for ti, ps in sorted(by.items()):
        first = min(ps, key=lambda q: q.pos)
        jobs.append((ti, [q.id for q in ps], list(ps), _new_wav(win, 'Bounce', first.name or 'bounce'), first.name))

    def work(prog, cancel):
        out = []
        for k, (ti, ids, ps, path, name) in enumerate(jobs):
            res = render_parts(ps, pr.rate, path, fmt, xf,
                               prog=lambda f, k=k: prog((k + f) / len(jobs), T('%d. sáv') % (ti + 1)), cancel=cancel)
            out.append((ti, ids, path, name, res))
        return out

    def done(res, err):
        if err is not None:
            QMessageBox.warning(win, APP, str(err)); return
        if not res:
            return
        win.stop()
        pr.checkpoint()
        clip = []
        new_ids = set()
        for ti, ids, path, name, (a, ln, ch, peak) in res:
            t = pr.tracks[ti]
            t.parts = [q for q in t.parts if q.id not in ids]
            np_ = model.Part((name or 'Bounce')[:20] + ' bnc', os.path.abspath(path), a, 0, ln)
            t.parts.append(np_); t.sort()
            new_ids.add(np_.id)
            if peak > 1.0 and fmt != '32f':
                clip.append('%d. %s (%+.1f dB)' % (ti + 1, T('sáv'), 20 * math.log10(peak)))
        win.view.sel = new_ids
        pr.changed(); win.refresh(); win.pool_refresh()
        msg = T('Bounce kész: %d szegmens lett egy – Ctrl+Z visszaállítja az eredeti darabokat.') % len(sel)
        win.analyze_peaks([os.path.abspath(r[2]) for r in res], msg)      # az új fájl hullámformája
        win.status.setText(msg)
        if clip:
            QMessageBox.warning(win, APP, T('A bounce túlvezérelt (0 dB fölött), a fájl torzít:\n%s\n\n'
                                            'Halkítsd a szegmenseket, vagy állítsd a felvételi formátumot 32 bit float-ra, és csináld újra.')
                                % '\n'.join(clip))
    run_with_progress(win, T('Bounce…'), work, done)
