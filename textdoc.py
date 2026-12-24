# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – szövegablak (a felolvasandó szöveg: PDF, TXT, DOC, DOCX, RTF).

Külön ablak, teljes képernyőre nagyítható (F11), állítható betűmérettel és színnel.
A szóköz és a számbillentyűzet felvételi gombjai a SoundPicture-nek mennek tovább, így olvasás
közben is lehet indítani/megállítani; a nyilak és a lapozók a szöveget görgetik."""
import os, re, struct, zipfile, html, hashlib
import xml.etree.ElementTree as ET
from i18n import T
from PySide6.QtCore import Qt, QTimer, QPointF
from PySide6.QtGui import QFont, QKeySequence, QTextDocument, QTextCursor, QPalette, QColor, QShortcut
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QLabel, QComboBox, QLineEdit,
                               QTextBrowser, QStackedWidget, QFileDialog, QMessageBox, QCheckBox)

TEXT_EXT = ('.txt', '.pdf', '.doc', '.docx', '.rtf')


def is_text(p):
    return p.lower().endswith(TEXT_EXT)


class TextError(Exception):
    pass


# ------------------------------------------------------------------ beolvasók
def _decode(b):
    if b[:3] == b'\xef\xbb\xbf':
        return b[3:].decode('utf-8', 'replace')
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16', 'replace')
    if len(b) > 4 and b[1:4:2] == b'\0\0' and b[0] and b[2]:          # BOM nélküli UTF-16
        return b.decode('utf-16le', 'replace')
    try:
        return b.decode('utf-8')
    except UnicodeDecodeError:
        return b.decode('cp1250', 'replace')                        # régi magyar Windows-szöveg


def _plain_html(text):
    paras = re.split(r'\n\s*\n', text.replace('\r\n', '\n').replace('\r', '\n'))
    return ''.join('<p>%s</p>' % html.escape(p).replace('\n', '<br>') for p in paras if p.strip())


def load_txt(path):
    with open(path, 'rb') as f:
        return _plain_html(_decode(f.read()))


W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def load_docx(path):
    try:
        z = zipfile.ZipFile(path)
        root = ET.fromstring(z.read('word/document.xml'))
    except Exception as e:
        raise TextError(T('A DOCX nem olvasható: %s') % e)
    body = root.find(W + 'body')
    out = []

    def para(p, in_table=False):
        ppr = p.find(W + 'pPr')
        style = ''
        align = ''
        if ppr is not None:
            ps = ppr.find(W + 'pStyle')
            if ps is not None:
                style = (ps.get(W + 'val') or '').lower()
            jc = ppr.find(W + 'jc')
            if jc is not None and jc.get(W + 'val') in ('center', 'right'):
                align = jc.get(W + 'val')
        runs = []
        for r in p.iter(W + 'r'):
            rpr = r.find(W + 'rPr')
            b = i = False
            if rpr is not None:
                b = rpr.find(W + 'b') is not None and rpr.find(W + 'b').get(W + 'val') not in ('0', 'false')
                i = rpr.find(W + 'i') is not None and rpr.find(W + 'i').get(W + 'val') not in ('0', 'false')
            txt = []
            for c in r:
                if c.tag == W + 't':
                    txt.append(html.escape(c.text or ''))
                elif c.tag == W + 'tab':
                    txt.append('&nbsp;&nbsp;&nbsp;&nbsp;')
                elif c.tag in (W + 'br', W + 'cr'):
                    txt.append('<br>')
            s = ''.join(txt)
            if not s:
                continue
            if b:
                s = '<b>%s</b>' % s
            if i:
                s = '<i>%s</i>' % s
            runs.append(s)
        s = ''.join(runs)
        if not s.strip() and not in_table:
            return '<p>&nbsp;</p>'
        m = re.search(r'(heading|címsor|cimsor)\s*(\d)', style)
        st = ' style="text-align:%s"' % align if align else ''
        if m or style in ('title', 'cím'):
            lv = int(m.group(2)) if m else 1
            return '<h%d%s>%s</h%d>' % (min(lv, 4), st, s, min(lv, 4))
        return '<p%s>%s</p>' % (st, s)

    for el in (body if body is not None else []):
        if el.tag == W + 'p':
            out.append(para(el))
        elif el.tag == W + 'tbl':
            rows = []
            for tr in el.iter(W + 'tr'):
                cells = ['<td>%s</td>' % ''.join(para(p, True) for p in tc.iter(W + 'p')) for tc in tr.iter(W + 'tc')]
                rows.append('<tr>%s</tr>' % ''.join(cells))
            out.append('<table border="1" cellpadding="4" cellspacing="0">%s</table>' % ''.join(rows))
    return ''.join(out)


def load_doc(path):
    """Régi Word 97–2003 .doc: a fő szöveg a darabtáblából (piece table)."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:5] == b'{\\rtf':
        return load_rtf(path)
    if data[:8] != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
        low = data[:2000].lower()
        if b'<html' in low or b'<body' in low:                         # weblapként mentett .doc
            return _decode(data)
        return load_txt(path)
    import arr2aaf
    try:
        cfb = arr2aaf.CFB(data)
        streams = {e['name']: e for e in cfb.ents if e['typ'] == 2}
        wd = cfb.stream(streams['WordDocument'])
        flags = struct.unpack_from('<H', wd, 0x0A)[0]
        if flags & 0x0100:
            raise TextError(T('A dokumentum jelszóval védett.'))
        tbl = cfb.stream(streams['1Table' if flags & 0x0200 else '0Table'])
        ccp_text = struct.unpack_from('<i', wd, 76)[0]
        fc_clx, lcb_clx = struct.unpack_from('<II', wd, 0x01A2)
        clx = tbl[fc_clx:fc_clx + lcb_clx]
    except TextError:
        raise
    except Exception as e:
        raise TextError(T('A DOC nem olvasható: %s') % e)
    i = 0
    while i < len(clx) and clx[i] == 1:                                # Prc-k átugrása
        i += 3 + struct.unpack_from('<H', clx, i + 1)[0]
    if i >= len(clx) or clx[i] != 2:
        raise TextError(T('A DOC szövegtáblája nem található.'))
    lcb = struct.unpack_from('<I', clx, i + 1)[0]
    plc = clx[i + 5:i + 5 + lcb]
    n = (lcb - 4) // 12
    cps = struct.unpack_from('<%dI' % (n + 1), plc, 0)
    parts = []
    for k in range(n):
        cp0, cp1 = cps[k], cps[k + 1]
        if cp0 >= ccp_text:
            break
        cp1 = min(cp1, ccp_text)
        fc = struct.unpack_from('<I', plc, 4 * (n + 1) + 8 * k + 2)[0]
        cnt = cp1 - cp0
        if fc & 0x40000000:
            off = (fc & ~0x40000000) // 2
            parts.append(wd[off:off + cnt].decode('cp1252', 'replace'))
        else:
            parts.append(wd[fc:fc + 2 * cnt].decode('utf-16le', 'replace'))
    s = ''.join(parts)
    s = re.sub('\x13[^\x13\x14\x15]*\x14', '', s)                      # mezőkód eltüntetése, az eredmény marad
    s = re.sub('\x13[^\x13\x14\x15]*\x15', '', s)
    s = s.replace('\x15', '').replace('\x07\x07', '\r').replace('\x07', '\t').replace('\x0b', '\n').replace('\x0c', '\r').replace('\x01', '').replace('\x08', '')
    paras = s.split('\r')
    return ''.join('<p>%s</p>' % html.escape(p).replace('\n', '<br>') if p.strip() else '<p>&nbsp;</p>' for p in paras)


def load_rtf(path):
    with open(path, 'rb') as f:
        s = f.read().decode('latin-1')
    cp = 'cp1250' if '\\ansicpg1250' in s else 'cp1252'
    out, stack, skip, i = [], [], False, 0
    uc = 1
    while i < len(s):
        c = s[i]
        if c == '{':
            stack.append(skip); i += 1
            if s.startswith('{\\*', i - 1) or re.match(r'\\(fonttbl|colortbl|stylesheet|info|pict|header|footer|listtable|listoverridetable|rsidtbl|themedata|datastore|latentstyles)', s[i:i + 20]):
                skip = True
            continue
        if c == '}':
            skip = stack.pop() if stack else False; i += 1; continue
        if c == '\\':
            m = re.match(r"\\'([0-9a-fA-F]{2})|\\u(-?\d+) ?|\\([a-z]+)(-?\d+)? ?|\\(.)", s[i:])
            i += len(m.group(0))
            if skip:
                continue
            if m.group(1):
                out.append(bytes([int(m.group(1), 16)]).decode(cp, 'replace'))
            elif m.group(2):
                v = int(m.group(2)); out.append(chr(v + 65536 if v < 0 else v))
                for _ in range(uc):                                    # a helyettesítő karakter(ek) átugrása
                    if s.startswith("\\'", i):
                        i += 4
                    elif i < len(s) and s[i] not in '\\{}':
                        i += 1
            elif m.group(3):
                w = m.group(3)
                if w in ('par', 'line'):
                    out.append('\n' if w == 'line' else '\n\n')
                elif w == 'tab':
                    out.append('\t')
                elif w == 'uc':
                    uc = int(m.group(4) or 1)
            elif m.group(5) in '\\{}':
                out.append(m.group(5))
            continue
        if not skip and c not in '\r\n':
            out.append(c)
        i += 1
    return _plain_html(''.join(out))


def load_html(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.docx':
        return load_docx(path)
    if ext == '.doc':
        return load_doc(path)
    if ext == '.rtf':
        return load_rtf(path)
    return load_txt(path)


# ------------------------------------------------------------------ ablak
THEMES = {
    'dark': ('#1b1f26', '#e6e2d8', '#5a4a1a'),
    'light': ('#ffffff', '#151515', '#ffe08a'),
    'sepia': ('#f3e8d0', '#3b2f20', '#e8c56a'),
    'black': ('#000000', '#f0f0f0', '#665c00'),
}
THEME_NAMES = (('dark', 'Sötét'), ('light', 'Világos'), ('sepia', 'Szépia'), ('black', 'Fekete (stúdió)'))
FONTS = ('Segoe UI', 'Georgia', 'Arial', 'Times New Roman', 'Verdana', 'Calibri')


class Reader(QTextBrowser):
    def __init__(self, tw):
        super().__init__()
        self.tw = tw
        self.setOpenLinks(False)
        self.setFrameShape(QTextBrowser.NoFrame)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.tw.zoom(1 if e.angleDelta().y() > 0 else -1); return
        super().wheelEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.tw.apply_margins()

    def keyPressEvent(self, e):
        if not self.tw.key(e):
            super().keyPressEvent(e)


class TextWindow(QWidget):
    def __init__(self, win):
        super().__init__(None, Qt.Window)
        self.win = win
        self.st = win.settings
        self.path = None
        self.kind = None
        self.src_html = ''
        self.marks = []             # kiemelt szövegrészek: [(kezdet, vég, szín)]
        self.cur_mark = None        # a lejátszás követésekor az aktuális szó
        self.setWindowTitle(T('SoundPicture – Szöveg'))
        self.setAcceptDrops(True)
        self.resize(900, 1000)
        g = self.st.value('text/geometry')
        if g is not None:
            try:
                self.restoreGeometry(g)
            except Exception:
                pass
        self.size_pt = float(self.st.value('text/size', 20))
        self.theme = str(self.st.value('text/theme', 'dark'))
        self.font_name = str(self.st.value('text/font', 'Segoe UI'))
        self.wide = str(self.st.value('text/wide', '0')) in ('1', 'true')
        self.spacing = float(self.st.value('text/spacing', 150))

        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.bar = QWidget(); bl = QHBoxLayout(self.bar); bl.setContentsMargins(6, 4, 6, 4); bl.setSpacing(4)
        self.bar.setStyleSheet('QWidget{background:#2a2f38;color:#ddd;} QToolButton{padding:2px 8px;} QLineEdit{background:#1b1f26;border:1px solid #555;padding:2px;} '
                               'QCheckBox::indicator{width:12px;height:12px;border:1px solid #999;background:#1b1f26;} QCheckBox::indicator:checked{background:#6aa0d8;}')

        def btn(text, tip, fn):
            b = QToolButton(); b.setText(text); b.setToolTip(tip); b.clicked.connect(fn); bl.addWidget(b); return b
        btn(T('Megnyitás…'), T('Szöveg megnyitása: PDF, TXT, DOC, DOCX, RTF  (Ctrl+O)'), self.open_dialog)
        btn('A−', T('Kisebb betű  (Ctrl+−, Ctrl+görgő)'), lambda: self.zoom(-1))
        self.lab_size = QLabel(); self.lab_size.setMinimumWidth(42); self.lab_size.setAlignment(Qt.AlignCenter); bl.addWidget(self.lab_size)
        btn('A+', T('Nagyobb betű  (Ctrl++, Ctrl+görgő)'), lambda: self.zoom(1))
        self.cb_font = QComboBox(); self.cb_font.addItems(FONTS); self.cb_font.setCurrentText(self.font_name)
        self.cb_font.setToolTip(T('Betűtípus')); self.cb_font.currentTextChanged.connect(self.set_font); bl.addWidget(self.cb_font)
        self.cb_theme = QComboBox()
        for k, n in THEME_NAMES:
            self.cb_theme.addItem(T(n), k)
        self.cb_theme.setCurrentIndex(max(0, [k for k, _ in THEME_NAMES].index(self.theme) if self.theme in THEMES else 0))
        self.cb_theme.setToolTip(T('Színek')); self.cb_theme.currentIndexChanged.connect(self.set_theme); bl.addWidget(self.cb_theme)
        self.cb_sp = QComboBox()
        for v in (100, 125, 150, 175, 200):
            self.cb_sp.addItem('%d%%' % v, v)
        self.cb_sp.setCurrentIndex(max(0, [100, 125, 150, 175, 200].index(int(self.spacing)) if int(self.spacing) in (100, 125, 150, 175, 200) else 2))
        self.cb_sp.setToolTip(T('Sorköz')); self.cb_sp.currentIndexChanged.connect(self.set_spacing); bl.addWidget(self.cb_sp)
        self.chk_wide = QCheckBox(T('Széles sor')); self.chk_wide.setChecked(self.wide)
        self.chk_wide.setToolTip(T('Kikapcsolva a szöveg kényelmes olvasási szélességű hasábban áll középen'))
        self.chk_wide.toggled.connect(self.set_wide); bl.addWidget(self.chk_wide)
        self.b_pdf = btn(T('PDF-oldal'), T('PDF: eredeti oldalkép vagy csak a szöveg (nagyítható betűvel)'), self.toggle_pdf_mode)
        self.b_pdf.setCheckable(True); self.b_pdf.hide()
        bl.addStretch(1)
        self.find = QLineEdit(); self.find.setPlaceholderText(T('Keresés…  (Ctrl+F, F3)')); self.find.setMaximumWidth(220)
        self.find.returnPressed.connect(self.find_next); bl.addWidget(self.find)
        btn(T('Teljes képernyő'), T('Teljes képernyő be / ki  (F11, Esc)'), self.toggle_full)
        lay.addWidget(self.bar)

        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        self.reader = Reader(self); self.stack.addWidget(self.reader)
        self.pdfview = None
        self.pdfdoc = None
        self.empty_html = '<p style="color:#888">%s</p>' % html.escape(T('Nincs megnyitott szöveg. Megnyitás: Ctrl+O, vagy húzd ide a fájlt (PDF, TXT, DOC, DOCX, RTF).'))
        self.reader.setHtml(self.empty_html)
        for seq, fn in ((QKeySequence.Open, self.open_dialog), (QKeySequence.Find, self.focus_find), ('F3', self.find_next),
                        ('Shift+F3', lambda: self.find_next(back=True)), ('F11', self.toggle_full),
                        ('Ctrl++', lambda: self.zoom(1)), ('Ctrl+=', lambda: self.zoom(1)), ('Ctrl+-', lambda: self.zoom(-1))):
            QShortcut(QKeySequence(seq), self, fn)
        self._pos_timer = QTimer(self); self._pos_timer.setInterval(2000); self._pos_timer.timeout.connect(self.save_pos)
        self._pos_timer.start()
        self.apply_style()

    # ---------- betöltés
    def open_dialog(self):
        d = os.path.dirname(self.path) if self.path else str(self.st.value('text/dir', self.st.value('last_dir', '')))
        p, _ = QFileDialog.getOpenFileName(self, T('Szöveg megnyitása'), d,
                                           T('Szöveg (*.pdf *.txt *.doc *.docx *.rtf);;Minden fájl (*.*)'))
        if p:
            self.load(p)

    def load(self, path, show=True):
        self.save_pos()
        self.marks, self.cur_mark = [], None
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == '.pdf':
                self._load_pdf(path)
            else:
                h = load_html(path)
                self.kind = 'html'
                self.src_html = h
                self.stack.setCurrentWidget(self.reader)
                self.b_pdf.hide()
                self.apply_style()
        except Exception as e:
            QMessageBox.warning(self, T('SoundPicture – Szöveg'), T('A szöveg nem nyitható meg:\n%s\n\n%s') % (path, e))
            return False
        self.path = os.path.abspath(path)
        self.st.setValue('text/dir', os.path.dirname(self.path))
        self.st.setValue('text/last', self.path)
        self.setWindowTitle(T('SoundPicture – Szöveg: %s') % os.path.basename(path))
        pr = self.win.project
        if getattr(pr, 'text_doc', None) != self.path:
            pr.text_doc = self.path
        QTimer.singleShot(50, self.restore_pos)
        QTimer.singleShot(60, self.win.text_marks_refresh)
        if show:
            self.show(); self.raise_(); self.activateWindow()
        return True

    def _load_pdf(self, path):
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPdfWidgets import QPdfView
        if self.pdfview is None:
            self.pdfdoc = QPdfDocument(self)
            self.pdfview = QPdfView(self)
            self.pdfview.setDocument(self.pdfdoc)
            self.pdfview.setPageMode(QPdfView.PageMode.MultiPage)
            self.pdfview.setZoomMode(QPdfView.ZoomMode.FitToWidth)
            self.pdfview.installEventFilter(self)
            self.pdfview.viewport().installEventFilter(self)
            self.stack.addWidget(self.pdfview)
        self.pdfdoc.close()
        err = self.pdfdoc.load(path)
        if self.pdfdoc.status() != QPdfDocument.Status.Ready:
            raise TextError(T('A PDF nem olvasható (%s).') % err)
        self.kind = 'pdf'
        self.b_pdf.show()
        textmode = str(self.st.value('text/pdf_text', '0')) in ('1', 'true')
        self.b_pdf.setChecked(textmode)
        self._pdf_show(textmode)

    def _pdf_text_html(self):
        out = []
        for i in range(self.pdfdoc.pageCount()):
            t = self.pdfdoc.getAllText(i).text()
            t = re.sub(r'-\n(?=[a-záéíóöőúüű])', '', t)             # elválasztás a sorvégen
            out.append(_plain_html(re.sub(r'(?<![.!?:;”"»])\n(?!\n)', ' ', t)))
            out.append('<p style="color:#888;text-align:center">— %d —</p>' % (i + 1))
        return ''.join(out)

    def _pdf_show(self, textmode):
        if textmode:
            self.src_html = self._pdf_text_html()
            self.stack.setCurrentWidget(self.reader)
            self.b_pdf.setText(T('Szöveg'))
        else:
            self.stack.setCurrentWidget(self.pdfview)
            self.b_pdf.setText(T('PDF-oldal'))
        self.apply_style()

    def toggle_pdf_mode(self):
        if self.kind != 'pdf':
            return
        self.save_pos()
        tm = self.b_pdf.isChecked()
        self.st.setValue('text/pdf_text', '1' if tm else '0')
        self._pdf_show(tm)
        QTimer.singleShot(50, self.restore_pos)

    # ---------- szöveghelyek (jelölők, beszédfelismerés, követés)
    def ensure_text_mode(self):
        if self.kind == 'pdf' and self.stack.currentWidget() is not self.reader:
            self.b_pdf.setChecked(True); self.toggle_pdf_mode()

    def plain_text(self):
        """A dokumentum szövege (a karakterhelyek a szövegablakéval egyeznek)."""
        self.ensure_text_mode()
        return self.reader.document().toPlainText()

    def anchor(self):
        """Hol tart most az olvasás (a látható rész eleje)."""
        if not self.path or not self.isVisible():
            return None
        if self.stack.currentWidget() is self.reader:
            return {'doc': self.path, 'pos': self.reader.cursorForPosition(self.reader.viewport().rect().topLeft()).position()}
        try:
            return {'doc': self.path, 'page': int(self.pdfview.pageNavigator().currentPage())}
        except Exception:
            return None

    def goto_anchor(self, a, show=True):
        if not a:
            return
        doc = a.get('doc')
        if doc and os.path.abspath(doc) != (self.path or '') and os.path.isfile(doc):
            if not self.load(doc, show=show):
                return
        if show and not self.isVisible():
            self.show()
        if 'pos' in a:
            self.ensure_text_mode()
            self.scroll_to_char(int(a['pos']))
        elif 'page' in a and self.pdfview is not None:
            try:
                self.pdfview.pageNavigator().jump(int(a['page']), QPointF(0, 0))
            except Exception:
                pass

    def scroll_to_char(self, pos, frac=0.25):
        doc = self.reader.document()
        pos = max(0, min(pos, doc.characterCount() - 1))
        c = QTextCursor(doc); c.setPosition(pos)
        r = self.reader.cursorRect(c)
        sb = self.reader.verticalScrollBar()
        sb.setValue(sb.value() + r.top() - int(self.reader.viewport().height() * frac))

    def follow_char(self, pos):
        """Lejátszás közben: az éppen hallható szó kiemelése, és ha kell, görgetés."""
        if self.stack.currentWidget() is not self.reader:
            return
        doc = self.reader.document()
        c = QTextCursor(doc); c.setPosition(max(0, min(pos, doc.characterCount() - 1)))
        c.movePosition(QTextCursor.EndOfWord, QTextCursor.KeepAnchor)
        self.cur_mark = (c.anchor(), c.position())
        self._apply_marks()
        r = self.reader.cursorRect(c)
        h = self.reader.viewport().height()
        if r.top() < h * 0.12 or r.bottom() > h * 0.7:
            sb = self.reader.verticalScrollBar()
            sb.setValue(sb.value() + r.top() - int(h * 0.3))

    def set_marks(self, marks):
        self.marks = list(marks)
        self._apply_marks()

    def _apply_marks(self):
        from PySide6.QtWidgets import QTextEdit
        from PySide6.QtGui import QTextCharFormat
        sels = []
        doc = self.reader.document()
        n = doc.characterCount() - 1
        light = self.theme in ('light', 'sepia')
        for a, b, col in self.marks:
            if a > n:
                continue
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(doc); c.setPosition(max(0, a)); c.setPosition(max(a + 1, min(b, n)), QTextCursor.KeepAnchor)
            f = QTextCharFormat()
            f.setBackground(QColor(col).lighter(170) if light else QColor(col).darker(160))
            f.setUnderlineStyle(QTextCharFormat.WaveUnderline); f.setUnderlineColor(QColor(col))
            s.cursor, s.format = c, f
            sels.append(s)
        if self.cur_mark:
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(doc); c.setPosition(min(self.cur_mark[0], n)); c.setPosition(min(self.cur_mark[1], n), QTextCursor.KeepAnchor)
            f = QTextCharFormat(); f.setBackground(QColor('#ffb000') if not light else QColor('#ffd866'))
            f.setForeground(QColor('#000'))
            s.cursor, s.format = c, f
            sels.append(s)
        self.reader.setExtraSelections(sels)

    # ---------- megjelenés
    def apply_style(self):
        bg, fg, hl = THEMES.get(self.theme, THEMES['dark'])
        self.lab_size.setText('%g' % self.size_pt)
        f = QFont(self.font_name); f.setPointSizeF(self.size_pt)
        self.reader.setFont(f)
        self.reader.document().setDefaultFont(f)
        self.reader.document().setDefaultStyleSheet(
            'p,li,td{line-height:%d%%;margin-top:0;margin-bottom:%dpx;} h1,h2,h3,h4{line-height:130%%;}' % (self.spacing, int(self.size_pt * 0.6)))
        if self.kind == 'html' or (self.kind == 'pdf' and self.stack.currentWidget() is self.reader) or self.kind is None:
            # a stíluslap csak újraépítéskor érvényes
            h = self.src_html if self.kind else self.empty_html
            sb = self.reader.verticalScrollBar(); frac = sb.value() / max(1, sb.maximum())
            self.reader.setHtml(h)
            self._line_height()
            self._apply_marks()
            QTimer.singleShot(0, lambda: sb.setValue(int(frac * sb.maximum())))
        pal = self.reader.palette()
        pal.setColor(QPalette.Base, QColor(bg)); pal.setColor(QPalette.Text, QColor(fg))
        pal.setColor(QPalette.Highlight, QColor(hl)); pal.setColor(QPalette.HighlightedText, QColor(fg if self.theme != 'light' else '#000'))
        self.reader.setPalette(pal)
        self.reader.setStyleSheet('QTextBrowser{background:%s;color:%s;}' % (bg, fg))
        if self.pdfview is not None:
            self.pdfview.setStyleSheet('QPdfView{background:%s;}' % ('#555' if self.theme in ('light', 'sepia') else '#111'))
        self.apply_margins()

    def _line_height(self):
        from PySide6.QtGui import QTextBlockFormat
        c = QTextCursor(self.reader.document())
        c.select(QTextCursor.Document)
        f = QTextBlockFormat()
        f.setLineHeight(float(self.spacing), 1)                    # 1 = ProportionalHeight
        c.mergeBlockFormat(f)

    def apply_margins(self):
        w = self.reader.width()
        if self.wide:
            m = int(max(16, w * 0.03))
        else:
            col = int(self.size_pt * 1.333 * 36)            # kb. 65–70 karakteres sor
            m = int(max(16, (w - col) / 2))
        self.reader.setViewportMargins(m, 12, m, 12)
        doc = self.reader.document()
        doc.setDocumentMargin(10)

    def zoom(self, d):
        if self.kind == 'pdf' and self.stack.currentWidget() is self.pdfview:
            from PySide6.QtPdfWidgets import QPdfView
            v = self.pdfview
            z = v.zoomFactor() if v.zoomMode() == QPdfView.ZoomMode.Custom else self._fit_zoom()
            v.setZoomMode(QPdfView.ZoomMode.Custom)
            v.setZoomFactor(max(0.25, min(6.0, z * (1.15 if d > 0 else 1 / 1.15))))
            return
        self.size_pt = max(8, min(96, self.size_pt + (2 if self.size_pt >= 16 else 1) * d))
        self.st.setValue('text/size', self.size_pt)
        self.apply_style()

    def _fit_zoom(self):
        try:
            ps = self.pdfdoc.pagePointSize(0)
            return max(0.25, (self.pdfview.viewport().width() - 20) / (ps.width() * 96 / 72))
        except Exception:
            return 1.0

    def set_font(self, name):
        self.font_name = name; self.st.setValue('text/font', name); self.apply_style()

    def set_theme(self, i):
        self.theme = self.cb_theme.itemData(i); self.st.setValue('text/theme', self.theme); self.apply_style()

    def set_spacing(self, i):
        self.spacing = self.cb_sp.itemData(i); self.st.setValue('text/spacing', self.spacing); self.apply_style()

    def set_wide(self, on):
        self.wide = on; self.st.setValue('text/wide', '1' if on else '0'); self.apply_margins()

    def toggle_full(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    # ---------- keresés
    def focus_find(self):
        self.find.setFocus(); self.find.selectAll()

    def find_next(self, back=False):
        s = self.find.text()
        if not s:
            return
        if self.stack.currentWidget() is not self.reader:
            if self.kind == 'pdf':                                  # keresés csak szöveg módban
                self.b_pdf.setChecked(True); self.toggle_pdf_mode()
            else:
                return
        fl = QTextDocument.FindBackward if back else QTextDocument.FindFlag(0)
        if not self.reader.find(s, fl):
            c = self.reader.textCursor(); c.movePosition(QTextCursor.End if back else QTextCursor.Start)
            self.reader.setTextCursor(c)
            self.reader.find(s, fl)

    # ---------- olvasási pozíció megjegyzése
    def _key(self):
        return 'text/pos/' + hashlib.md5((self.path or '').lower().encode('utf-8')).hexdigest()[:16]

    def _scrollbar(self):
        w = self.stack.currentWidget()
        return w.verticalScrollBar() if w is not None else None

    def save_pos(self):
        if not self.path or not self.isVisible():
            return
        sb = self._scrollbar()
        if sb is not None and sb.maximum() > 0:
            self.st.setValue(self._key(), sb.value() / sb.maximum())

    def restore_pos(self):
        sb = self._scrollbar()
        try:
            f = float(self.st.value(self._key(), 0))
        except (TypeError, ValueError):
            f = 0
        if sb is not None:
            sb.setValue(int(f * sb.maximum()))

    # ---------- billentyűk
    def key(self, e):
        k = e.key(); mods = e.modifiers()
        if k == Qt.Key_Escape and self.isFullScreen():
            self.toggle_full(); return True
        if k == Qt.Key_T and not (mods & (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier)):
            self.hide(); self.win.activateWindow(); return True
        # a lejátszás / felvétel gombjai a SoundPicture-nek mennek
        if k == Qt.Key_Space or (mods & Qt.KeypadModifier and k in (Qt.Key_Plus, Qt.Key_Asterisk, Qt.Key_Slash, Qt.Key_Enter)):
            return bool(self.win.handle_key(e))
        if (mods & Qt.ControlModifier) and k in (Qt.Key_S, Qt.Key_Q, Qt.Key_Z, Qt.Key_Y):
            return bool(self.win.handle_key(e))
        # punch and roll (P, Num −), javítandó-jelölő (N), következő / előző jelölő (F2 / Shift+F2), marker (Insert)
        if (k in (Qt.Key_P, Qt.Key_N) and not (mods & (Qt.ControlModifier | Qt.AltModifier))) or k in (Qt.Key_F2, Qt.Key_Insert) \
                or (mods & Qt.KeypadModifier and k == Qt.Key_Minus):
            return bool(self.win.handle_key(e))
        return False

    def keyPressEvent(self, e):
        if not self.key(e):
            super().keyPressEvent(e)

    def eventFilter(self, obj, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.KeyPress and self.key(e):
            return True
        if e.type() == QEvent.Wheel and e.modifiers() & Qt.ControlModifier:
            self.zoom(1 if e.angleDelta().y() > 0 else -1); return True
        return False

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(is_text(u.toLocalFile()) for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if is_text(u.toLocalFile()):
                self.load(u.toLocalFile()); break

    def hideEvent(self, e):
        self.save_pos()
        self.st.setValue('text/geometry', self.saveGeometry())
        super().hideEvent(e)

    def closeEvent(self, e):
        self.save_pos()
        self.st.setValue('text/geometry', self.saveGeometry())
        super().closeEvent(e)
