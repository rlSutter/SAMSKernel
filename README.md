# SAMS Kernel

A small resident kernel for TI-99/4A programs in TMS9900 assembly, for a console with an **F18A** (or PICO9918) video card and a
**SAMS** memory card, delivered as a cartridge image (FinalGROM 99 "8" format; js99er and Classic99 load it too). It is Press 2.0's
kernel, itself descended from The Lantern Coast's, with everything specific to a word processor taken out.

What you write is a *module*: up to 8K of code that the kernel calls once a frame with the key that was typed. The kernel gives you an 80 x 30 text
screen with colour per cell, a decoded keyboard, every F18A display mode (`VMODE`), optional sprite motion, a music player, a workbench that builds programs on the TI itself, SAMS paging and a page pool, modules that switch and call each other, and disk files (a disk controller, a TIPI or both), plus a loader
that checks the machine, a clean power-up state and a clean exit.

On disk a program is either a whole **disk program** (the kernel and its banks: docs/DISKSTART.md) or just a **module program** for a cartridge that already holds the kernel (134 bytes plus the module: docs/MODPROG.md).

## Two ways to work

**[PC]** On a PC (Python 3 and [xdt99](https://github.com/endlos99/xdt99): put it beside this directory, or set `XAS99` to `xas99.py`):

```
python3 tools/newapp.py myapp --name "MY APP"      a working one-module program
python3 tools/skbuild.py myapp                     build/myapp/myapp8.bin
python3 tools/sim9900.py build/myapp/myapp8.bin --keys "<ALPHA>hello" --frames 200
```

**[TI]** On the TI itself: put `images/workbench8.bin` in the cartridge slot (a FinalGROM 99, or js99er with F18A and SAMS on) and `images/workbench.dsk` in DSK1, then press **N**, type `DSK1.HELLO/A99`, **ENTER**,
**E** to edit, **A** to assemble, **R** to run. Make your own program with **N** `DSK1.MINE/A99` ENTER, **E**, type, **CTRL A**, **R**. No PC is needed once the cartridge and disk exist.

**[PC or TI]** The assembly source and every kernel call are the same on both routes. Documents mark what belongs to one route only:

| Mark | Where | What you use |
| --- | --- | --- |
| **[PC]** | on a PC with Python 3 and [xdt99](https://github.com/endlos99/xdt99) | any editor; `skbuild.py` builds a cartridge image; the simulator, js99er or a real TI runs it; `skdisk.py`, `skmusic.py` and the tests help |
| **[TI]** | on the TI-99/4A itself (or js99er playing one), with the workbench cartridge and its disk | the workbench's editor, assembler and launcher: nothing else |
| **[PC or TI]** | either | the same either way: the assembly source and every kernel call |


| | **[PC]** | **[TI]** |
| --- | --- | --- |
| Modules | as many as you like | one (up to 4,096 bytes, at `>C000`) |
| Data pages, compiled music, own font | yes | no |
| Output | a cartridge image | runs inside the workbench |
| Test | the simulator and key scripts | run it and look |

The full comparison is in [docs/PROGRAMMERS-GUIDE.md](docs/PROGRAMMERS-GUIDE.md) part 0.

## Read

| | |
| --- | --- |
| [docs/PROGRAMMERS-GUIDE.md](docs/PROGRAMMERS-GUIDE.md) ([PDF](docs/PROGRAMMERS-GUIDE.pdf)) | **start here**: write an application. The PDF is built by `tools/guide_pdf.py` (pandoc, wkhtmltopdf, pypdf, reportlab) |
| [docs/ROUTINES.md](docs/ROUTINES.md) | every kernel routine: inputs, outputs, registers used (generated from the source) |
| [docs/TMS9918A.md](docs/TMS9918A.md) | a kernel for the stock TMS9918A (`"video": "tms9918a"`), for development without an F18A: Text 40, Graphics I and II, Multicolor, the chip's colors (`ROLCLR`), what an F18A call does there, and `--dual` (one cartridge that asks the chip: the cost of a check at start) |
| [docs/V9938.md](docs/V9938.md) | a kernel for the Yamaha V9938 instead of the F18A (`"video": "v9938"`: the EVPC card, the Mechatronic 80-column card): its ports, the rules (R#14, R#15), Graphic 4, the command engine, the simulator's model |
| [docs/VIDEO-MODES.md](docs/VIDEO-MODES.md) | every F18A display mode `VMODE` sets, with pictures: Text 80/40, Graphics I/II, Multicolor, enhanced colour, sprites, tile layer 2, the bitmap layer |
| [docs/WORKBENCH-MANUAL.md](docs/WORKBENCH-MANUAL.md) ([PDF](docs/WORKBENCH-MANUAL.pdf)) | **the workbench user manual**: starting it, the editor's keys, the assembler's syntax and errors, tutorials, troubleshooting |
| [docs/WORKBENCH.md](docs/WORKBENCH.md) | the workbench: an editor, a native assembler and a launcher that run on the TI itself: how it is built and what it costs |
| [docs/RATIONALE.md](docs/RATIONALE.md) ([PDF](docs/RATIONALE.pdf)) | **why the kernel is the way it is**: the problem, the lineage, the design decisions and their alternatives, the use cases |
| [docs/MUSIC.md](docs/MUSIC.md) | music and sound: the player, the compiler (MIDI or a text score to songs), the song format |
| [docs/HARDWARE-CHECKLIST.md](docs/HARDWARE-CHECKLIST.md) | **what has and has not been run on real hardware**, and how to try each thing on a real TI (or js99er): the list to work through next |
| [docs/DEVELOPING-ON-A-TI.md](docs/DEVELOPING-ON-A-TI.md) | working with a real TI: the first-run ladder, refusal messages, debugging, editing on the TI, and what is not possible yet |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | how the kernel works inside; memory maps |
| [docs/HARDWARE.md](docs/HARDWARE.md) | the machine's facts the kernel relies on; the key-code table |
| [docs/GLYPHS.md](docs/GLYPHS.md) | the 256-glyph set |
| [docs/RESIDENT.md](docs/RESIDENT.md) | code every module can call: resident code in the kernel's pages (`app.json` `"resident"`), the options it was chosen over, its budget |
| [docs/CONVENTIONS.md](docs/CONVENTIONS.md) | the rules the code follows |
| [docs/FROM-PRESS.md](docs/FROM-PRESS.md) | what came from Press, what did not, what rebasing Press would take |
| [docs/DISKSTART.md](docs/DISKSTART.md) | starting the kernel from a disk (Editor/Assembler option 5) instead of a cartridge, and `PRUN` |
| [docs/MODPROG.md](docs/MODPROG.md) | module programs: one module on a disk, run by a cartridge that already holds the kernel |
| [docs/OBJ2EA5.md](docs/OBJ2EA5.md) | `tools/obj2ea5.py`: Editor/Assembler object files linked into an option 5 image |
| [docs/ROADMAP.md](docs/ROADMAP.md) | what is decided, done and open |
| [docs/TXA-proposal-assessment.md](docs/TXA-proposal-assessment.md), [docs/TIthon-proposal-assessment.md](docs/TIthon-proposal-assessment.md) | the kernel measured against TXA's and TIthon's proposals (dated: the numbers are those of the day) |

Files that other documents name "with the outputs" or "a release output" (`RELEASE-NOTES.md`, `KERNEL-SPEC-REVIEW.md`, `FPGA-SAMS-NOTES.md`, `JS99ER-MYARC-BUG.md`) are written beside each release's archive and are not in the source tree.

## The sources on a TI disk

`python3 tools/mksources.py sources.dsk` makes a 360K disk (`SOURCES`) of the kernel's sources, `lib/` (all but `bitmap.a99`, `inflate.a99`, `tipimsg.a99`, `tipimouse.a99`, `sermouse.a99`, `pio.a99`, `plaything.a99`, `picture.a99` and `spmpix.a99`, which do not fit) and the kernel's sources except the V9938 build's three files, the generated font and key table
and two example programs, to read and edit on the TI; seven file names are shortened to fit a TI disk (its `SRCNOTES` file lists them).
The kernel cannot be assembled on the TI from it yet.

## Optional includes (`lib/`)

Code that is not worth the kernel's last kilobyte but that many programs want: `COPY` it into your module (the build finds
`lib/`; on the TI put the file on the program's disk).

| | |
| --- | --- |
| `lib/linein.a99` | `LINEIN`: edit a line of up to 159 characters on the screen (insert and overtype, the function keys, a scrolling field, a history in a pool page); about 900 bytes; example `examples/workbench/programs/ask.a99` |
| `lib/fixed.a99` | 8.8 fixed-point arithmetic: multiply, divide, sine, cosine, polar to velocity, arctangent, square roots; about 400 bytes; example `examples/aim` |
| `lib/float.a99` | `FPCALL`: call the console ROM's floating-point routines by their XML code |
| `lib/picture.a99` | pictures on the F18A's bitmap layer, from records `tools/skpic.py` makes from a PNG or a TI Artist picture |
| `lib/tipimsg.a99` | `TPFIND`, `TPSEND`, `TPRECV`: messages to and from the TIPI's Raspberry Pi, or a PicoPEB's Pico, with a limit on each wait and on what is kept (the exchange of the TIPI's own DSR, done here so that a Pi that is not answering gives an error, not a hang; on a PicoPEB, its ROM's message buffer); about 650 bytes; **written from the TIPI's DSR source (Unlicense) and a disassembly of the PicoPEB's DSR ROM, and tried only against models of them, not on either** |
| `lib/plaything.a99` | `PTFIND`, `PTSEND`, `PTRECV`: bytes to and from a PicoPEB's serial port or WiFi through its PlayThing card, with a time limit on each byte (the PicoPEB has no RS232 port); about 150 bytes; **experimental: written from the HDX DSR's source and tried only against a model of it, not on a PicoPEB** |
| `lib/tipimouse.a99` | `TMINIT`, `TMSETL`, `TMPOLL`: the TIPI's mouse (finds the card, lets it settle after start-up, polls it, keeps a clamped pointer and the buttons: 1 left, 2 right, 4 middle; an optional 2/3 scale of the movements, as the TIPI author's programs use); needs `lib/tipimsg.a99`, through which it talks to a card with the hardware build of its ROM or a PicoPEB, with a time limit; about 580 bytes; **written from the TIPI's published description, its DSR source and its author's programs, and tried only against models of them, not on a TIPI** |
| `lib/sermouse.a99` | `SMINIT`, `SMPOLL`, `SMWAIT`, `SMOFF`: a serial mouse (the Microsoft protocol) on a TI RS232 card or a nanoPEB (finds it on a port, takes its bytes as they come, keeps a clamped pointer and the buttons, optionally at half speed); about 540 bytes; **F18PAINT's serial mouse code made a library, tried only against its model of the TMS9902, not on a card** |
| `lib/pio.a99` | `PPINIT`, `PPOUT`, `PPIN`, `PPSTAT`, `PPCTL`: the parallel port by its CRU bits and data port (the TI RS232/PIO card's handshake, a second card, the enhanced printer lines); about 440 bytes; **written from a register map and the card's own DSR and tried only against a model of them, not on a card** |
| `lib/bitmap.a99` | `BMINIT`, `BMPLOT`, `BMLINE`, `BMRECT` and friends: pixels, lines and filled rectangles on the F18A's bitmap layer (both formats, clipped); about 870 bytes |
| `lib/inflate.a99` | `INFLATE`: unpack raw DEFLATE data (zip, gzip, PNG, zlib) memory to memory; about 1,330 bytes |
| `lib/scroll.a99` | a scrolling tile map on the F18A's second tile layer; about 1,000 bytes; example `examples/scroll` |
| `lib/spmpix.a99` | `SPMPIX`: do two sprites touch, pixel for pixel; about 330 bytes; needs `"motion": true`; example `examples/aim` |

## Examples

| | |
| --- | --- |
| `examples/hello` | one module, 194 bytes: prints, echoes keys, quits |
| `examples/editor` | a text editor as a program of its own: a 1,500-byte front module (a file-name prompt with `LINEIN`) in front of the workbench's editor module, reused unchanged |
| `examples/diag` | two modules: a key/glyph/colour diagnostic, and a self-test of the kernel's services (CTRL T). Run it first on new hardware |
| `examples/modes` | one module, fifteen screens: every display mode and option (keys `1-9 0 A-E`); the pixel tests render them |
| `examples/workbench` | the workbench: edit, assemble and run programs on the TI (an editor, a native assembler checked against xas99, a launcher) |
| `examples/joystick` | both joysticks: states, fire presses, and a switch that makes a joystick type arrow keys |
| `examples/music` | a music player: two songs from SAMS pages, pause, stop, tone effects, music stepping through a long loop |
| `examples/reversi` | a whole program in one module (3,392 bytes): Reversi against the computer, with hints, two levels, joystick and keyboard, save and open. Builds on a PC and assembles on the TI (it is on the workbench disk); checked against a Python model of the rules |
| `examples/aim` | a turret that aims at a drifting ring: `lib/fixed.a99`, `lib/spmpix.a99` and sprite motion |
| `examples/motion` | eight balls bouncing off the walls and each other: sprite motion with `SPMBOX`, `SPMHIT` and `SPMSWP` |
| `examples/scroll` | a 112 x 56 tile world scrolled on the F18A's second layer, (`mkmap.py` makes the map and the tiles) |
| `examples/modprog` | a module program (`guest.a99`): a frame counter and echoed keys, built with `skmodprog.py` for the workbench cartridge (docs/MODPROG.md) |
| `examples/obj2ea5` | two object-file modules linked into one option 5 image with `obj2ea5.py` (docs/OBJ2EA5.md) |
| `examples/browser` | two modules: a DSK1 catalog browser and a text-file viewer (GOMOD with an argument, the file service, the page pool, slot B paging) |

## Tests

```
python3 tests/test_kernel.py                  every group (about two hours with the ROMs; the longest are nativemods and modes)
python3 tests/test_kernel.py common modules    only the groups you name
TI_CONSOLE_ROM=/path/to/console-rom TIFDC_ROM=/path/to/disk-controller-rom python3 tests/test_kernel.py rom realdsr
```

The 82 groups: sources, dbg, sams16, tipi, hfdccru, linein, resident, poolmax, trim, textonly, fastmap, fileprog, poolscan, slotd, common, cycles, ea5, diskboot, prun, arcode, txm, exprcheck, sfx, pic, ea5run, modprog, motion, float, fixed, pixel, bitmap, inflate, tipimouse, pio, scroll, sktiles, progress, obj2ea5, gpuws, js99er, jsgeneric, fplayout, framehook, brkflag, editorapp, sourcesdisk, jumpcheck, fileapi, dsdd, dsddworkbench, editorpages, reversi, reversiti, joystick, files2, native, nativemods, nativedisk, tiprograms, workbench, workbenchfull, boot, refusal, sams4m, ram, keys, quit, modules, files, browser, modes, modesquit, music, rom, realdsr, v9938, powerup, vshow, sermouse, tipimsg, plaything, clock.

The tests run the examples in `tools/sim9900.py`, a headless TMS9900 + F18A + SAMS + keyboard + stand-in disk simulator. With `TI_CONSOLE_ROM` set to your
own copy of the 8K console ROM (a raw dump, or an EA5 image), it runs TI's real interrupt routine; with `TIFDC_ROM` set to the 8K disk controller ROM (the two 4K EPROM images joined, low half first) the file service and the
disk browser run against TI's own DSR on a WD1771 and a disk image (`tools/tifdc.py`). The console and disk controller ROMs are TI's: they are not, and must not be, part of this repository. The ROMs that are here (`roms/`, see `roms/README.md`) are the CF7+ DSR (no test uses it yet) and the CorComp and Myarc controller cards' ROMs, added at the project owner's request; the CorComp and Myarc DDCC-1 ROMs are used by the tests (double-density disks, `tools/ccfdc.py`, `tools/myfdc.py`); the Myarc HFDC's too (its floppy side only: `tools/hfdc.py`). Their licence is not the project's: see `roms/README.md`.

## Status

Version 1.47.0. All test groups pass in the simulator, including with TI's real console interrupt routine and TI's real disk controller DSR (both from your own
ROM images). **It has not been run on a real TI-99/4A.** The parts it shares with Press and The Lantern Coast have (paging, the keyboard, the F18A text screen, files through the disk controller); everything
else is new since: the module system, the page pool, every other F18A mode, the music player, joysticks, several open files, cards above 1M, the workbench. js99er with a 16M SAMS has run the kernel (it found the QUIT bug fixed in 1.3.1). Run `examples/diag` and press
CTRL T on the first real machine, then work through [docs/HARDWARE-CHECKLIST.md](docs/HARDWARE-CHECKLIST.md), whose first table records what the owner has reported so far (mostly from js99er).

MIT License, (c) 2026 Rebecca Sutter. Code from the owner's other projects (TXA, Press) that is taken into this tree is MIT too, and each such file says so. `lib/inflate.a99` follows the algorithm of `puff.c` from zlib's `contrib/` (Mark Adler, zlib licence), ported to the TMS9900.
