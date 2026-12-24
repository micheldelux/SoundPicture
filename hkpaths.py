# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – hol vannak a beállítások és a gyorsítótár.

Fejlesztői (python soundpicture.py) indításnál: Windows registry + LOCALAPPDATA, mint eddig.
Portable (SoundPicture.exe) változatnál minden a program mellett van: SoundPicture.ini, cache\\ mappa,
soundpicture_hiba.txt – így a mappa bárhová vihető. Telepített változatnál: registry + LOCALAPPDATA."""
import os, sys

FROZEN = bool(getattr(sys, 'frozen', False))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
RES_DIR = getattr(sys, '_MEIPASS', APP_DIR)          # a programmal szállított fájlok (ikon)
INI = os.path.join(APP_DIR, 'SoundPicture.ini')
# A telepítővel (Program Files-ba) telepített változat mellett ott az installed.marker: ilyenkor a beállítások
# a felhasználó registryjébe, a gyorsítótár a LOCALAPPDATA-ba kerül (a Program Files nem írható).
INSTALLED = FROZEN and os.path.isfile(os.path.join(APP_DIR, 'installed.marker'))
PORTABLE = (FROZEN and not INSTALLED) or os.path.isfile(INI)

_settings = None


def settings():
    """A közös QSettings-objektum (portable: SoundPicture.ini a program mellett)."""
    global _settings
    if _settings is None:
        from PySide6.QtCore import QSettings
        if PORTABLE:
            first = not os.path.isfile(INI)
            _settings = QSettings(INI, QSettings.IniFormat)
            if first:                                    # első indításkor átvesszük a régi beállításokat
                try:
                    old = QSettings('SoundPicture', 'SoundPicture')
                    for k in old.allKeys():
                        _settings.setValue(k, old.value(k))
                    _settings.sync()
                except Exception:
                    pass
        else:
            _settings = QSettings('SoundPicture', 'SoundPicture')
    return _settings


def _writable(d):
    try:
        os.makedirs(d, exist_ok=True)
        t = os.path.join(d, '.w')
        with open(t, 'w') as f:
            f.write('x')
        os.remove(t)
        return True
    except Exception:
        return False


def data_dir():
    """Gyorsítótár (hullámformák) helye."""
    if PORTABLE:
        d = os.path.join(APP_DIR, 'cache')
        if _writable(d):
            return d
    base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~/.cache')
    return os.path.join(base, 'SoundPicture')


def log_path():
    p = os.path.join(APP_DIR, 'soundpicture_hiba.txt')
    return p if _writable(APP_DIR) else os.path.join(data_dir(), 'soundpicture_hiba.txt')


def restart_args(extra):
    """Újraindítás parancsa: (program, argumentumok)."""
    if FROZEN:
        return sys.executable, list(extra)
    return sys.executable, [os.path.join(APP_DIR, 'soundpicture.py')] + list(extra)
