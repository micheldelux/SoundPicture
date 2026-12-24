# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""SoundPicture – nyelv (magyar / English). A nyelvet indításkor kell beállítani (set_lang), a modulok betöltése előtt."""

LANG = 'hu'


def set_lang(lang):
    global LANG
    LANG = 'en' if lang == 'en' else 'hu'


def T(s):
    """A felület szövege az aktuális nyelven."""
    return EN.get(s, s) if LANG == 'en' else s


EN = {
    'Talkback: a mikrofonod a színész fejhallgatójába, ha áll a felvétel.\nJobb klikk: beállítás. Nyomva tartott Num , (tizedesjel): push-to-talk.':
        "Talkback: your mic goes to the actor's headphones when recording is stopped.\nRight click: settings. Hold Num , (decimal): push-to-talk.",
    'Talkback':
        'Talkback',
    'A rendező mikrofonja (a hangkártya egyik bemenete) a színész fejhallgató-kimenetére megy, amikor áll a felvétel. Felvétel alatt mindig némít. Nyomva tartott Num , (tizedesjel): mindig szól (push-to-talk).':
        "The director's microphone (an input of the audio interface) goes to the actor's headphone output when recording is stopped. Always muted while recording. Hold Num , (decimal): always on (push-to-talk).",
    'Lejátszás közben is szóljon (felvétel alatt soha)':
        'Also during playback (never while recording)',
    'Talkback bekapcsolva':
        'Talkback on',
    'Ha a kimenet a hangkártya saját keverőjében (pl. UA Console) is a fejhallgatóra van kötve, ott ne legyen egyszerre bekapcsolva a mikrofon monitorozása, különben duplán szól.':
        'If this output is also fed to the headphones in the interface\'s own mixer (e.g. UA Console), do not monitor the mic there at the same time, or it will sound twice.',
    'Szájzaj és levegővételek…':
        'Mouth noise and breaths…',
    'Hangszín-referencia: a kijelölt szegmens(ek)':
        'Tone reference: the selected segment(s)',
    'Hangszín és hangerő illesztése a referenciához (kijelölt szegmensek)…':
        'Match tone and loudness to the reference (selected segments)…',
    'Talkback beállítása…':
        'Talkback settings…',
    'Beszédhang':
        'Voice',
    'Jelöld ki az illesztendő szegmens(eke)t (pl. a javítófelvételt).':
        'Select the segment(s) to match (e.g. the pickup recording).',
    'Talkback: %s':
        'Talkback: %s',
    'Talkback-mikrofon (bemenet):':
        'Talkback mic (input):',
    'A színész fejhallgatója (kimenet):':
        "Actor's headphones (output):",
    'Szint:':
        'Level:',
    'be – szól, ha áll a felvétel':
        'on – live when recording is stopped',
    'Hangszín-referencia: ez / a kijelöltek':
        'Tone reference: this / the selected ones',
    'Hangszín és hangerő illesztése a referenciához…':
        'Match tone and loudness to the reference…',
    'Jelöld ki a referenciának szánt szegmens(eke)t – az eredeti felvételből, ahogy szólnia kell.':
        'Select the segment(s) for the reference – from the original recording, as it should sound.',
    'A kijelölésben nincs elég beszéd a hangszín méréséhez.':
        'Not enough speech in the selection to measure the tone.',
    'Hangszín-referencia: %s – most jelöld ki a javítást, és: Hangszín illesztése':
        'Tone reference: %s – now select the pickup and: Match tone',
    'Hangszín és hangerő illesztése':
        'Match tone and loudness',
    'Referencia: nincs beállítva – a sáv előző 60 másodpercének anyaga lesz (a kijelölésen kívül).':
        'Reference: not set – the previous 60 seconds of the track will be used (outside the selection).',
    'A hangerőt is illessze':
        'Match loudness too',
    'Új hangfájl készül (az eredeti megmarad); Ctrl+Z visszaállítja.':
        'A new audio file is created (the original is kept); Ctrl+Z restores.',
    'Illesztés':
        'Match',
    'Hangszín illesztése…':
        'Matching tone…',
    'Szájzaj és levegővételek':
        'Mouth noise and breaths',
    'az aktuális sávon (L–R, ha van; különben az egészen)':
        'on the current track (L–R if set; otherwise all of it)',
    'Szájcsattanások, kattanások javítása':
        'Repair mouth clicks and clicks',
    'Levegővételek halkítása':
        'Reduce breaths',
    'Elemzés':
        'Analyze',
    'Mind':
        'All',
    'Egyik sem':
        'None',
    'Végrehajtás':
        'Apply',
    'Elemzés…':
        'Analyzing…',
    'Kész.':
        'Done.',
    'Referencia: %s':
        'Reference: %s',
    'Mérték:':
        'Amount:',
    'Legnagyobb hangszín-korrekció:':
        'Maximum tone correction:',
    'Hol:':
        'Where:',
    'a kijelölt szegmensekben':
        'in the selected segments',
    'Érzékenység:':
        'Sensitivity:',
    'Levegővétel halkítása:':
        'Breath reduction:',
    'Típus':
        'Type',
    'Dupla kattintás: meghallgatás (1 s-mal előtte indul). A pipát vedd ki, amit nem kell javítani.':
        'Double click: listen (starts 1 s before). Untick what should not be repaired.',
    'Nincs mit elemezni.':
        'Nothing to analyze.',
    'Javítva: %d csattanás, %d levegővétel halkítva (%g dB) – Ctrl+Z visszaállítja.':
        'Repaired: %d clicks, %d breaths reduced (%g dB) – Ctrl+Z restores.',
    'Illesztendő: %d kijelölt szegmens':
        'To match: %d selected segments',
    'Nincs referencia: állíts be egyet (jobb klikk → Hangszín-referencia), vagy legyen eredeti anyag a javítás előtt ugyanazon a sávon.':
        'No reference: set one (right click → Tone reference), or have original material before the pickup on the same track.',
    'Illesztve: %d szegmens (hangerő-korrekció %s) – Ctrl+Z visszaállítja.':
        'Matched: %d segments (loudness correction %s) – Ctrl+Z restores.',
    'szájcsattanás':
        'mouth click',
    '%d csattanás, %d levegővétel':
        '%d clicks, %d breaths',
    'levegővétel (%.2f s)':
        'breath (%.2f s)',
    'sáv':
        'track',
    'Felvétel mozgatása: %s%s':
        'Moving take: %s%s',
    'inaktív (bounce-olva)':
        'inactive (bounced)',
    'Sáv bounce-olása pluginekkel (aktuális sáv)…':
        'Bounce track with plugins (current track)…',
    'Ez a sáv inaktív – előbb aktiváld (jobb klikk a sávon).':
        'This track is inactive – activate it first (right-click the track).',
    'Bounce-olt sáv aktiválása':
        'Activate bounced track',
    'Eredeti sáv aktiválása':
        'Activate original track',
    'Sáv bounce-olása (pluginekkel)':
        'Bounce track (with plugins)',
    'A sávon nincs megszólaló szegmens.':
        'There is no audible segment on the track.',
    'A sáv túl hosszú egyetlen WAV fájlhoz (4 GB).':
        'The track is too long for a single WAV file (4 GB).',
    'hiányzó hangfájl: %s':
        'missing audio file: %s',
    'nem betölthető plugin: %s':
        'plugin cannot be loaded: %s',
    'Ezek kimaradnának a bounce-ból:\n\n%s\n\nFolytassam így is?':
        'These would be left out of the bounce:\n\n%s\n\nContinue anyway?',
    'Bounce hiba:\n%s':
        'Bounce error:\n%s',
    'A bounce megszakítva.':
        'Bounce cancelled.',
    'Bounce kész: %s (%s, %s) – az eredeti sáv inaktív.':
        'Bounce done: %s (%s, %s) – the original track is inactive.',
    '  A csúcs %+.1f dB, ezért 32 bit float lett.':
        '  The peak is %+.1f dB, so it was saved as 32-bit float.',
    '%d. sáv bounce-olása…':
        'Bouncing track %d…',
    '%d. sáv aktív, a párja inaktív.':
        'Track %d is active, its counterpart is inactive.',
    'mono':
        'mono',
    'sztereó':
        'stereo',
    '%d klip nyújtva (warp) volt az eredeti projektben – a SoundPicture nyújtás nélkül, az eredeti tempóban hozza be őket.':
        '%d clips were stretched (warped) in the original project – SoundPicture imports them unstretched, at original speed.',
    'DAWproject export':
        'DAWproject export',
    'DAWproject export (Cubase 14+, Studio One, Bitwig)…':
        'DAWproject export (Cubase 14+, Studio One, Bitwig)…',
    'Csomagoljam bele a hangfájlokat is?\n\nIgen: egyetlen, hordozható fájl (nagy lehet).\nNem: a hangfájlokra csak hivatkozik (gyors; ugyanazon a gépen ajánlott).':
        'Embed the audio files too?\n\nYes: a single portable file (can be large).\nNo: only references the audio files (fast; recommended on the same computer).',
    'DAWproject export hiba:\n%s':
        'DAWproject export error:\n%s',
    'DAWproject mentve: %s (%d klip)':
        'DAWproject saved: %s (%d clips)',
    ' – %d klip egyedi hangereje nem fér bele a formátumba':
        ' – the individual gain of %d clips cannot be stored in the format',
    'Importálás: AAF, DAWproject, Pro Tools…':
        'Import: AAF, DAWproject, Pro Tools…',
    'Importálás':
        'Import',
    'AAF, DAWproject, Pro Tools (*.aaf *.AAF *.dawproject *.ptx *.ptf);;Minden fájl (*.*)':
        'AAF, DAWproject, Pro Tools (*.aaf *.AAF *.dawproject *.ptx *.ptf);;All files (*.*)',
    'Soundscape ARR, AAF, DAWproject, Pro Tools vagy SoundPicture projekt (*.arr *.ARR *.aaf *.AAF *.dawproject *.ptx *.ptf *.hkp);;Minden fájl (*.*)':
        'Soundscape ARR, AAF, DAWproject, Pro Tools or SoundPicture project (*.arr *.ARR *.aaf *.AAF *.dawproject *.ptx *.ptf *.hkp);;All files (*.*)',
    'Ez nem olvasható DAWproject fájl: %s':
        'This is not a readable DAWproject file: %s',
    'Ez nem Pro Tools session.':
        'This is not a Pro Tools session.',
    'Nem ismert Pro Tools sessionverzió (%d).':
        'Unknown Pro Tools session version (%d).',
    'A session mintavétele nem olvasható.':
        'The session sample rate cannot be read.',
    'Ez nem Pro Tools session (ismeretlen titkosítás).':
        'This is not a Pro Tools session (unknown encryption).',
    'A mondat szövege (így mondja ki – pl. számok betűvel, idegen név kiejtés szerint):':
        'The sentence text (as it should be spoken – e.g. numbers in words, foreign names as pronounced):',
    'Gépi felolvasás (magyar hang)…':
        'Text to speech (Hungarian voice)…',
    'Felolvasott mondat':
        'Read-aloud sentence',
    'Új változat':
        'New variant',
    'Szöveg javítása és újra…':
        'Fix text and regenerate…',
    'Mondat újragenerálása…':
        'Regenerating sentence…',
    'Gépi felolvasás (magyar)':
        'Text to speech (Hungarian)',
    'a szövegablakban látható résztől a végéig':
        'from the part visible in the text window to the end',
    'az egész dokumentumot':
        'the whole document',
    'ezt:':
        'this:',
    'Írj ide egy mondatot…':
        'Type a sentence here…',
    'Fájl…':
        'File…',
    'A kijelölt szegmens':
        'The selected segment',
    'Az XTTS licencét (Coqui CPML – csak nem kereskedelmi célra, a kész hangra is) elfogadom':
        'I accept the XTTS license (Coqui CPML – non-commercial use only, also for the generated audio)',
    'Hangklónozáshoz csak olyan ember hangját használd, aki ehhez kifejezetten hozzájárult.':
        'For voice cloning use only the voice of someone who has explicitly agreed to it.',
    'új sávra, az aktuális pozíciótól':
        'to a new track, from the current position',
    'új sávra, a projekt végére':
        'to a new track, at the end of the project',
    'Felolvasás':
        'Read aloud',
    'A Hangoskönyv-felolvasó mappája (benne a core és a venv mappa)':
        'Folder of Hangoskönyv-felolvasó (containing the core and venv folders)',
    'Referenciahang (WAV, 6–30 s tiszta beszéd)':
        'Reference voice (WAV, 6–30 s clean speech)',
    'Kiejtési szótár (kiejtes.csv)':
        'Pronunciation dictionary (kiejtes.csv)',
    'Gépi felolvasás…':
        'Reading aloud…',
    'Felolvasó – %s':
        'Reader – %s',
    'Felolvasva: %d mondat, %s – a(z) %d. sávon. Jobb klikk egy mondaton: új változat.':
        'Read aloud: %d sentences, %s – on track %d. Right click a sentence: new variant.',
    'Nem található a Hangoskönyv-felolvasó.':
        'Hangoskönyv-felolvasó not found.',
    'Hangoskönyv-felolvasó mappája:':
        'Hangoskönyv-felolvasó folder:',
    'Mit olvasson fel:':
        'What to read:',
    'a kijelölt szöveget (%d karakter)':
        'the selected text (%d characters)',
    'Hangmotor:':
        'Voice engine:',
    'Hang (Piper):':
        'Voice (Piper):',
    'Referenciahang (XTTS / VoxCPM):':
        'Reference voice (XTTS / VoxCPM):',
    'A referencia szövege (VoxCPM):':
        'Reference transcript (VoxCPM):',
    'Kiejtési szótár (nem kötelező):':
        'Pronunciation dictionary (optional):',
    'Szünet mondat / bekezdés után (s):':
        'Pause after sentence / paragraph (s):',
    'Nem található a felolvasó (core\\motorok.py és venv kell). Először futtasd a felolvasó telepites.bat-ját, majd a hangok_letoltese.bat-ot.':
        "The reader was not found (core\\motorok.py and venv are needed). First run the reader's telepites.bat, then hangok_letoltese.bat.",
    'Telepített hangmotorok: %s;  Piper-hangok: %d':
        'Installed voice engines: %s;  Piper voices: %d',
    'Jelölj ki egyetlen szegmenst (6–30 s tiszta beszéd).':
        'Select a single segment (6–30 s clean speech).',
    'Nincs felolvasandó szöveg.':
        'No text to read.',
    'Nincs Piper-hang. Futtasd a felolvasó hangok_letoltese.bat-ját.':
        "No Piper voice. Run the reader's hangok_letoltese.bat.",
    'Az XTTS-hez el kell fogadnod a licencét (nem kereskedelmi célra).':
        'XTTS requires accepting its license (non-commercial use).',
    'Új változat (%d.) – Ctrl+Z: vissza az előzőre.':
        'New variant (%d.) – Ctrl+Z: back to the previous one.',
    '  (nincs telepítve)':
        '  (not installed)',
    'Felolvasási hiba:\n%s':
        'Text to speech error:\n%s',
    'A felolvasó leállt.':
        'The reader stopped.',
    'Piper – gyors, ingyenes (MIT licenc), gépiesebb':
        'Piper – fast, free (MIT license), more robotic',
    'XTTS v2 – legtermészetesebb, hangklónozás (csak nem kereskedelmi célra)':
        'XTTS v2 – most natural, voice cloning (non-commercial use only)',
    'VoxCPM2 magyar – kísérleti (Apache-2.0)':
        'VoxCPM2 Hungarian – experimental (Apache-2.0)',
    'small – gyors (kb. 0,5 GB)':
        'small – fast (about 0.5 GB)',
    'medium – pontosabb (kb. 1,5 GB)':
        'medium – more accurate (about 1.5 GB)',
    'large-v3 – legpontosabb, lassú (kb. 3 GB)':
        'large-v3 – most accurate, slow (about 3 GB)',
    'zaj':
        'noise',
    'A szöveg követi a lejátszást':
        'Text follows playback',
    '&Eszközök':
        '&Tools',
    'Mini-áttűnés a vágásoknál':
        'Mini crossfade at edits',
    'Punch and roll: visszalépés…':
        'Punch and roll: step back…',
    'Punch and roll: ennyi másodpercet lép vissza a gomb megnyomásától\n(onnan a legközelebbi szünetet keresi; az előfutás a hangkártya-beállításoknál):':
        'Punch and roll: step back this many seconds from the key press\n(then it looks for the nearest pause; pre-roll is in the audio interface settings):',
    'Keverés exportálása (WAV / MP3)…':
        'Export mix (WAV / MP3)…',
    'Fejezetek exportálása…':
        'Export chapters…',
    'Hangerőmérő (LUFS)  (K)':
        'Loudness meter (LUFS)  (K)',
    'Jelölők és fejezetek  (Shift+N)':
        'Markers and chapters  (Shift+N)',
    'Punch and roll – javítás felolvasás közben  (P, Num −)':
        'Punch and roll – fix while reading  (P, Num −)',
    'Javítandó-jelölő ide  (N)':
        'Fix-me marker here  (N)',
    'Hosszú szünetek keresése / rövidítése…':
        'Find / shorten long pauses…',
    'Szobahang: a kijelölt szegmens':
        'Room tone: the selected segment',
    'Szobahang: L–R az aktuális sávon':
        'Room tone: L–R on the current track',
    'Hézagok kitöltése szobahanggal (aktuális sáv, L–R vagy egész)':
        'Fill gaps with room tone (current track, L–R or all)',
    'Beszédfelismerés és szövegösszevetés…':
        'Speech recognition and script check…',
    'Szövegkiemelések törlése':
        'Clear text highlights',
    'Mini-áttűnés a vágásoknál: %s':
        'Mini crossfade at edits: %s',
    'Nincs mit exportálni.':
        'Nothing to export.',
    'Javítandó-jelölő: %s  (Shift+N: lista, megjegyzés írható)':
        'Fix-me marker: %s  (Shift+N: list, comment editable)',
    'Nincs nyitott javítandó-jelölő.':
        'No open fix-me marker.',
    'Punch and roll: nincs élesített sáv (Num *).':
        'Punch and roll: no armed track (Num *).',
    'Punch and roll: előfutás, a felvétel itt indul: %s':
        'Punch and roll: pre-roll, recording starts here: %s',
    'Jelölj ki egyetlen szegmenst, ami csak szobahangot tartalmaz (zaj, beszéd nélkül).':
        'Select a single segment that contains only room tone (no noise, no speech).',
    'Szobahang beállítva: %s, %.1f s':
        'Room tone set: %s, %.1f s',
    'Állítsd az L–R lokátorokat a szobahangra (az aktuális sávon).':
        'Set the L–R locators to the room tone (on the current track).',
    'Az L–R tartományt egyetlen szegmensnek kell lefednie az aktuális sávon.':
        'The L–R range must be covered by a single segment on the current track.',
    'Szobahang beállítva: %.1f s (%s)':
        'Room tone set: %.1f s (%s)',
    'Előbb állíts be szobahangot (Eszközök menü).':
        'Set a room tone first (Tools menu).',
    '%d hézag kitöltve szobahanggal a(z) %d. sávon.':
        '%d gaps filled with room tone on track %d.',
    'A beszédfelismerő (faster-whisper) nincs telepítve.\n\nPythonos indításnál a SoundPicture.bat telepíti; a portable változatnál futtasd újra a Keszits_exe.bat-ot, az beleteszi. Első használatkor a kiválasztott modellt letölti az internetről (0,5–3 GB).':
        'The speech recognizer (faster-whisper) is not installed.\n\nWhen started with Python, SoundPicture.bat installs it; for the portable version run Keszits_exe.bat again, it includes it. On first use the chosen model is downloaded from the internet (0.5–3 GB).',
    'Előbb nyisd meg a szöveget a szövegablakban (T).':
        'Open the script in the text window first (T).',
    'Javítandó':
        'Fix this',
    'Mégse':
        'Cancel',
    'Integrált hangerő: %s LUFS':
        'Integrated loudness: %s LUFS',
    'Hangerő-tartomány (LRA): %.1f LU':
        'Loudness range (LRA): %.1f LU',
    'RMS: %s dB':
        'RMS: %s dB',
    'Csúcs: %s dBFS   valódi csúcs: %s dBTP':
        'Peak: %s dBFS   true peak: %s dBTP',
    'Zajszint (leghalkabb 0,5 s): %s dB':
        'Noise floor (quietest 0.5 s): %s dB',
    'Hangoskönyv-kiadói előírás (ACX / Audible):':
        'Audiobook publisher spec (ACX / Audible):',
    'Keverés exportálása':
        'Export mix',
    'Az egész projekt':
        'The whole project',
    'L–R tartomány':
        'L–R range',
    'Fejezetenként (a markerek szerint)':
        'Per chapter (by markers)',
    'Hangoskönyv-kiadó (ACX / Audible)':
        'Audiobook publisher (ACX / Audible)',
    'Stúdió-master (WAV 24 bit)':
        'Studio master (WAV 24 bit)',
    'Sztereó':
        'Stereo',
    'Mono':
        'Mono',
    'nincs':
        'none',
    'szobahang beállítva':
        'room tone set',
    'nincs szobahang beállítva – csend lesz':
        'no room tone set – silence will be used',
    'Tallózás…':
        'Browse…',
    'Exportálás':
        'Export',
    'Exportálás…':
        'Exporting…',
    'Export kész':
        'Export done',
    'Mappa megnyitása':
        'Open folder',
    'Bezárás':
        'Close',
    'SoundPicture – Hangerőmérő (LUFS)':
        'SoundPicture – Loudness meter (LUFS)',
    'Nullázás':
        'Reset',
    'A mérő lejátszás közben a Master kimenetet méri.':
        'During playback the meter measures the Master output.',
    'Hangerő elemzése…':
        'Analyzing loudness…',
    'SoundPicture – Jelölők és fejezetek':
        'SoundPicture – Markers and chapters',
    'Készek elrejtése':
        'Hide done',
    'Javítandók':
        'Fix-me',
    'Fejezetek (markerek)':
        'Chapters (markers)',
    'Hosszú szünetek':
        'Long pauses',
    'Csak az L–R tartományban':
        'Only in the L–R range',
    'Keresés':
        'Search',
    'Jelölőként felvenni':
        'Add as markers',
    'A kijelöltek rövidítése':
        'Shorten selected',
    'Szünetek keresése…':
        'Searching for pauses…',
    'Beszédfelismerés és szövegösszevetés':
        'Speech recognition and script check',
    'A felvételt a gépeden futó beszédfelismerő (Whisper) leírja, és összeveti a szövegablakban megnyitott szöveggel. Az eltérések (kihagyás, betoldás, ismétlés, eltérő szó) javítandó-jelölők lesznek, a szövegben kiemelve; lejátszáskor a szövegablak követi a felvételt.\nA gép gyorsaságától függően a felvétel hosszának kb. 1/10–1/2-e ideig tart.':
        'The speech recognizer running on your computer (Whisper) transcribes the recording and compares it with the text open in the text window. Differences (skipped, added, repeated, different words) become fix-me markers, highlighted in the text; during playback the text window follows the recording.\nDepending on your computer it takes about 1/10–1/2 of the recording length.',
    'az egész sáv':
        'the whole track',
    'A korábbi felismerési jelölők törlése ebben a tartományban':
        'Delete earlier recognition markers in this range',
    'Indítás':
        'Start',
    'Beszédfelismerés…':
        'Speech recognition…',
    'RMS (−23 … −18 dB)':
        'RMS (−23 … −18 dB)',
    'Csúcs (legfeljebb −3 dB)':
        'Peak (at most −3 dB)',
    'Zajszint (legfeljebb −60 dB)':
        'Noise floor (at most −60 dB)',
    'Figyelem: tiszta digitális csend is van benne (a kiadók ezt nem szeretik – szobahang javasolt).':
        'Warning: it contains pure digital silence (publishers dislike this – room tone recommended).',
    'Mit:':
        'What:',
    'Előbeállítás:':
        'Preset:',
    'Formátum:':
        'Format:',
    'Mintavétel:':
        'Sample rate:',
    'a projekté (%g kHz)':
        'project rate (%g kHz)',
    'Csatornák:':
        'Channels:',
    'Mini-áttűnés a vágásoknál:':
        'Mini crossfade at edits:',
    'Normalizálás:':
        'Normalize:',
    'Csúcskorlát:':
        'Peak limit:',
    'Szobahang az elején / végén (s):':
        'Room tone at start / end (s):',
    'Hová:':
        'Where:',
    'Export':
        'Export',
    'Kezdet':
        'Start',
    'Fejezetcím (fájlnév)':
        'Chapter title (file name)',
    'A kész fájl teljes útvonala.':
        'Full path of the finished file.',
    'Export mappa':
        'Export folder',
    'Export fájl':
        'Export file',
    'Csúcs':
        'Peak',
    'Zajszint':
        'Noise floor',
    'Kiadói előírás':
        'Publisher spec',
    'Elemzés (offline, a teljes keverésen):':
        'Analysis (offline, on the full mix):',
    'L–R':
        'L–R',
    'Fejezetek':
        'Chapters',
    'Kész':
        'Done',
    'Megjegyzés':
        'Comment',
    '◀ Előző  (Shift+F2)':
        '◀ Previous  (Shift+F2)',
    'Következő ▶  (F2)':
        'Next ▶  (F2)',
    'Új jelölő itt  (N)':
        'New marker here  (N)',
    'Törlés':
        'Delete',
    'A készek törlése':
        'Delete done ones',
    'Marker':
        'Marker',
    'Fejezetcím':
        'Chapter title',
    'Új fejezet itt  (Insert)':
        'New chapter here  (Insert)',
    'Dupla kattintás: odaugrik (a szövegablak is). A megjegyzés és a fejezetcím átírható.':
        'Double click: jump there (the text window too). Comment and chapter title are editable.',
    'Sáv:':
        'Track:',
    'Csendnek számít:':
        'Counts as silence:',
    'Ennél hosszabb szünet:':
        'Pauses longer than:',
    'Rövidítés erre:':
        'Shorten to:',
    'A rövidítés az összes sávon törli a szünet közepét (az utána levő anyag előrecsúszik, a markerek és jelölők is).':
        'Shortening deletes the middle of the pause on all tracks (later material, markers and notes move earlier).',
    '%d jelölő felvéve.':
        '%d markers added.',
    '%d szünet rövidítve, összesen %.1f s-mal.':
        '%d pauses shortened, by %.1f s in total.',
    'Szobahang':
        'Room tone',
    'Tartomány:':
        'Range:',
    'Modell:':
        'Model:',
    'Szöveg: %s':
        'Text: %s',
    'A sávon nincs hanganyag.':
        'The track has no audio.',
    'összevetés a szöveggel':
        'comparing with the text',
    'RMS %d dB (hangoskönyv-kiadó)':
        'RMS %d dB (audiobook publisher)',
    '%g dB (limiter)':
        '%g dB (limiter)',
    'Mappa; a fájlok neve: 01_Fejezetcím%s, 02_…':
        'Folder; file names: 01_Chapter%s, 02_…',
    'Nincs mit exportálni (üres a tartomány).':
        'Nothing to export (empty range).',
    'Kész: %d fájl – %s':
        'Done: %d files – %s',
    'Pillanatnyi (400 ms)':
        'Momentary (400 ms)',
    'Rövid távú (3 s)':
        'Short-term (3 s)',
    'Integrált (a nullázás óta)':
        'Integrated (since reset)',
    'Valódi csúcs (max.)':
        'True peak (max.)',
    'Hangerő-tartomány':
        'Loudness range',
    'Nincs L–R tartomány.':
        'No L–R range.',
    '%d hosszú szünet.':
        '%d long pauses.',
    '– nincs megnyitva (T: szövegablak)':
        '– not open (T: text window)',
    'Kész: %d szó felismerve, %d eltérés a szövegtől.\nAz eltérések a Jelölők ablakban (Shift+N) és a szövegben kiemelve; F2: a következőre ugrik.':
        'Done: %d words recognized, %d differences from the text.\nDifferences are in the Markers window (Shift+N) and highlighted in the text; F2 jumps to the next.',
    '%d LUFS (integrált)':
        '%d LUFS (integrated)',
    '  – EBU R128':
        '  – EBU R128',
    '%d. fejezet':
        'Chapter %d',
    '%d fájl már létezik (pl. %s). Felülírod?':
        '%d files already exist (e.g. %s). Overwrite?',
    'Az export megszakítva.':
        'Export cancelled.',
    'Export hiba:\n%s':
        'Export error:\n%s',
    'Nincsenek markerek (fejezetek).':
        'No markers (chapters).',
    '✔ = megfelel a hangoskönyv-kiadói előírásnak (ACX / Audible)':
        '✔ = meets the audiobook publisher spec (ACX / Audible)',
    'Hosszú szünet: %.1f s':
        'Long pause: %.1f s',
    'hang előkészítése':
        'preparing audio',
    'Beszédfelismerési hiba:\n%s':
        'Speech recognition error:\n%s',
    'felismerés: %d%%':
        'recognizing: %d%%',
    'Beszédfelismerő modell betöltése (%s)… az első alkalommal letölti az internetről.':
        'Loading speech recognition model (%s)… downloaded from the internet the first time.',
    'A beszédfelismerő modell nem tölthető be: %s':
        'The speech recognition model cannot be loaded: %s',
    'Kihagyva: „%s”':
        'Skipped: “%s”',
    'Ismétlés: „%s”':
        'Repeated: “%s”',
    'Betoldás: „%s”':
        'Added: “%s”',
    'Eltérés: „%s” – hallható: „%s”':
        'Different: “%s” – heard: “%s”',
    '%s: %s   hossz %s':
        '%s: %s   length %s',
    'Eleje':
        'Start',
    'Vége':
        'End',
    '%d. felvétel':
        'Take %d',
    'Aktív felvétel: %s  (dupla kattintás vagy Alt+kattintás: meghallgatás)':
        'Active take: %s  (double click or Alt+click: listen)',
    'Ez legyen az aktív':
        'Make this the active one',
    'Meghallgatás az elejétől  (dupla kattintás)':
        'Listen from its start  (double click)',
    'Az egész felvétel legyen az aktív':
        'Make the whole take active',
    'Ennek a felvételnek a törlése':
        'Delete this take',
    'Felvételi alsávok elrejtése':
        'Hide take lanes',
    'Felvételi alsávok mutatása':
        'Show take lanes',
    'Nem aktív felvételek törlése a sávról (%d darab)…':
        'Delete inactive takes from the track (%d pieces)…',
    'A %d. sávról %d nem aktív felvétel-darab törlődik (a hangfájlok megmaradnak; Ctrl+Z visszahozza).\nFolytatod?':
        'Track %d: %d inactive take piece(s) will be deleted (the audio files are kept; Ctrl+Z brings them back).\nContinue?',
    'Szöveg megnyitása (PDF, TXT, DOC, DOCX)…':
        'Open text (PDF, TXT, DOC, DOCX)…',
    'Szövegablak  (T)':
        'Text window  (T)',
    'A DOC szövegtáblája nem található.':
        'The text table of the DOC cannot be found.',
    'SoundPicture – Szöveg':
        'SoundPicture – Text',
    'Megnyitás…':
        'Open…',
    'Szöveg megnyitása: PDF, TXT, DOC, DOCX, RTF  (Ctrl+O)':
        'Open text: PDF, TXT, DOC, DOCX, RTF  (Ctrl+O)',
    'Kisebb betű  (Ctrl+−, Ctrl+görgő)':
        'Smaller font  (Ctrl+−, Ctrl+wheel)',
    'Nagyobb betű  (Ctrl++, Ctrl+görgő)':
        'Larger font  (Ctrl++, Ctrl+wheel)',
    'Betűtípus':
        'Font',
    'Színek':
        'Colors',
    'Sorköz':
        'Line spacing',
    'Széles sor':
        'Wide lines',
    'Kikapcsolva a szöveg kényelmes olvasási szélességű hasábban áll középen':
        'When off, the text sits in a centered column of comfortable reading width',
    'PDF-oldal':
        'PDF page',
    'PDF: eredeti oldalkép vagy csak a szöveg (nagyítható betűvel)':
        'PDF: original page image or text only (with scalable font)',
    'Keresés…  (Ctrl+F, F3)':
        'Find…  (Ctrl+F, F3)',
    'Teljes képernyő':
        'Full screen',
    'Teljes képernyő be / ki  (F11, Esc)':
        'Full screen on / off  (F11, Esc)',
    'Szöveg megnyitása':
        'Open text',
    'Szöveg (*.pdf *.txt *.doc *.docx *.rtf);;Minden fájl (*.*)':
        'Text (*.pdf *.txt *.doc *.docx *.rtf);;All files (*.*)',
    'A dokumentum jelszóval védett.':
        'The document is password protected.',
    'Nincs megnyitott szöveg. Megnyitás: Ctrl+O, vagy húzd ide a fájlt (PDF, TXT, DOC, DOCX, RTF).':
        'No text open. Open: Ctrl+O, or drag the file here (PDF, TXT, DOC, DOCX, RTF).',
    'SoundPicture – Szöveg: %s':
        'SoundPicture – Text: %s',
    'Szöveg':
        'Text',
    'A DOCX nem olvasható: %s':
        'The DOCX cannot be read: %s',
    'A DOC nem olvasható: %s':
        'The DOC cannot be read: %s',
    'A PDF nem olvasható (%s).':
        'The PDF cannot be read (%s).',
    'A szöveg nem nyitható meg:\n%s\n\n%s':
        'The text cannot be opened:\n%s\n\n%s',
    'Sötét':
        'Dark',
    'Világos':
        'Light',
    'Szépia':
        'Sepia',
    'Fekete (stúdió)':
        'Black (studio)',
    'BEMENET': 'INPUT',
    'PROJEKT': 'PROJECT',
    'ki': 'off',
    'BE': 'ON',
    'KI': 'OFF',
    'Lejátszás: ↑ vagy szóköz    Stop: ↓ vagy szóköz\nVissza / előre: ← / →    Elejére / végére: Home / End\nElőző / következő szegmenshatár: Ctrl+← / Ctrl+→\nElőző / következő illesztési pont: Shift+← / Shift+→\nL / R lokátor az aktuális pozícióra: L / R    Ugrás: Alt+L / Alt+R\nLoop: Y    Aktuális pozíció középre: C    Illesztés: H    Követés: J\nVonalzó: bal klikk = L, jobb klikk = R, Shift+bal klikk = aktuális pozíció\n\nEszközök (bal egérgombra): Ctrl+M Move, Ctrl+C Copy, Ctrl+X Cut, Ctrl+T Trim,\nCtrl+E Fade In, Ctrl+F Fade Out, Ctrl+V Volume, Ctrl+U Mute, Ctrl+D Delete\nAz eszközgombon bal klikk: bal egérgombra, jobb klikk: jobb egérgombra.\n\nShift+F vágás az aktuális pozíciónál    Shift+D L–R törlése, rés zárása\nShift+I L–R szünet beszúrása    Shift+C L–R kivágása és kijelölése\nShift+Q / Shift+W kijelöltek mozgatása / másolása az L lokátorra\nShift+A mind, Shift+U semmi, Shift+X fordított, Shift+V azonos sáv,\nShift+G innen a végéig, Shift+M némítottak, Shift+S L–R között, Shift+R L-től a végéig\nShift+L L+R a kijelölés elejére/végére, Shift+E L = kijelölés vége, Shift+B R = kijelölés eleje\nCtrl+G ragasztás    Del törlés    Ctrl+Z / Ctrl+Y visszavonás / újra\nIdőnyújtás: Stretch eszköz (Ctrl+Shift+T) vagy Trim + Alt: a szegmens végét/elejét húzd (25–400%)\nJobb egérgomb a szerkesztőben: egér menü (sávok hozzáadása/törlése, hangerő, némítás, törlés) –\nha a jobb gombra más eszközt teszel, Ctrl+jobb klikk hozza elő\nCtrl+S ARR mentése    Ctrl+Q keverő mentése (.hkp)    Ctrl+O megnyitás\nFelvétel: Num * élesítés (aktuális sáv), Num / mind ki, Num + felvétel, Stop: ↓ / szóköz\nCtrl+Alt+I Auto Punch In (L), Ctrl+Alt+O Auto Punch Out (R); Auto In-nél előgörgetéssel indul\nKeverő: Q keskeny, X széles (még egyszer: bezár). Panoráma és fader: dupla kattintás = alaphelyzet\n\nZoom: Alt+← / Alt+→ vízszintes, Alt+↑ / Alt+↓ minden sáv magassága, Z mindent, Shift+Z előző\nEgy sáv magassága: a sávfejléc alsó szélét húzd egérrel; dupla kattintás a szélén: alapméret\nVonalzó: B vált (idő / ütem / mindkettő); tempó, ütemmutató és rács alul; ütemnél a rácsra illeszt (H)\nVideó: Fájl → Videó importálása (vagy behúzás); a videósáv húzásával mozgatható; V: videóablak be/ki\nSzöveg: T szövegablak be/ki (PDF, TXT, DOC, DOCX – Fájl menü vagy behúzás); F11 teljes képernyő, Ctrl+görgő betűméret; a szóköz ott is indít/állít\nHangoskönyv: P vagy Num − punch and roll (felvétel közben: vissza a hiba előtti szünetig, előfutás, új felvétel);\nN javítandó-jelölő, Shift+N jelölők és fejezetek listája, F2 / Shift+F2 következő / előző jelölő;\nK hangerőmérő (LUFS), Ctrl+Shift+E keverés exportálása (WAV / MP3, fejezetenként is); Eszközök menü: szünetek, szobahang, beszédfelismerés\nHangfájlok ablak: F (dupla kattintás vagy húzás: beszúrás; Intézőből is behúzható WAV)\nGörgetés: Ctrl+Alt+nyilak, egérgörgő (Shift: vízszintes, Ctrl: zoom)\nMarkerek: Insert új marker; szám + Insert számozott marker;\nszám + ↓ ugrás, szám + ↑ ugrás és lejátszás, szám + Enter marker ide':
        'Play: ↑ or Space    Stop: ↓ or Space\nBack / forward: ← / →    To start / end: Home / End\nPrevious / next segment border: Ctrl+← / Ctrl+→\nPrevious / next snap point: Shift+← / Shift+→\nSet L / R locator to current position: L / R    Go to: Alt+L / Alt+R\nLoop: Y    Center current position: C    Snap: H    Follow: J\nRuler: left click = L, right click = R, Shift+left click = current position\n\nTools (left mouse button): Ctrl+M Move, Ctrl+C Copy, Ctrl+X Cut, Ctrl+T Trim,\nCtrl+E Fade In, Ctrl+F Fade Out, Ctrl+V Volume, Ctrl+U Mute, Ctrl+D Delete\nOn a tool button: left click = left mouse button, right click = right mouse button.\n\nShift+F cut at current position    Shift+D delete L–R, close gap\nShift+I insert silence L–R    Shift+C cut L–R and select\nShift+Q / Shift+W move / copy selected to the L locator\nShift+A all, Shift+U none, Shift+X invert, Shift+V same track,\nShift+G from here to end, Shift+M muted, Shift+S between L–R, Shift+R from L to end\nShift+L L+R to selection start/end, Shift+E L = selection end, Shift+B R = selection start\nCtrl+G glue    Del delete    Ctrl+Z / Ctrl+Y undo / redo\nTime stretch: Stretch tool (Ctrl+Shift+T) or Trim + Alt: drag the segment end/start (25–400%)\nRight mouse button in the editor: context menu (add/delete tracks, volume, mute, delete) –\nif another tool is on the right button, Ctrl+right click opens it\nCtrl+S save ARR    Ctrl+Q save mixer (.hkp)    Ctrl+O open\nRecording: Num * arm (current track), Num / disarm all, Num + record, Stop: ↓ / Space\nCtrl+Alt+I Auto Punch In (L), Ctrl+Alt+O Auto Punch Out (R); with Auto In it starts with pre-roll\nMixer: Q narrow, X wide (again: close). Pan and fader: double click = reset\n\nZoom: Alt+← / Alt+→ horizontal, Alt+↑ / Alt+↓ all track heights, Z everything, Shift+Z previous\nHeight of one track: drag the bottom edge of the track header; double click on the edge: default size\nRuler: B toggles (time / bars / both); tempo, meter and grid at the bottom; with bars it snaps to the grid (H)\nVideo: File → Import video (or drag in); move it by dragging the video track; V: video window on/off\nText: T text window on/off (PDF, TXT, DOC, DOCX – File menu or drag in); F11 full screen, Ctrl+wheel font size; Space plays/stops there too\nAudiobook: P or Num − punch and roll (while recording: back to the pause before the error, pre-roll, new take);\nN fix-me marker, Shift+N markers and chapters list, F2 / Shift+F2 next / previous marker;\nK loudness meter (LUFS), Ctrl+Shift+E export mix (WAV / MP3, per chapter too); Tools menu: pauses, room tone, speech recognition\nAudio files window: F (double click or drag: insert; WAV can also be dragged in from Explorer)\nScrolling: Ctrl+Alt+arrows, mouse wheel (Shift: horizontal, Ctrl: zoom)\nMarkers: Insert new marker; number + Insert numbered marker;\nnumber + ↓ go to, number + ↑ go to and play, number + Enter marker here',
    'Mozgatás / kijelölés':
        'Move / select',
    'Másolás húzással':
        'Copy by dragging',
    'Vágás a kattintás helyén':
        'Cut at the click position',
    'Eleje / vége húzása (Alt+húzás: időnyújtás)':
        'Drag start / end (Alt+drag: time stretch)',
    'Időnyújtás: a szegmens végét vagy elejét húzva a hang hossza változik,\na hangmagasság marad (mint a Cubase-ben). Ctrl+Shift+T':
        'Time stretch: dragging the segment end or start changes the length,\nthe pitch stays (like in Cubase). Ctrl+Shift+T',
    'Felúsztatás a szegmens elejétől a kattintásig':
        'Fade in from the segment start to the click',
    'Leúsztatás a kattintástól a szegmens végéig':
        'Fade out from the click to the segment end',
    'Hangerő: húzás fel/le':
        'Volume: drag up/down',
    'Szegmens némítása / vissza':
        'Mute / unmute segment',
    'Szegmens törlése':
        'Delete segment',
    'Nagyítás téglalappal, dupla kattintás: vissza':
        'Zoom with rectangle, double click: back',
    'Menü':
        'Menu',
    'Egér menü: sávok hozzáadása/törlése, hangerő, törlés (alapból a jobb egérgombon)':
        'Context menu: add/delete tracks, volume, delete (on the right mouse button by default)',
    'A projekt mintavételi frekvenciája és a felvétel bitmélysége.\nKattints az átállításhoz.':
        'Project sample rate and recording bit depth.\nClick to change.',
    'Mintavétel':
        'Sample rate',
    'Bitmélység (felvétel)':
        'Bit depth (recording)',
    'Hangkártya – bemenetek és kimenetek':
        'Audio interface – inputs and outputs',
    'ASIO vezérlőpult…':
        'ASIO control panel…',
    'Auto Punch In esetén ennyivel az L előtt indul a lejátszás':
        'With Auto Punch In, playback starts this much before L',
    'Késleltetés-kompenzáció (a felvétel pontosan a lejátszáshoz igazodik)':
        'Latency compensation (recording lines up exactly with playback)',
    'üres = a projekt mellett, <projekt>_Audio mappában':
        'empty = next to the project, in a <project>_Audio folder',
    'Bemenetek figyelése (alkalmazás és szintjelzés)':
        'Input monitoring (levels and meters)',
    'BAL LOKÁTOR (L)':
        'LEFT LOCATOR (L)',
    'AKTUÁLIS POZÍCIÓ':
        'CURRENT POSITION',
    'JOBB LOKÁTOR (R)':
        'RIGHT LOCATOR (R)',
    'Felvétel (Num +)':
        'Record (Num +)',
    'Auto Punch In az L lokátornál (Ctrl+Alt+I)':
        'Auto Punch In at the L locator (Ctrl+Alt+I)',
    'Auto Punch Out az R lokátornál (Ctrl+Alt+O)':
        'Auto Punch Out at the R locator (Ctrl+Alt+O)',
    'Ismétlés L–R között (Y)':
        'Loop between L–R (Y)',
    'Vonalzó: idő, ütem vagy mindkettő (B váltja)':
        'Ruler: time, bars or both (B toggles)',
    'Illesztés a rácshoz ütem alapú vonalzónál (az Illesztés (H) bekapcsolásával együtt)':
        'Snap to grid with the bar ruler (together with Snap (H))',
    '&Fájl':
        '&File',
    '&Szerkesztés':
        '&Edit',
    '&Nézet':
        '&View',
    '&Beállítások':
        '&Settings',
    'Hangkártya – bemenetek, kimenetek…':
        'Audio interface – inputs, outputs…',
    'Fő hangerő…':
        'Master volume…',
    'VST3 plugin mappák…':
        'VST3 plugin folders…',
    '&Súgó':
        '&Help',
    'Billentyűk':
        'Keys',
    'Fő hangerő (dB):':
        'Master volume (dB):',
    'A projekt nincs elmentve. Mentsem?':
        'The project is not saved. Save it?',
    'Megnyitás':
        'Open',
    'Soundscape ARR, AAF vagy SoundPicture projekt (*.arr *.ARR *.aaf *.AAF *.hkp);;Minden fájl (*.*)':
        'Soundscape ARR, AAF or SoundPicture project (*.arr *.ARR *.aaf *.AAF *.hkp);;All files (*.*)',
    'Mentés másként':
        'Save as',
    'SoundPicture projekt (*.hkp)':
        'SoundPicture project (*.hkp)',
    'Hány új sáv legyen?':
        'How many new tracks?',
    'Felvétel ellenőrzése (DAT-mentés?)…':
        'Check recording (DAT backup?)…',
    'DAT-mentés: egy sztereó vagy két mono WAV (bal és jobb)':
        'DAT backup: one stereo or two mono WAVs (left and right)',
    'DAT-mentés keresése és dekódolása…':
        'Searching and decoding DAT backup…',
    'AAF importálása':
        'Import AAF',
    'AAF (*.aaf *.AAF);;Minden fájl (*.*)':
        'AAF (*.aaf *.AAF);;All files (*.*)',
    'Videó (%s);;Minden fájl (*.*)':
        'Video (%s);;All files (*.*)',
    'Videó importálása':
        'Import video',
    'Új projekt mintavételi frekvenciája:':
        'Sample rate of the new project:',
    'Beszúrva: %d fájl a(z) %d. sávra (Master kimenet)%s%s':
        'Inserted: %d file(s) on track %d (Master output)%s%s',
    'VST3 plugin mappák (soronként egy):':
        'VST3 plugin folders (one per line):',
    'Beépített effekt':
        'Built-in effect',
    'ARR mentése (Soundscape 7.2)':
        'Save ARR (Soundscape 7.2)',
    'Panoráma (dupla kattintás: közép)':
        'Pan (double click: center)',
    'Hangerő (dupla kattintás: 0 dB)':
        'Volume (double click: 0 dB)',
    'Kimenet':
        'Output',
    'SoundPicture – Keverő':
        'SoundPicture – Mixer',
    'Üres sávok is':
        'Empty tracks too',
    'Hangfájlok':
        'Audio files',
    'Mappa hozzáadása…':
        'Add folder…',
    'Frissítés':
        'Refresh',
    'Hangfájl-mappa':
        'Audio file folder',
    'Beszúrás új sávra':
        'Insert on a new track',
    'Beszúrás az aktuális sávra':
        'Insert on the current track',
    'Mappa megnyitása az Intézőben':
        'Open folder in Explorer',
    'Törlés a lemezről (Lomtár)…':
        'Delete from disk (Recycle Bin)…',
    'Bemeneti szint az élesített sávokon.\nPiros négyzet felül: túlvezérlés volt – kattints rá a törléshez.\nAlul: az eddigi legnagyobb szint (dB); kattintás: törlés.':
        'Input level on armed tracks.\nRed square on top: clipping occurred – click it to clear.\nBottom: highest level so far (dB); click: clear.',
    'Szűrés név szerint…':
        'Filter by name…',
    'Plugin saját ablaka':
        'Plugin’s own window',
    'Nincs még sáv.\nJobb klikk → „Sáv hozzáadása”, vagy húzz ide egy hangfájlt.':
        'No tracks yet.\nRight click → “Add track”, or drag an audio file here.',
    'Idő':
        'Time',
    'Meghajtó:':
        'Driver:',
    'Felvétel formátuma:':
        'Recording format:',
    'Előgörgetés:':
        'Pre-roll:',
    'Felvételi mappa:':
        'Recording folder:',
    'Felvételi bemenetek (pipáld be, amelyiket használod):':
        'Recording inputs (tick the ones you use):',
    'Elejére (Home)':
        'To start (Home)',
    'Stop (↓ / szóköz)':
        'Stop (↓ / Space)',
    'Lejátszás (↑ / szóköz)':
        'Play (↑ / Space)',
    'Előre (→)':
        'Forward (→)',
    'Végére (End)':
        'To end (End)',
    'Vonalzó:':
        'Ruler:',
    'Ütem':
        'Bars',
    'Idő + ütem':
        'Time + bars',
    'Tempó:':
        'Tempo:',
    'Ütem:':
        'Meter:',
    'Rács:':
        'Grid:',
    'ütem':
        'bar',
    'Új projekt…':
        'New project…',
    'ARR / SoundPicture-projekt megnyitása…':
        'Open ARR / SoundPicture project…',
    'AAF importálása (Nuendo, Pro Tools, Cubase…)…':
        'Import AAF (Nuendo, Pro Tools, Cubase…)…',
    'DAT-mentés megnyitása (felvett WAV)…':
        'Open DAT backup (recorded WAV)…',
    'Videó importálása…':
        'Import video…',
    'ARR mentése másként…':
        'Save ARR as…',
    'Keverő mentése (SoundPicture .hkp)':
        'Save mixer (SoundPicture .hkp)',
    'SoundPicture-projekt mentése másként…':
        'Save SoundPicture project as…',
    'Kilépés':
        'Exit',
    'Visszavonás  (Ctrl+Z)':
        'Undo  (Ctrl+Z)',
    'Újra  (Ctrl+Y)':
        'Redo  (Ctrl+Y)',
    'Kijelölt szegmensek törlése  (Del)':
        'Delete selected segments  (Del)',
    'Vágás az aktuális pozíciónál  (Shift+F)':
        'Cut at current position  (Shift+F)',
    'L–R törlése, rés zárása  (Shift+D)':
        'Delete L–R, close gap  (Shift+D)',
    'L–R szünet beszúrása  (Shift+I)':
        'Insert silence L–R  (Shift+I)',
    'Ragasztás  (Ctrl+G)':
        'Glue  (Ctrl+G)',
    'Keverő – keskeny  (Q)':
        'Mixer – narrow  (Q)',
    'Keverő – széles  (X)':
        'Mixer – wide  (X)',
    'Hangfájlok ablak  (F)':
        'Audio files window  (F)',
    'Videóablak  (V)':
        'Video window  (V)',
    'Vonalzó: idő / ütem / mindkettő  (B)':
        'Ruler: time / bars / both  (B)',
    'Új projekt':
        'New project',
    'Ütem|ütés|tick (pl. 12|3|0):':
        'Bar|beat|tick (e.g. 12|3|0):',
    'Időkód (óó:pp:mm:kk) vagy ütem|ütés|tick:':
        'Timecode (hh:mm:ss:ff) or bar|beat|tick:',
    'Az R lokátor legyen az L után.':
        'The R locator must be after L.',
    'Megnyitva: %s — %d sáv, %d szegmens, %d Hz':
        'Opened: %s — %d tracks, %d segments, %d Hz',
    'A projektben %d hangfájl van. A mintavétel átállítása NEM konvertálja át őket.\nHa a fájlok mintavétele eltér a projektétől, más sebességgel és hangmagassággal szólnak%s.\n\nBiztosan átállítod %g kHz-re?':
        'The project uses %d audio files. Changing the sample rate does NOT convert them.\nIf a file’s sample rate differs from the project, it plays at a different speed and pitch%s.\n\nReally change to %g kHz?',
    'Projekt mintavétel: %g kHz':
        'Project sample rate: %g kHz',
    'Hangerő változtatása a(z) %d szegmensen (dB, + hangosabb, - halkabb):':
        'Change volume of %d segment(s) (dB, + louder, - quieter):',
    'Hangerő %+.1f dB: %d szegmens':
        'Volume %+.1f dB: %d segment(s)',
    'A(z) %d. sáv hangereje (fader, dB):':
        'Volume of track %d (fader, dB):',
    'Felvétel közben nem módosíthatók a sávok.':
        'Tracks cannot be changed while recording.',
    'Legfeljebb 256 sáv lehet (Soundscape-korlát).':
        'At most 256 tracks (Soundscape limit).',
    '%d üres sáv törölve a végéről.':
        '%d empty track(s) removed from the end.',
    'Törölve: %d fájl, %d szegmens.':
        'Deleted: %d file(s), %d segment(s).',
    'Nincs élesített sáv – jelöld ki a sávot és nyomd meg a Num * gombot (vagy a sávfejléc R gombját).':
        'No armed track – select a track and press Num * (or the R button in the track header).',
    'Előbb válaszd ki a felvételi bemeneteket:\nBeállítások → Hangkártya – bemenetek, kimenetek…':
        'First choose the recording inputs:\nSettings → Audio interface – inputs, outputs…',
    'Felvétel: ':
        'Recording: ',
    'A hangkártya most %g kHz-en jár (külső órajelnél – pl. S/PDIF – ezt a bejövő jel szabja meg),\na projekt viszont %g kHz.\n\nAz eltérés miatt a bemenet néma lehet.\nÁtállítsam a projektet %g kHz-re?':
        'The audio interface is running at %g kHz (with external clock – e.g. S/PDIF – the incoming signal sets it),\nbut the project is %g kHz.\n\nBecause of the mismatch the input may be silent.\nSwitch the project to %g kHz?',
    'Felvéve: %d sáv, %s (%s)':
        'Recorded: %d track(s), %s (%s)',
    'Egy sztereó vagy két mono WAV-fájlt válassz.':
        'Choose one stereo or two mono WAV files.',
    'Soundscape DAT-mentés: %s\nArrange: %s   Mentve: %s\nFelvételek: %s – %s\n%d take, %d part, %d virtuális sáv, %d Hz%s':
        'Soundscape DAT backup: %s\nArrange: %s   Saved: %s\nRecordings: %s – %s\n%d takes, %d parts, %d virtual tracks, %d Hz%s',
    'DAT-mentés megnyitva: %s – %d take, %d part. Mentés Soundscape 7.2 ARR-be: Ctrl+S':
        'DAT backup opened: %s – %d takes, %d parts. Save as Soundscape 7.2 ARR: Ctrl+S',
    'Videó betöltve: %s – a videósáv húzásával mozgatható, V: videóablak · a hang kibontása…':
        'Video loaded: %s – move it by dragging the video track, V: video window · extracting audio…',
    'Új projekt, %d Hz. Mentés: Ctrl+S (ARR) – az első mentéskor kérdezi a helyét.':
        'New project, %d Hz. Save: Ctrl+S (ARR) – asks for the location on first save.',
    'Legfeljebb 256 sáv lehet.':
        'At most 256 tracks.',
    '  · projekt mintavétel a fájlhoz igazítva: %g kHz':
        '  · project sample rate matched to the file: %g kHz',
    'szóló be van kapcsolva egy másik sávon, ezért ez most nem hallható':
        'solo is on for another track, so this one is not audible now',
    '  · hullámforma elemzése…':
        '  · analyzing waveform…',
    'Eltávolítás':
        'Remove',
    '(nincs VST3 a megadott mappákban)':
        '(no VST3 in the given folders)',
    'Melyik plugin ebből a fájlból?':
        'Which plugin from this file?',
    '%s ablaka nyitva – a lejátszás megy, a SoundPicture a plugin ablakának bezárásáig vár.':
        '%s window open – playback continues, SoundPicture waits until the plugin window is closed.',
    'Az időnyújtáshoz a pedalboard csomag kell.\nIndítsd újra a SoundPicture.bat-tal, az telepíti.':
        'Time stretch needs the pedalboard package.\nRestart with SoundPicture.bat, it installs it.',
    'Időnyújtás (%.1f%%)…':
        'Time stretch (%.1f%%)…',
    'A Soundscape legfeljebb 256 sávot kezel.':
        'Soundscape handles at most 256 tracks.',
    ' — %d némított szegmens nem került az ARR-be (a .hkp-ben megvan)':
        ' — %d muted segment(s) not written to the ARR (kept in the .hkp)',
    'Felvételre élesítés (Num *)':
        'Arm for recording (Num *)',
    'Felvételi bemenet':
        'Recording input',
    'Fájl':
        'File',
    'Formátum':
        'Format',
    '%d fájl, ebből %d a projektben  ·  dupla kattintás: új sávra; húzás: sávra vagy alá (új sáv)':
        '%d files, %d of them in the project  ·  double click: new track; drag: onto a track or below (new track)',
    '%s – paraméterek':
        '%s – parameters',
    '  (hiányzó fájl)':
        '  (missing file)',
    'Ütem  %g BPM %d/%d':
        'Bars  %g BPM %d/%d',
    '%d. sáv magassága: %d pixel (dupla kattintás a szélén: alapméret)':
        'Track %d height: %d pixels (double click on the edge: default size)',
    'Beszúrás: %s, %s':
        'Insert: %s, %s',
    'a meghajtó beállítása':
        'the driver settings',
    '%s%s\nBal kattintás: bal egérgomb, jobb kattintás: jobb egérgomb':
        '%s%s\nLeft click: left mouse button, right click: right mouse button',
    'Felvételi hiba: ':
        'Recording error: ',
    'Lejátszási hiba: ':
        'Playback error: ',
    'Nem található %d hangfájl:\n\n%s':
        '%d audio file(s) not found:\n\n%s',
    'Elkészült:\n%s':
        'Done:\n%s',
    '%d. sáv':
        'Track %d',
    'Sáv törlése':
        'Delete track',
    'Törlöd a lemezről ezt a(z) %d hangfájlt?\n\n%s\n\nA projektben %d szegmens használja őket – ezek is eltűnnek.\nWindowson a fájlok a Lomtárba kerülnek, onnan visszaállíthatók.':
        'Delete these %d audio file(s) from disk?\n\n%s\n\n%d segment(s) in the project use them – they will be removed too.\nOn Windows the files go to the Recycle Bin and can be restored from there.',
    'Nem sikerült törölni:\n':
        'Could not delete:\n',
    '%d. sáv ← %s':
        'Track %d ← %s',
    'A bal és a jobb csatorna fel volt cserélve; javítottam.':
        'Left and right channels were swapped; fixed.',
    '\n\nA következő ablakban válaszd ki, hová kerüljenek a take-ek (WAV).':
        '\n\nIn the next window choose where the takes (WAV) should go.',
    'Hová kerüljön a kibontott projekt? (ebben új mappa készül: %s)':
        'Where should the extracted project go? (a new folder is created in it: %s)',
    'A kibontás megszakítva.':
        'Extraction cancelled.',
    'Take-ek kiírása: %s …':
        'Writing takes: %s …',
    'Hiba a kibontás közben:\n%s':
        'Error during extraction:\n%s',
    'A videónak nincs hangja.':
        'The video has no audio.',
    '%s (videó hang)':
        '%s (video audio)',
    '%s hang':
        '%s audio',
    'Videó hangja egy új sávra került (%d. sáv) – a videóval együtt mozog.':
        'The video’s audio was placed on a new track (track %d) – it moves together with the video.',
    'Videó hangja egy új sávra került (%d. sáv) – a videóval együtt mozog.  · hullámforma elemzése…':
        'The video’s audio was placed on a new track (track %d) – it moves together with the video.  · analyzing waveform…',
    'FIGYELEM: eltérő mintavétel (%s) – más sebességgel szól':
        'WARNING: different sample rate (%s) – plays at a different speed',
    'A pluginokhoz a pedalboard csomag kell.\nIndítsd újra a SoundPicture.bat-tal, az telepíti.\n\n%s':
        'Plugins need the pedalboard package.\nRestart with SoundPicture.bat, it installs it.\n\n%s',
    'Beállítások':
        'Settings',
    'A plugin nem tölthető be:\n%s\n\n%s':
        'The plugin cannot be loaded:\n%s\n\n%s',
    'Időnyújtás kész: %.1f%% → %s':
        'Time stretch done: %.1f%% → %s',
    'Felülírjam ezt az ARR-t?\n%s\n\n(Az előző változat .bak néven megmarad.)\nNem = mentés más néven':
        'Overwrite this ARR?\n%s\n\n(The previous version is kept as .bak.)\nNo = save under another name',
    'Üres insert – kattints plugin betöltéséhez':
        'Empty insert – click to load a plugin',
    'Ez a plugin nem ad ki állítható paramétert – használd a saját ablakát.':
        'This plugin exposes no adjustable parameters – use its own window.',
    '%s %s   sáv %+d':
        '%s %s   track %+d',
    'Hiba: %s':
        'Error: %s',
    'Nem indítható: %s':
        'Cannot start: %s',
    'A vezérlőpult nem nyitható meg (hibakód %d).':
        'The control panel cannot be opened (error code %d).',
    'A vezérlőpult nem nyitható meg: %s':
        'The control panel cannot be opened: %s',
    'FIGYELEM: a(z) %s. sáv bemenete teljesen néma! (%s) – Jó bemenet van kiválasztva? S/PDIF-nél az órajel és a mintavétel egyezik a DAT-tal?':
        'WARNING: the input of track %s is completely silent! (%s) – Is the right input selected? With S/PDIF, do the clock and sample rate match the DAT?',
    'A hangkártya nem indítható:\n%s\n\nBeállítások → Hangkártya…':
        'The audio interface cannot be started:\n%s\n\nSettings → Audio interface…',
    'Nincs sáv. Jobb klikk a szerkesztőablakban → Sáv hozzáadása.':
        'No tracks. Right click in the editor → Add track.',
    'Nem sikerült megnyitni:\n%s':
        'Could not open:\n%s',
    'Mentési hiba:\n%s':
        'Save error:\n%s',
    'Sáv hozzáadása':
        'Add track',
    'Több sáv hozzáadása…':
        'Add several tracks…',
    'Üres sávok törlése a végéről':
        'Delete empty tracks at the end',
    'A(z) %d. sávon %d szegmens van. Biztosan törlöd a sávot?\n(A hangfájlok megmaradnak; Ctrl+Z visszahozza.)':
        'Track %d has %d segment(s). Really delete the track?\n(The audio files are kept; Ctrl+Z brings it back.)',
    'Bemenetek beállítása…':
        'Input settings…',
    'A hangkártya nem indítható:\n%s':
        'The audio interface cannot be started:\n%s',
    'A(z) %d. bemenet nincs megnyitva.':
        'Input %d is not open.',
    'A felvételi fájl nem hozható létre:\n%s':
        'The recording file cannot be created:\n%s',
    'Felvételi hiba: %s':
        'Recording error: %s',
    'A felvétel egy Soundscape DAT-mentésnek látszik.\n\nKibontsam a take-eket és megnyissam az arrangementet?':
        'The recording looks like a Soundscape DAT backup.\n\nExtract the takes and open the arrangement?',
    'Egy fájl esetén sztereó WAV kell (vagy válassz két mono fájlt).':
        'With one file a stereo WAV is needed (or choose two mono files).',
    'Ez nem bontható ki DAT-mentésként:\n\n%s':
        'This cannot be extracted as a DAT backup:\n\n%s',
    'A videó hangja nem bontható ki: %s':
        'The video’s audio cannot be extracted: %s',
    'Videó betöltve: %s – %s':
        'Video loaded: %s – %s',
    'Nem olvasható WAV fájl:\n':
        'Unreadable WAV file:\n',
    'Újrakeresés':
        'Rescan',
    'VST3 mappák…':
        'VST3 folders…',
    'A plugin ablaka nem nyitható meg:\n%s':
        'The plugin window cannot be opened:\n%s',
    'Időnyújtási hiba:\n%s':
        'Time stretch error:\n%s',
    'ARR mentési hiba:\n%s':
        'ARR save error:\n%s',
    'Időnyújtás: %.1f%%   új hossz %s   (eredeti %s)':
        'Time stretch: %.1f%%   new length %s   (original %s)',
    'ÚJ sávra':
        'to a NEW track',
    'Felvételi mappa':
        'Recording folder',
    '   (a projekt %d Hz – az ASIO átállítja)':
        '   (project is %d Hz – ASIO will switch)',
    ' (%d fájl eltérne)':
        ' (%d file(s) would differ)',
    ' (%d kijelölve)':
        ' (%d selected)',
    'Hangerő változtatása (dB)…':
        'Change volume (dB)…',
    'Hangerő alaphelyzet (0 dB, fade nélkül)':
        'Reset volume (0 dB, no fades)',
    'Némítás be / ki':
        'Mute on / off',
    'Szegmens törlése a sávról  (Del)':
        'Delete segment from the track  (Del)',
    'Új sáv beszúrása fölé':
        'Insert new track above',
    'Új sáv beszúrása alá':
        'Insert new track below',
    'Sáv hangereje (fader)…':
        'Track volume (fader)…',
    'Sáv összes szegmensének kijelölése':
        'Select all segments of the track',
    'Nincs kiválasztott bemenet…':
        'No input selected…',
    'A mappa már létezik és nem üres:\n%s\n\nFelülírjam a take-eket?':
        'The folder already exists and is not empty:\n%s\n\nOverwrite the takes?',
    'A hullámforma nem készült el: ':
        'The waveform could not be made: ',
    'hullámforma elemzése…':
        'analyzing waveform…',
    'Hangkártya: %s':
        'Audio interface: %s',
    '\\n(nincs a projektben)':
        '\\n(not in the project)',
    'Eltér a projekt mintavételétől (%d Hz)!':
        'Differs from the project sample rate (%d Hz)!',
    'Másolás':
        'Copy',
    'Mozgatás':
        'Move',
    '%d. sávra':
        'to track %d',
    '● FELVÉTEL':
        '● RECORDING',
    'Illesztés: %s (H)':
        'Snap: %s (H)',
    'Követés: %s (J)':
        'Follow: %s (J)',
    'Vágás itt':
        'Cut here',
    'Hangfájl törlése a lemezről (Lomtár)…':
        'Delete audio file from disk (Recycle Bin)…',
    'Paraméterek a SoundPicture ablakában (mozgatható, nem állítja meg a programot)':
        'Parameters in a SoundPicture window (movable, does not block the program)',
    'Hangerő %+.1f dB':
        'Volume %+.1f dB',
    '● vár (L)':
        '● waiting (L)',
    'Élesítve: %s':
        'Armed: %s',
    'Szám: ':
        'Number: ',
    '\nNem tölthető be: ':
        '\nCannot be loaded: ',
    'Van újabb SoundPicture-mentés ehhez a projekthez:\n%s\n\nAzt nyissam meg?':
        'There is a newer SoundPicture save for this project:\n%s\n\nOpen that one?',
    'SoundPicture – Videó':
        'SoundPicture – Video',
    'VIDEÓ':
        'VIDEO',
    'SoundPicture – Videó: %s':
        'SoundPicture – Video: %s',
    'Nincs videó. Húzz be egy videót a szerkesztőablakba (vagy Fájl → Videó importálása).':
        'No video. Drag a video into the editor (or File → Import video).',
    'Videó kezdete: %s':
        'Video start: %s',
    'Videó hiba: %s':
        'Video error: %s',
    'Videó betöltése…':
        'Loading video…',
    '(a videón kívül)':
        '(outside the video)',
    'Videóablak be / ki  (V)':
        'Video window on / off  (V)',
    'Videó kezdete az aktuális pozícióra':
        'Video start at the current position',
    'Videó kezdete a projekt elejére':
        'Video start at the project start',
    'Videó eltávolítása':
        'Remove video',
    'Hangerő':
        'Volume',
    'Mélyvágó (HPF)':
        'Low cut (HPF)',
    'Magasvágó (LPF)':
        'High cut (LPF)',
    'EQ sáv':
        'EQ band',
    'Mély polc':
        'Low shelf',
    'Zajzár':
        'Noise gate',
    'Zengető':
        'Reverb',
    'Késleltetés':
        'Delay',
    'pedalboard nincs telepítve':
        'pedalboard is not installed',
    'Az időnyújtáshoz a pedalboard csomag kell (pip install pedalboard).':
        'Time stretch needs the pedalboard package (pip install pedalboard).',
    'Erősítés':
        'Gain',
    'Vágás':
        'Cutoff',
    'Küszöb':
        'Threshold',
    'Arány':
        'Ratio',
    'Teremméret':
        'Room size',
    'Csillapítás':
        'Damping',
    'Száraz':
        'Dry',
    'Szélesség':
        'Width',
    'Visszacsatolás':
        'Feedback',
    'Nincs exportálható szegmens.':
        'No segments to export.',
    'Legfeljebb %d sáv menthető ARR-be.':
        'At most %d tracks can be saved to ARR.',
    'Plugin nem tölthető be:':
        'Plugin cannot be loaded:',
    'Lomtárba helyezés sikertelen (kód %d)':
        'Moving to the Recycle Bin failed (code %d)',
    'Hiányos AIFF: ':
        'Incomplete AIFF: ',
    'ASIO csatornanevek nem olvashatók:':
        'ASIO channel names cannot be read:',
    'Nem WAV fájl: ':
        'Not a WAV file: ',
    'Hiba a fájl megnyitásakor:':
        'Error opening the file:',
    'Nincs hanganyag: ':
        'No audio: ',
    'Nem találom a mentés előjátékát (fűrészjel). Bitpontos a felvétel, és a bal/jobb csatorna a helyén van?':
        'Cannot find the backup preamble (sawtooth). Is the recording bit-exact, and are left/right channels in place?',
    'Nincs „BUFV” azonosító a fejlécben – ismeretlen mentésformátum.':
        'No “BUFV” identifier in the header – unknown backup format.',
    'Nem találom az arrange fájlnevét a fejlécben.':
        'Cannot find the arrange file name in the header.',
    'Nem találom a take-hossz táblákat.':
        'Cannot find the take length tables.',
    'Nem találom a mintavételi frekvencia táblát.':
        'Cannot find the sample rate table.',
    'Nem találom a take-nevek tábláját.':
        'Cannot find the take name table.',
    'Ez a szalag „%s” formátumú; csak a BUFV1.8-at ismerem.':
        'This tape is in “%s” format; only BUFV1.8 is known.',
    '%d hibás minta a fejlécsávban (DAT-kiesés); %d pótolva a fejléc másik példányából.':
        '%d bad samples in the header band (DAT dropout); %d repaired from the other header copy.',
    'A felvétel rövidebb a mentésnél: %d minta (%.1f s) hiányzik; a csonka take-ek jelölve.':
        'The recording is shorter than the backup: %d samples (%.1f s) missing; truncated takes are marked.',
    '%d part érvénytelen take-hivatkozással (kimaradnak).':
        '%d part(s) with invalid take reference (skipped).',
    'A felvétel nem bitpontos: a fejléc példányai elcsúsztak (távolságok: %s). A hangkártya órajele valószínűleg nem a DAT digitális kimenetéről járt. Állítsd a hangkártya órajelét a digitális bemenetre (S/PDIF / AES), és vedd fel újra.':
        'The recording is not bit-exact: the header copies have drifted (distances: %s). The interface clock was probably not locked to the DAT digital output. Set the interface clock to the digital input (S/PDIF / AES) and record again.',
    'Take kiírása: %s':
        'Writing take: %s',
    'Ez nem AAF fájl (nincs Header).':
        'This is not an AAF file (no Header).',
    'Az AAF-ben nincs tartalom (ContentStorage).':
        'The AAF has no content (ContentStorage).',
    'Beágyazott hang kibontva: %s':
        'Embedded audio extracted: %s',
    'Nincs kompozíció az AAF-ben.':
        'No composition in the AAF.',
    'A kompozícióban nincs hangsáv.':
        'The composition has no audio track.',
    'SoundPicture – hiba':
        'SoundPicture – error',
    'ARR mentve: %s (%d szegmens)':
        'ARR saved: %s (%d segments)',
    '+ Mappa':
        '+ Folder',
    'Puffer:':
        'Buffer:',
    'Master kimenet:':
        'Master output:',
    '%s — %d bemenet, %d kimenet, alap %d Hz%s':
        '%s — %d inputs, %d outputs, default %d Hz%s',
    'Vissza (←)':
        'Back (←)',
    'AAF export (Nuendo / Pro Tools)…':
        'AAF export (Nuendo / Pro Tools)…',
    'Mentve: ':
        'Saved: ',
    'Ki %d':
        'Out %d',
    'Be %d':
        'In %d',
    'Be: –':
        'In: –',
    'Hossz':
        'Length',
    'Fut: %d bemenet, kimenetek: %s':
        'Running: %d inputs, outputs: %s',
    'Szegmens':
        'Segment',
    '%s   hossz %s   %s':
        '%s   length %s   %s',
    '%d minta':
        '%d samples',
    'AAF export hiba:\n%s':
        'AAF export error:\n%s',
    'Be%d':
        'In%d',
    '  (%d szegmens!)':
        '  (%d segments!)',
    '%s\\nA projektben: %d szegmens':
        '%s\\nIn the project: %d segments',
    'Bal: %s':
        'Left: %s',
    'Jobb: %s':
        'Right: %s',
    '%s  ·  kezdete %s':
        '%s  ·  starts %s',
    'Magas polc':
        'High shelf',
    'Kompresszor':
        'Compressor',
    'Frekvencia':
        'Frequency',
    'Projekt':
        'Project',
    'Zengett':
        'Wet',
    ' st':
        ' st',
    'Új sztereó sáv beszúrása alá':
        'Insert new stereo track below',
    'Sztereó sáv (két bemenet, sztereó fájl)':
        'Stereo track (two inputs, stereo file)',
    'Sztereó sáv hozzáadása':
        'Add stereo track',
    'A(z) %d. sáv sztereó: két bemenetről vesz fel egy sztereó fájlba.':
        'Track %d is stereo: records two inputs into one stereo file.',
    'A(z) %d. sáv mono.':
        'Track %d is mono.',
    'Sztereó bemenetpár (bal + jobb)':
        'Stereo input pair (left + right)',
    'Nincs két szomszédos bemenet kiválasztva…':
        'No two adjacent inputs selected…',
    'A(z) %d. sáv sztereó, de nincs két szomszédos felvételi bemenet kiválasztva.\nBeállítások → Hangkártya – bemenetek, kimenetek…':
        'Track %d is stereo, but no two adjacent recording inputs are selected.\nSettings → Audio device – inputs, outputs…',
    'Be %d+%d':
        'In %d+%d',
    'Be%d+%d':
        'In%d+%d',
    'Sztereó fájl szétbontása két mono fájlra: %s':
        'Splitting stereo file into two mono files: %s',
    'A sztereó sávok két mono sávvá bontásával %d sáv lenne; a Soundscape legfeljebb %d sávot kezel.':
        'Splitting the stereo tracks into mono pairs would give %d tracks; Soundscape handles at most %d tracks.',
    ' — %d sztereó sáv két mono sávként (a Soundscape mono sávokkal dolgozik; a SoundPicture a .hkp-ből sztereóként nyitja)':
        ' — %d stereo track(s) saved as mono pairs (Soundscape works with mono tracks; SoundPicture reopens them as stereo from the .hkp)',
    '\n\n%d sztereó sáv két mono sávként került bele (bal és jobb).':
        '\n\n%d stereo track(s) were exported as two mono tracks (left and right).',
    'Zajkapu (NoiseGate) – a szünetek halkítása…  (Ctrl+Shift+G)':
        'Noise gate – lower the pauses…  (Ctrl+Shift+G)',
    'Zajkapu (NoiseGate)…  (Ctrl+Shift+G)':
        'Noise gate…  (Ctrl+Shift+G)',
    'Zajkapu (NoiseGate) beállításai':
        'Noise gate settings',
    'Szintek':
        'Levels',
    'Időzítés':
        'Timing',
    'Hosszak és rámpák':
        'Lengths and fades',
    'E szint (csúcsérték) fölött nyit a kapu.':
        'The gate opens above this (peak) level.',
    'E szint alatt zár a kapu (legfeljebb az On szint).':
        'The gate closes below this level (at most the On level).',
    'A zárt részek hangereje „Floor” módban.':
        'Level of the gated parts in Floor mode.',
    'Ennyi ideig kell az On szint fölött maradnia a nyitáshoz.':
        'The signal must stay above the On level this long to open the gate.',
    'A nyitott rész ennyivel a nyitás előtt kezdődik.':
        'The open part starts this much before the trigger.',
    'A szint leesése után ennyivel később zár.':
        'The gate closes this much after the level drops.',
    'Ennél rövidebb nyitott rész nem marad meg.':
        'Open parts shorter than this are dropped.',
    'Ennél rövidebb zárt rész nem keletkezik.':
        'Closed parts shorter than this are not created.',
    'Hangerő-rámpa a nyitott részek elején.':
        'Fade at the start of the open parts.',
    'Hangerő-rámpa a nyitott részek végén.':
        'Fade at the end of the open parts.',
    'A zárt részek eltávolítása (Remove)':
        'Remove parts where gate is off',
    'A zárt részek némítása (Mute)':
        'Mute parts where gate is off',
    'A zárt részek lehalkítása a Floor szintre (Floor Level)':
        "'Floor Level' parts where gate is off",
    'Tipp: az On Lvl a szünetek zaja fölé, a beszéd halk részei alá kerüljön.':
        'Tip: set On Lvl above the noise in the pauses and below the quiet parts of the speech.',
    'Mentés…':
        'Save…',
    'Alapértékek':
        'Defaults',
    'Szintmérés':
        'Measure levels',
    'Megméri a kijelölés zajszintjét és beszédszintjét, és javasol On/Off szintet.':
        'Measures the noise and speech level of the selection and suggests On/Off levels.',
    'OK':
        'OK',
    'Zajkapu-beállítás megnyitása':
        'Open noise gate preset',
    'Zajkapu-beállítás mentése':
        'Save noise gate preset',
    'Zajkapu-beállítás (*.hkgate);;Minden fájl (*)':
        'Noise gate preset (*.hkgate);;All files (*)',
    'Zajkapu-beállítás (*.hkgate)':
        'Noise gate preset (*.hkgate)',
    'A beállítás nem olvasható:\n%s':
        'The preset cannot be read:\n%s',
    'Nincs mit megmérni.':
        'Nothing to measure.',
    'Zajszint ≈ %.1f dB, beszédszint ≈ %.1f dB. Javaslat: On Lvl %.1f dB, Off Lvl %.1f dB – beállítva.':
        'Noise ≈ %.1f dB, speech ≈ %.1f dB. Suggested: On Lvl %.1f dB, Off Lvl %.1f dB – set.',
    'Nincs kijelölt szegmens és az aktuális sávon sincs mit kapuzni.':
        'No part is selected and there is nothing to gate on the current track.',
    'eltávolítva':
        'removed',
    'némítva':
        'muted',
    'lehalkítva %g dB-re':
        'lowered to %g dB',
    'Zajkapu: %d nyitott rész, %d zárt rész %s – a szegmensek egyenként szerkeszthetők, Ctrl+Z visszaállítja.':
        'Noise gate: %d open parts, %d closed parts %s – the parts can be edited one by one, Ctrl+Z undoes it.',
    'Zajkapu…':
        'Noise gate…',
    'Kombinált eszköz (mint a Cubase-ben): a szegmens közepét húzva mozgatás, a szélét húzva\naz eleje / vége, a bal felső sarkát húzva fade in, a jobb felsőt fade out,\nfelül középen a hangerő. Kattintás: kijelölés.':
        'Smart tool (as in Cubase): drag the middle of a part to move it, its edges to trim,\nthe top-left corner for fade in, the top-right for fade out,\nthe top middle for volume. Click: select.',
    'Fade in: húzd jobbra (vissza a szélig: nincs fade)':
        'Fade in: drag right (back to the edge: no fade)',
    'Fade out: húzd balra (vissza a szélig: nincs fade)':
        'Fade out: drag left (back to the edge: no fade)',
    'Hangerő: húzd fel / le':
        'Volume: drag up / down',
    'Fade in: %.3f s':
        'Fade in: %.3f s',
    'Fade out: %.3f s':
        'Fade out: %.3f s',
    'Nincs fade':
        'No fade',
    'Kijelölt szegmensek bounce-olása egy szegmensbe':
        'Bounce selected parts into one part',
    'Kijelöltek bounce-olása egy szegmensbe (vágások, fade-ek, hangerő)':
        'Bounce selection into one part (cuts, fades, volume)',
    'A kijelölésben nincs megszólaló szegmens.':
        'There is no audible part in the selection.',
    'Megszakítva.':
        'Cancelled.',
    'Jelölj ki egy vagy több szegmenst (pl. egy összevágott, formázott zenét).':
        'Select one or more parts (e.g. an edited, shaped piece of music).',
    'Bounce kész: %d szegmens lett egy – Ctrl+Z visszaállítja az eredeti darabokat.':
        'Bounce done: %d parts became one – Ctrl+Z restores the original pieces.',
    'A bounce túlvezérelt (0 dB fölött), a fájl torzít:\n%s\n\nHalkítsd a szegmenseket, vagy állítsd a felvételi formátumot 32 bit float-ra, és csináld újra.':
        'The bounce clips (above 0 dB), the file is distorted:\n%s\n\nLower the parts, or set the recording format to 32-bit float, and do it again.',
    'Bounce…':
        'Bounce…',
    'A SoundPicture-ről…':
        'About SoundPicture…',
    'A SoundPicture-ről':
        'About SoundPicture',
    '<b>SoundPicture %s</b><br><br>HD-rekorder és szerkesztő a Soundscape munkamenetével, dedikált hardver nélkül, bármilyen ASIO-hangkártyával.<br>Megnyitja és menti a Soundscape 7.2 .ARR projekteket, olvassa a régebbi projekteket és a DAT-mentéseket, AAF-et és DAWprojectet ír és olvas.<br><br>Szabad szoftver: a GNU General Public License 3. változata (GPLv3) szerint terjeszthető és módosítható. GARANCIA NÉLKÜL. Részletek: LICENSE.txt.<br><br>A SoundPicture független program: nem az SSL (Solid State Logic) terméke, és semmilyen kapcsolatban nem áll vele. A „Soundscape” és az „SSL” a jogtulajdonosaik védjegyei.<br><br>A program mesterséges intelligencia (Claude, Anthropic) segítségével készült.':
        '<b>SoundPicture %s</b><br><br>An HD recorder and editor with the Soundscape workflow, without dedicated hardware, on any ASIO audio interface.<br>It opens and saves Soundscape 7.2 .ARR projects, reads older projects and DAT backups, and reads and writes AAF and DAWproject.<br><br>Free software: you may redistribute and modify it under the GNU General Public License version 3 (GPLv3). WITHOUT ANY WARRANTY. Details: LICENSE.txt.<br><br>SoundPicture is an independent program: it is not a product of SSL (Solid State Logic) and is not affiliated with it in any way. "Soundscape" and "SSL" are trademarks of their respective owners.<br><br>The program was written with the help of artificial intelligence (Claude, Anthropic).',
}
