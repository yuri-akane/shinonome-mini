# Shinonome Mini – A minimal console BMS player

A minimal console BMS player written in Python. It runs in a terminal using `curses` and plays audio via **miniaudio**.
- Minimal dependencies – **miniaudio** for sound playback and optional **pynput** and **numpy**

## Features
- Supports **bms / bmson**
- Supports **SP(5,7keys), DP(10,14keys), and 9,4,6keys**
- Supports **AUTO PLAY / MIRROR / RANDOM / EASY / HARD** options
- Simple configuration through `settings.toml`
- No network connections, No output files
- "SOLID" gauge option: init 60% with harder gauge

## Dependencies
- Python 3.10+
- **miniaudio** – tiny cross‑platform audio library
- **pynput**(optional) – library for detecting Shift / Ctrl / Alt keys
- **numpy**(optional) – for less cpu usage 
- Standard library modules only (curses, json, re, os, and select (or msvcrt))
   - on Windows, pip install `windows-curses`.

## Quick Start
```bash
# 1. Create a virtual environment
python3 -m venv venv

# 2. Activate it (Linux/macOS)
source venv/bin/activate
# On Windows use: venv\\Scripts\\activate

# 3. Install the required package
pip3 install miniaudio pynput numpy
# pkg install python-numpy # termux or so
# pip install windows-curses # windows
```

## Running the game
```bash
python3 cnnm.py path/to/your_chart.bms
```
- The player will launch a curses UI.
- Press **Esc** to quit (configurable via settings).
- If the display looks odd, set the terminal to fullscreen or smaller font-size or use --tiny option.

## playlists
```bash
python3 bmsfd.py
```
- fd-like playlist (music selection).
- key_up/k: move up, key_down/j: move down, enter: select dir or play bms, backspace: back to parent dir, esc: exit
- "l": list all bms of subdir recursively. (this may take a long time). toggle for default view.
- "F7": advanced mode (options not often used)
- Configure settings.toml and set your bms folders to "allowed_roots".
- independent of other modules.
   - other bms viewers and players can be launched (also configure settings.toml).

## menu window (example)
- press a key to toggle an option, and press Enter to start.
```
Shinonome-Mini -- Minimal Console BMS Player
  Song: ^☆^ さくらなみこのかぜ ^☆^ / Artist: #ねここ14歳(obj:futher)
  Audio ready.

  === PLAY OPTIONS ===
    [A] AUTO PLAY    : ON
    [S] AUTO SCRATCH : OFF
    [M] MIRROR       : OFF
    [R] RANDOM       : OFF
    [E] EASY         : OFF
    [H] HARD GAUGE   : OFF
    [O] SHOW MEASURES: ON
    [keyup/down] HS (Hispeed) : 1.2
    [L] SCRATCH SIDE : LEFT
    [$] SOLID GAUGE  : OFF

  Press key [A/S/M/R/E/H/O/L/$] to toggle option.

  Press [Enter] to START PLAY
  Press [esc] to Quit
```

## game window example (--mini)
- white as [], black as ::, scratch as XX, long note as | , mine as M!(reverse)
   - 9keys: () ^^ && >> OO << && ^^ ()
   - if you want to customize notes, edit constants.py.
```
  Shinonome-Mini -- Minimal Console BMS Player
  Song: ^☆^ さくらなみこのかぜ ^☆^ / Artist: #ねここ14歳(obj:futher)
  BPM: 931.0 | Time: 123.80s | HS: 100.0

    |    |[]  |    |[]  |    |[]  |    |[]  | HARD SOLID: [============----|----]  60.0%
    |    |    |    |    |    |    |    |    |
    |    |    |::  |    |::  |    |::  |    | EX SCORE:     0 /  3240
    |    |[]  |    |[]  |    |[]  |    |[]  | COMBO   :     0  (MAX:     0)
    |    |    |    |    |    |    |    |    |
    |    |    |::  |    |::  |    |::  |    | P:   0 G:   0 g:   0 B:   0 M:   0
    |    |[]  |    |[]  |    |[]  |    |[]  |
    |    |    |    |    |    |    |    |    |
    |    |    |::  |    |::  |    |::  |    |
    |    |[]  |    |[]  |    |[]  |    |[]  |
    |    |    |    |    |    |    |    |    |
    |    |    |::  |    |::  |    |::  |    |
    |    |[]  |    |[]  |    |[]  |    |[]  |
    |    |    |    |    |::  |    |::  |    |
    |    |[]  |    |[]  |    |[]  |    |[]  |
    |    |    |    |    |    |    |    |    |
  * +----+----+FL--+----+----+----+FL--+----+
  /  [S]  [1]  [2]  [3]  [4]  [5]  [6]  [7]
    [       AUTOPLAY MODE ACTIVE       ]

    Press esc to quit playing
```
## result window example (--mini)
```
  +------------------------------------------------+
  |                                                |
  |            S T A G E   F A I L E D             |
  |                                                |
  |          ~  Failed (Gauge: 22.0%)  ~           |
  |                                                |
  |   ---  Results  ---                            |
  |    PERFECT :     0                             |
  |    GREAT   :     0                             |
  |    GOOD    :     0                             |
  |    BAD     :     0                             |
  |    MISS    :     0                             |
  |                                                |
  |    EX SCORE :     0 /  1286                    |
  |    MAX COMBO:     0                            |
  |    MIN GAUGE:  22.0% / MAX GAUGE:  22.0%       |
  |              Press [esc] to Quit               |
  +------------------------------------------------+ 
```

## game window example (--tiny)
- extreme tiny window. notes only and gauge, 8x8 chars at 7keys.
- white as "*", black as ",", scratch as "X", long note as "|" , mine as "!"(reverse)
   - 9keys: o ^ & > o < & ^ o
   - if you want to customize notes, edit constants.py.

```example：Heavenly Door (CHALLENGE : AIR Special)
        |
        |
  * * * |
     ,  |
        |
 X*     *
  !!!!!!!
 ==------
```

## result window example (--tiny)
```
  +------------------+
  |      FAILED      |
  |   GAUGE 22.0%    |
  | P:   0  G:   0   |
  | g:   0  B:   0   |
  | M:   0           |
  | EX:    0/1286    |
  | MAX:   0         |
  |    [esc] Quit    |
  +------------------+
```

## cnnm.py CLI options
```
--soundonly #no display, music only
--nomenu #game start with default settings(settings.toml)
--random, -r [on|off]
--mirror, -m [on|off]
--easy, -e [on|off]
--hard, -h [on|off]
--auto, -a [on|off]
--autoscratch, -s [on|off]
--solid [on|off]
--mode=4k #force game mode, alias:--mode-hint 
--mode=5k
--mode=6k
--mode=7k
--mode=9k
--mode=10k
--mode=14k
--mini #default display 
--tiny #extreme tiny display
--none # alias --soundonly
--help
--show-result [on|off]
--stats [on|off]
--mw # Mixwaver Mode
--scan # alias --mw
--hispeed value, --hs value (value:0.0-100.0 float)
```
## Notes & Caveats
- The UI is terminal‑only; no graphical interface.
- Only a subset of BMS commands are parsed. BMP, BGA and other visual commands are skipped.
- detect modifier keys (Shift / Ctrl / Alt) with `pynput`
- Long note release detection (`onrelease`) is unavailable on Wayland environments, so that functionality is omitted.

## SOLID GAUGE
- init:60%, clear:80%, but more resistant to both increasing and decreasing.
   - Both rates are 1/3 at 70%, keeping the same balance as the normal gauge.
- While the HARD gauge reduces the rate of decrease as it nears 0%, the SOLID gauge reduces the rate of increase as it nears 100%.
- Increase Rate: {0%: 2/3, 50%: 1/2, 70%: 1/3, 80%: 1/4, 90%: 1/8, 95%: 1/16, 99%: 1/75} of
normal gauge.
   - more HARD(x0.1-x0.2) when HARD combined, and "init:60%".
- Decrease Rate: Same as HARD gauge when combined; otherwise, 1/3 of normal gauge(poor:-2%, and less(half) with EASY).

## Configuration (`settings.toml`)
- scratch.side - `"left"` or `"right"`
- keys - map each lane and scratches to your preferred keys (default: `z s x d …`).
- Hispeed change button default actions have been switched to `keyup`/`keydown` for better responsiveness, and can be customized via the `settings.toml`.
- play_options - toggle auto‑play, mirror, random, easy mode, etc.
- judgement - customize judgement line position and timing offset
- If audio crackles or stutters, try a lower sample rate and nchannels = 1 (monaural) in the `audio` section.
   - also, check numpy installed.
- Default encodings can be set to shift-jis(cp932), euc-kr(cp949), utf-8
- filter_duplicate_01 - enable/disable duplicate removal on 01ch(BGM) (true/false). Change this if BGM sounds overlap/corrupted or conversely disappear on certain BMS charts.

## License
- GPLv3

## Acknowledgements
- Thanks deeply to the original [shinonome](https://github.com/kuroclef/shinonome) author.
- Although this is a completely different project, it borrows the core concept, hence the "-mini" suffix.

## this program doesn't support:
- movie or image (BMP, BGA)
- hidden/sudden, S-RAN/H-RAN/R-RAN, FLIP(DP), etc
- score/file output
- IR or network connection, downloader
- ZZ mine, invisible notes, FREEZONE
- specialized way of notes flow (acceleration, deceleration, reverse, unstable speed, etc)
   - negative(minus) BPM and negative SCROLL are partially supported, though not fully tested.
   - negative BPM behavior differs from other players.
- minus value STOP
- midi
- mp3 playback is supported, but may cause audio delay (not recommended), same as other players.
- preview
- bmm, 774, n2s, gda, sm, osu and other formats
   - double scratch or foot pedal with each 16-17ch
- #LNMODE x, #MGQ
  - cannot support Full long‑note (LN,CN,HCN) because of wayland "onrelease" behavior.
- musicbox (old bms)
- #WAVxx as absolute path or parent directory
- #STP, #SPEED, #EXT, #SWITCH, %URL, %mail, #EXBPM, #BASEBPM, etc
- 18keys, 24keys, 48keys, etc
- bms that has 1000+ measures, bms charts that take more than a day to play
- half, skins
   - 5keys "half" against 7keys "separate". use "tiny" display option instead.
- show SLOW/FAST
- "white/green number"
- constant/max/min hispeed
- FREQ,PITCH,SPEED,etc
   - support playback speed at v1.94. (0.5× speed & -1 octave)
- Folder division, random selection, course play, rank course

## to be continued...
- Verify bms support that resources (wav, bmp) are divided into subfolders
- Verify BPM alignment when using bmson (ensure no "-1" bpm offset).
   - especially, wav/mp3 over 1min (bmson)
   - Verify as improved at ver1.79
- Check that bmson charts do not produce silent notes. (about bmson that doesnot cut WAVs.)
- Check MixWaver Mode, notes at the edge of pane
- do more tests, do more bms.

## changelog
- ver1.50 basic bms command to play (bpm change, score length change, stop, longnote(type1,2,lnobj) or so)
- 1.53a #BASE (36, 62)
- 1.53a do not playback many-time with single #WAVxx definition
   - "polyphony" section @ bmson
- 1.53b pynput use or nouse flag by setting
- 1.56 flac support
- 1.57c numpy for less cpu usage
- 1.58 default encoding settings (shift-jis, euc-kr, utf-8)
- 1.59e++ #SCROLL
- 1.60 mine notes
- 1.60 #RANDOM - #IF
- 1.61c 5keys/10keys
- 1.62 9keys(pms), fix #RANDOM
- 1.63 4keys/6keys
- 1.64 cli options
- 1.65 add playlists (bmsfd.py), fix 4keys/6keys ch
- 1.66 rename main.py->cnnm.py, fix playlists with bmson, fix 4keys/6keys mirror/random
- 1.67 bmson measure line
- 1.68 curses error handling, --tiny display option, remove deprecated typing(python 3.9+)
- 1.69 improve --soundonly handling at exit (Ctrl+C(force exit) to Enter key), and improve windows support
- 1.70 improve --tiny window(key press) and handling at result(gameover)
- 1.71 result window, result stdout, gauge increment at autoplay, other error handlings
- 1.72 debug short longnote behavior
- 1.73 debug failed with enough gauge
- 1.74 experimental MixWaver Mode
- 1.75 verify channel mappings for forced --mode
- 1.76 refactor options, enter to exit at result window
- 1.77 external viewer via bmsfd.py, debug reading #total
- 1.78 advanced menu(F7), split and move modules to each dir
- 1.79 improve audio play with wav over 1 min, add "note_display_offset_ms" to settings.toml for huge audio buffer environment.
- 1.80 improve MixWaver Mode
- 1.81 improve MixWaver Mode with gimmick bms (behavior changes if bpm>basebpm*100 or bpm>10000), improved usability of bmsfd.py(pgdn/pgup/home/end)
- 1.81e debug soundonly mode
- 1.81f debug MixWaver Mode (notes were not visible at the edge of pane)
- 1.82 minus BPM, --hispeed cmdline option
- 1.83 add tips
- 1.84 misc (gauge inc to be 1/2 at autoscratch, improve fadeout, do not stdout_stats() at auto option.)
- 1.85 duplicate removal on 01ch(BGM) setting, debug MixWaver Mode (also removal duplicated notes at the edge of pane and possible duplicated notes at LN-end-head)and some refactoring
- 1.86 security update & refactor
- 1.87 Empty hit POOR (optional; default:off)
- 1.88 bmson support for non-extension(file) audio source definition, fixed mode-hint support, security update
- 1.89 security update (check filesize and detect text/binary), limitation settings for max memory usage
- 1.90 security update (check audio duration, Nan/inf value)
- 1.91 debug MixWaver Mode(#SCROLL)
- 1.92 remove dependency of bmsfd.py, revise README
- 1.93 security update (check symlink, Nan/inf value), refactoring
- 1.94 add playback speed settings
