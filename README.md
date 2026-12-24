# SoundPicture

**An HD recorder and editor with the SSL Soundscape workflow – no Soundscape hardware needed.**

SoundPicture (originally "Hangkép", Hungarian for "sound picture") runs on an ordinary Windows PC with any ASIO audio
interface. It opens and saves **Soundscape 7.2 `.ARR` arrangements**, reads older Soundscape
projects and **Soundscape DAT backups**, and exchanges projects with other DAWs through
**AAF** and **DAWproject**. The layout, the tools and the keyboard shortcuts follow
Soundscape, so a Soundscape user can start working right away.

It was made by a Hungarian audiobook producer who has worked with Soundscape for 30 years,
first for his own studio. It is shared here as free software, in the hope that it is useful
to other Soundscape users, and that some of them will help to develop it further.

> **SoundPicture is an independent program.** It is not a product of SSL (Solid State Logic) and
> is not affiliated with, endorsed or supported by SSL in any way. "Soundscape" and "SSL" are
> trademarks of their respective owners. No SSL software or files are included.

> **AI-assisted.** Most of the code was written with the help of an AI model (Claude, by
> Anthropic), directed and tested by the author in daily studio work.

## Status

**Beta.** It is used daily in one studio (Windows, Universal Audio Apollo over ASIO), and
was tested with the author's own Soundscape projects and DAT tapes. Other Soundscape
versions, other hardware and other projects will certainly bring surprises – please report
them (see *Contributing*). Keep backups of your projects: when SoundPicture saves over an
`.ARR`, the previous version is kept as `.ARR.bak`.

Windows only for now. The user interface is Hungarian or English (Settings → Language).

## What it does

**Soundscape compatibility**
- Opens and saves Soundscape 7.2 `.ARR` (AFFV2.8) arrangements; the saved files open in
  Soundscape 7.2 again. Stereo tracks are saved as L/R mono track pairs.
- Reads older AFFV2.1 / 2.2 projects (`.TAK` audio is converted to WAV).
- Restores **Soundscape DAT backups (BUF V1.8)**: record the tape bit-exactly through a
  digital input (S/PDIF or AES, interface clocked from the DAT), on two mono tracks or one
  stereo track. SoundPicture recognises the backup after you stop, and extracts the takes and the
  arrangement. A recorded WAV can also be opened later.

**Exchange with other DAWs**
- AAF export and import (Nuendo, Cubase, Pro Tools, Logic…)
- DAWproject export and import (Cubase 14+, Bitwig, Studio One…)
- Experimental Pro Tools `.ptx` import

**Recording and editing**
- Recording on any number of mono or stereo tracks, 16 / 24 / 32-bit float, 44.1–192 kHz,
  punch in / out, auto punch, Cubase-style take lanes
- Soundscape tools (move, copy, cut, trim, fade, volume, mute, delete…) on the left and right
  mouse buttons, plus a combined "smart" mouse tool: drag the middle to move, the edges to
  trim, the top corners for fades, the top middle for volume
- Non-destructive, editable **Noise Gate** like Soundscape's (Remove / Mute / Floor Level)
- Bounce selected parts into one part; track bounce with plug-ins
- Mixer with continuous pan, VST3 plug-ins with delay compensation, multiple outputs
- Talkback for the director (push-to-talk or automatic when stopped)

**Audiobook tools**
- Text window for PDF / DOC / DOCX / TXT that can follow playback
- Punch-and-roll correction, "to be fixed" notes, long-pause finder, room tone filler
- Mouth click repair and breath lowering, tone and level matching
- Loudness meter (EBU R128 / ACX), chapter export to WAV / MP3 with ACX presets
- Optional speech recognition (faster-whisper) to compare the reading with the text

## Download and install

No Python and no programming knowledge are needed. Choose one:

- **`SoundPicture-x.y.z-Setup.exe`** – the installer (recommended). It puts SoundPicture in
  Program Files, adds a Start menu entry and, if you want, a desktop icon and opens `.hkp`
  projects with a double-click. Uninstall it from Windows Settings → Apps.
- **`SoundPicture-x.y.z-portable.zip`** – unzip it anywhere (even onto a USB stick) and run
  `SoundPicture.exe`. Settings stay next to the program, nothing is installed.

Windows 10 or 11, 64-bit. Then: Settings → Audio device, choose your ASIO driver, inputs and
outputs.

The program is not code-signed (that costs money every year), so Windows SmartScreen may say
"Windows protected your PC" the first time. Click **More info → Run anyway**. If you prefer,
you can build it yourself from the source, see below.

## For developers: running and building from source

SoundPicture is written in Python (3.12 or 3.13 recommended).

- Run from source: double-click `SoundPicture.bat`. On the first start it installs the needed
  packages (PySide6, numpy, sounddevice, pedalboard; optionally faster-whisper).
- Build the portable zip and the installer: run `Keszits_exe.bat`. The results go to the
  `Kiadas` folder. The installer needs the free Inno Setup 6
  (`winget install JRSoftware.InnoSetup`).
- On GitHub the same build can be run from the Actions tab (`.github/workflows/build-windows.yml`,
  "Run workflow"); the finished files appear under the run's Artifacts.

The machine-reading (TTS) menu needs a separate Hungarian text-to-speech program that is not
part of this package; without it that menu just reports that no reader was found.

## Contributing

Bug reports, Soundscape files that do not open correctly (an `.ARR` with a short
description is often enough), fixes and new features are welcome. Please describe your
Soundscape version, your audio interface and what you expected to happen.

## License

Copyright (C) 2026 the SoundPicture authors.

This program is free software: you can redistribute it and/or modify it under the terms of
the GNU General Public License as published by the Free Software Foundation, either version 3
of the License, or (at your option) any later version. It is distributed in the hope that it
will be useful, but **WITHOUT ANY WARRANTY**; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See `LICENSE.txt`.

Third-party components and their licenses: see `THIRD_PARTY.txt`. The source code of every
release is published next to the downloads, as the GPL requires.
