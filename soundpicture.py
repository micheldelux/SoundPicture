# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – saját HD-rekorder / szerkesztő, a Soundscape 7.2 munkamenetével.
Indítás:  python soundpicture.py [projekt.ARR | projekt.hkp]"""
import os, sys

os.environ.setdefault('SD_ENABLE_ASIO', '1')     # ASIO-s PortAudio a sounddevice-ban (Windows)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QTranslator, QLibraryInfo
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QIcon
import i18n, hkpaths
from i18n import T

# a nyelvet a felület moduljainak betöltése előtt kell beállítani
i18n.set_lang(str(hkpaths.settings().value('lang', 'hu')))
import ui


def _excepthook(t, v, tb):
    import traceback
    msg = ''.join(traceback.format_exception(t, v, tb))
    try:
        with open(hkpaths.log_path(), 'a', encoding='utf-8') as f:
            f.write(msg + '\n')
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.critical(None, T('SoundPicture – hiba'), msg[-1500:])
    except Exception:
        print(msg)


def main():
    sys.excepthook = _excepthook
    app = QApplication(sys.argv)
    app.setApplicationName('SoundPicture')
    ico = os.path.join(hkpaths.RES_DIR, 'soundpicture.ico')
    if os.path.isfile(ico):
        app.setWindowIcon(QIcon(ico))
    if sys.platform == 'win32':                        # saját ikon a tálcán (ne a Pythoné)
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SoundPicture.SoundPicture')
        except Exception:
            pass
    if i18n.LANG == 'hu':                              # a Qt saját gombjai (Igen/Nem/Mégse) magyarul
        tr = QTranslator(app)
        if tr.load('qtbase_hu', QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            app.installTranslator(tr)
    app.setFont(QFont('Segoe UI', 9))
    w = ui.MainWindow()
    w.show()
    args = [a for a in sys.argv[1:] if os.path.isfile(a) and not a.lower().endswith('.exe')]
    if args:
        w.open_path(args[0])
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
