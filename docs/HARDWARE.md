# SAMS Kernel: hardware notes

Reference for both routes: the machine's facts are the same whether a program is built on a **[PC]** or assembled on the **[TI]**. The simulator and the model of the sound chip are **[PC]** tools.

What the kernel does with each piece of hardware, and why. The F18A facts were taken from
js99er's source (`src/app/emulator/classes/f18a.ts`, the reference emulator) and the keyboard
facts from its `cru.ts` and `key-mapper.ts`; the code in this kernel is the code that ran The
Lantern Coast and Press on real machines, but **the kernel as packaged here has been run only
in the simulator** (with and without TI's real console interrupt routine). Treat the first run on a
real machine as a test: run `examples/diag` and press CTRL T.

A build for the stock TMS9918A (`docs/TMS9918A.md`) has no F18A check at all: the loader asks the video chip nothing, and a `--dual` cartridge takes the 9918A's kernel when no F18A answers instead of refusing.

## Boot: the loader's four checks

The loader (cartridge bank 0, `loader.a99`) runs these before it loads anything:

1. **SAMS present and its size.** `AMSINI` writes the identity map (writes only, so it is harmless with no card), then
   `AMSSIZ` writes a marker to page `>10`, then a different value to page `>10` + 1, + 2, + 4 ... + 2048; the
   first write that lands on page `>10`'s marker shows how many page bits the card decodes. If it already lands at +1
   the two pages are one memory and **there is no mapper** (0 pages). With no alias at +2048 the card has 4,096 pages
   (16M). The count is 2, 4 ... 4,096 (1,024 is the 4M board, 2,048 the PicoPEB's 8M). **No register is ever read
   back** (see "The SAMS register" below); until 1.36.x `AMSDET` did that, and would have refused a good card. The
   probe comes *before* any full test because writing every page of a too-small card would go through an alias
   into the kernel's own pages. The count must be at least `min_pages`.
2. **(the same step)**
3. **Page test.** `AMSTST` writes a page-specific word to the first and last word of every page from
   `>10` to the top, then checks them. A failure names the page. (Pages below `>10` are slot A, the
   kernel's and slot B/C's defaults, and the free pages `>04-09`; they are not tested.)
4. **F18A.** The lock-safe `F18UNL` (an unlock sequence sent to an *unlocked* F18A locks it: so
   first ask by reading status register 1), then `F18DET` (status register 1 reads `111xxxxx`). A
   PICO9918 (ID `>E8`) is accepted as F18A-compatible and flagged in `VDPPIC`. The firmware version
   is read from status register 14 (a PICO9918 gives `>1A`, the F18A version it stands in for).
   **At quit** `F18OFF` locks the chip again: one write to VR57 on an F18A; on a PICO9918, which
   takes any `>1C` write to VR57 as a step of the unlock sequence and is only locked by a reset,
   `VR50 = >C0` (registers reset, its configured palette back), since 1.46.1. Read from its source
   (vrEmuTms9918 `a3bdf73`, as pinned by pico9918 `7eddc42`); not tried on one.

A failed check shows a refusal screen in 40-column text with the console's own font (copied from
GROM) and leaves the console interrupt routine's QUIT working, so FCTN = returns to the title. The
refusal code is a leaf that needs no expansion RAM, because with no memory card there may be none.

Then slot A and the kernel's scratchpad variables are cleared (real RAM powers up random), the
banks are copied into SAMS and the kernel starts.

## The SAMS register (from the 4M board's schematic)

Source: the Tekumel Software schematic `TI-99/4A 1024K/4096K SAMS MEMORY-R5` (TEK-024, A3 page 1), read for 1.37.0; the board
is the same for 1M (two 512K chips, links W1 and W2 at 2-3) and 4M (two 2048K chips, 1-2).

- **CRU >1E00** (a 74LS688 compares the address, a 74LS259 holds the bits): **bit 0** shows the registers at `>4000->401F`,
  **bit 1** turns mapping on. Both clear on a hardware RESET, **not on QUIT** (a software reset: it never asserts RESET), so
  the kernel's exit clears them (`SBZ 1`, `SBZ 0`) before the console's reset. The register values are not cleared by anything.
- **Register n** (window n, `>n000`) is at `>4000 + 2n`, and is written as a **word**. The 74LS612 takes its **low 8 page bits
  from the byte on the bus** at each write cycle and its **upper bits from a 74LS373 latch** that follows every odd-address write
  on the expansion bus and holds through the next cycle. The console does a word as **the odd byte first, then the even**
  (TI's specification), so after `MOV R,@>40nn` the register is: **bits 0-7 = the even byte (the word's high byte), bits 8-9 =
  the low two bits of the odd byte (the word's low byte)**, 16M designs wiring four latch bits (8-11). The kernel writes
  `SWPB page`: the page's low byte high, its upper bits low. A page of 1M or less leaves the odd byte 0.
- So **a register written as a byte alone is undefined** on such a card (its upper bits are whatever the last odd write
  anywhere on the bus left), and **a page written in both bytes** (`SLA R,8` + `SOC`, as TXA's pager did) is page
  `n + 256 x (n AND 3)` on a 4M card (and `n + 256 x (n AND 15)` on a 16M one). The kernel does neither: the simulator's card
  model (`ams_latch_model`, group `sams4m`) records any register write that is not the odd byte then the even byte of a word.
- **Size**: the register is 10 bits on the 4M board (bits 10 and above are ignored: page 1024 is page 0), 8 on the 1M, 11 on the
  PicoPEB's 8M, 12 on a 16M design (Classic99's model).
- **Readback**: only the eight even-byte bits (page bits 0-7) read back on the Tekumel board; the upper bits come from the
  latch and cannot be read (the owner's proposal, Addendum R7, citing MAME's `samsmem.cpp`; I had written that a register
  could not be read at all, which was too strong), and the proposal says real cards in general "do not reliably allow"
  readback. The kernel never reads a register back (since 1.37.0; before, `AMSDET` compared the even byte, which the Tekumel
  board would have answered: the change is a robustness gain on cards that answer less, not a fix of that board).

**Confirmed by the owner's revised proposal (Addendum R7, 10 November 2026)**: the register layout above (page >123 is the word >2301), that mapping off is an identity map, and that the odd byte is written first and latched. The full list of what the kernel requires of a machine, with the proposal's open points, is in `KERNEL-SPEC-REVIEW.md` (a release output: it is written beside each release's archive and is not in the source tree).

## What was concluded from it (1.37.0)

The register layout and the word write were already right (checked against the schematic). Changed: the loader no longer
detects the card by reading a register back, and `AMSSIZ` begins at a distance of 1 page and says 0 for no mapper. Not
verified against hardware: that the pass-through mode (mapping off) shows page n in window n on every board (the kernel's
identity map relies on it), and the latch's polarity (read from the drawing's symbols; consistent with js99er's model and with
the kernel, which Press and The Lantern Coast ran on real SAMS cards of 1M or less).

## Video: the F18A's modes

The boot mode is Text 80 at 30 rows with an attribute per position; `VMODE` sets any other (VIDEO-MODES.md is the reference, with pictures of each). The registers of the boot mode:

| Register | Value | Meaning |
| --- | --- | --- |
| VR0 | `>04` | M4: Text 80 (with VR1's M1) |
| VR1 | `>F0` | 16K, display on, interrupts on, M1 |
| VR2 | `>00` | name table at `>0000` (unlocked F18A: (VR2 AND `>0F`) x `>400`) |
| VR3 | `>28` | position-attribute table at `>0A00` (VR3 x `>40`) |
| VR4 | `>03` | pattern table at `>1800` ((VR4 AND 7) x `>800`) |
| VR5 | `>28` | sprite attribute table at `>1400` (VR5 x `>80`) |
| VR6 | `>06` | sprite patterns at `>3000` ((VR6 AND 7) x `>800`) |
| VR7 | `>21` | text colours (role 2 on role 1) and the backdrop (role 1) |
| VR29 | `>80` | extra pattern planes `>800` apart for tiles, `>200` apart for sprites |
| VR49 | `>40` | 30 rows; no enhanced colour |
| VR50 | `>02` | attributes per position |
| VR51 | `>00` | stop sprite 0: no sprites. With 30 rows the F18A ignores the `>D0` sprite-list terminator, and an unlocked F18A draws sprites in text modes, so they are stopped this way |

Each cell's attribute byte names the foreground (high nibble) and background (low nibble) palette
entry. Entry 0 draws nothing (the backdrop shows); the border is 16 pixels each side in Text 80, 8 in Text 40, drawn in the backdrop colour.

**The modes, as the registers select them** (js99er's F18A emulation, from the F18A documentation):

| Mode | VR0 | VR1 bits | Notes |
| --- | --- | --- | --- |
| Graphics I | `>00` | M1 = M2 = 0 | |
| Text 40 | `>00` | M1 (`>10`) | |
| Text 80 | `>04` | M1 | VR0 bit 2 |
| Multicolor | `>00` | M2 (`>08`) | |
| Graphics II (bitmap) | `>02` | M1 = M2 = 0 | VR0 bit 1 (M3); VR3 bit 7 / VR4 bit 2 pick the tables, their low bits mask the thirds |

Enhanced colour for tiles is VR49 bits 5-4, for sprites bits 1-0; VR50 bit 1 puts the attribute table per position; VR49 bit 6 is 30 rows, bit 7 tile layer 2, bit 2 sprite linking, bit 3 real sprite Y.
The F18A accepts registers 8-63 only when unlocked (below); a locked F18A masks writes above 7 when Text 80 is off.

**Quit** (`F18OFF`, then `BLWP @>0000`): every register `VMODE` and `VREG` can change goes back to its power-up value (VR10, VR11, VR19, VR24-VR31 to 0, VR48 to 1, VR49 and VR50 to 0, VR51 to 32), VR15 to 0, palette entries 0-15 to the standard
colours, SAMS mapping off. The console's reset sets only VR0-VR7, so without this the TI title screen comes up wrong.

**Unlocking.** The F18A stays unlocked through a console reset, and any write to VR57 while it is
unlocked locks it again. On a stock 9918A the unlock write lands on VR1 and blanks the screen; the
kernel never gets that far because the loader has refused a machine without an F18A.

**Palette.** 64 entries of 12 bits (`>0RGB`), written through VR47 (`>C0` + index: palette data mode
with auto-increment, two data-port writes per entry). The kernel loads 0-15 (the colour scheme); VR24 and the attribute
bytes select which entries each layer uses.

**DMA and the GPU.** The GPU program uses **no register**: an F18A's GPU workspace is at address 0, so its registers would be VRAM `>0000-001F` (a PICO9918's is `>FFFE`, not aliased), and the first version, which used R0 and R1, overwrote the name table's first four cells at every scroll (fixed in 1.38.1; the simulator's GPU workspace is now at 0). `VSHIFT` writes an 8-byte mailbox to VRAM `>0960`, points the GPU at its program at
`>0970` (VR54/55), and waits on status register 2 bit 7. The kernel tests the DMA engine once at boot
(`DMATST`: copy 80 bytes, read them back) and sets `NODMA` if the copy did not arrive.

## Colour roles and schemes

See the programmer's guide, part 5. A scheme is 16 palette words; the five built in follow TI-Writer's
Screen Color order. Changing scheme rewrites 16 palette entries and nothing on the screen.

## Glyphs

256 patterns of 6 x 8 (Text 80 shows bits 7-2 of each byte): UI glyphs 0-31, ASCII 32-126, the Latin-1
marker 127, underlined ASCII 128-222 (code + 96), more UI 223-255. [GLYPHS.md](GLYPHS.md) has the chart.

## The keyboard

The matrix: columns on the 9901's outputs 18-20, rows on inputs 3-10; row r is bit r of a column's
byte (a 0 bit is a key down).

| Column | Row 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | = | SPACE | ENTER | | FCTN | SHIFT | CTRL | |
| 1 | . | L | O | 9 | 2 | S | W | X |
| 2 | , | K | I | 8 | 3 | D | E | C |
| 3 | M | J | U | 7 | 4 | F | R | V |
| 4 | N | H | Y | 6 | 5 | G | T | B |
| 5 | / | ; | P | 0 | 1 | A | Q | Z |

**ALPHA LOCK** is read on input 7 while output 21 is low. Input 7 is also FCTN's row line, so the scanner
keeps output 21 high while scanning, reads ALPHA LOCK with column 0 selected, and ignores the reading
while FCTN is held (keeping the last state).

**Codes.** FCTN takes precedence over CTRL over SHIFT. The four chord tables (generated by
`tools/keytab.py`; blank = no code):

| Key | Col | Row | plain | SHIFT | FCTN | CTRL |
| --- | --- | --- | --- | --- | --- | --- |
| = | 0 | 0 | `3D` | `2B` | `FD` | `BD` |
| SPACE | 0 | 1 | `20` | `20` | `E0` | `A0` |
| ENTER | 0 | 2 | `0D` | `0D` | `0D` | `8D` |
| . | 1 | 0 | `2E` | `3E` | `EE` | `AE` |
| L | 1 | 1 | `6C` | `4C` | `CC` | `8C` |
| O | 1 | 2 | `6F` | `4F` | `27` | `8F` |
| 9 | 1 | 3 | `39` | `28` | `F9` | `B9` |
| 2 | 1 | 4 | `32` | `40` | `F2` | `B2` |
| S | 1 | 5 | `73` | `53` | `D3` | `93` |
| W | 1 | 6 | `77` | `57` | `7E` | `97` |
| X | 1 | 7 | `78` | `58` | `D8` | `98` |
| , | 2 | 0 | `2C` | `3C` | `EC` | `AC` |
| K | 2 | 1 | `6B` | `4B` | `CB` | `8B` |
| I | 2 | 2 | `69` | `49` | `3F` | `89` |
| 8 | 2 | 3 | `38` | `2A` | `F8` | `B8` |
| 3 | 2 | 4 | `33` | `23` | `F3` | `B3` |
| D | 2 | 5 | `64` | `44` | `C4` | `84` |
| E | 2 | 6 | `65` | `45` | `C5` | `85` |
| C | 2 | 7 | `63` | `43` | `60` | `83` |
| M | 3 | 0 | `6D` | `4D` | `CD` | `8D` |
| J | 3 | 1 | `6A` | `4A` | `CA` | `8A` |
| U | 3 | 2 | `75` | `55` | `5F` | `95` |
| 7 | 3 | 3 | `37` | `26` | `F7` | `B7` |
| 4 | 3 | 4 | `34` | `24` | `F4` | `B4` |
| F | 3 | 5 | `66` | `46` | `7B` | `86` |
| R | 3 | 6 | `72` | `52` | `5B` | `92` |
| V | 3 | 7 | `76` | `56` | `D6` | `96` |
| N | 4 | 0 | `6E` | `4E` | `CE` | `8E` |
| H | 4 | 1 | `68` | `48` | `C8` | `88` |
| Y | 4 | 2 | `79` | `59` | `D9` | `99` |
| 6 | 4 | 3 | `36` | `5E` | `F6` | `B6` |
| 5 | 4 | 4 | `35` | `25` | `F5` | `B5` |
| G | 4 | 5 | `67` | `47` | `7D` | `87` |
| T | 4 | 6 | `74` | `54` | `5D` | `94` |
| B | 4 | 7 | `62` | `42` | `C2` | `82` |
| / | 5 | 0 | `2F` | `2D` | `EF` | `AF` |
| ; | 5 | 1 | `3B` | `3A` | `FB` | `BB` |
| P | 5 | 2 | `70` | `50` | `22` | `90` |
| 0 | 5 | 3 | `30` | `29` | `F0` | `B0` |
| 1 | 5 | 4 | `31` | `21` | `F1` | `B1` |
| A | 5 | 5 | `61` | `41` | `7C` | `81` |
| Q | 5 | 6 | `71` | `51` | `D1` | `91` |
| Z | 5 | 7 | `7A` | `5A` | `5C` | `9A` |

**Repeat and buffer.** `KPOLL` runs once a frame. A new chord gives one code; held, it repeats from the
24th frame and then every 4. Codes go into a 64-entry ring buffer (63 usable): when it is full, new codes
are dropped. A key clears the console's screen-blank timer and rewrites VR1.

## The console's interrupt routine

Interrupts are allowed only inside `VSYNC`, long enough for the console routine (at `>0900`, workspace
`>83C0`) to run once. It reads the VDP status (clearing the frame flag), adds the byte at `>83FC` to the frame
counter at `>8379`, plays a sound list if one is running, and advances the screen-blank timer at `>83D6`,
blanking the screen when it wraps. `>83C2` = `>50` turns off its sprite motion and its QUIT handling.

**Found by running TI's real routine** (against a console ROM image in the simulator): the counter at `>8379`
advances by the *high byte of `>83FC`* (R14 of the GPL workspace), not by one. The console leaves that byte
non-zero, which is why programs written against a real console always worked, but nothing guarantees it
survives a DSR (which runs in that workspace). The kernel therefore sets it to 1 at start-up and again after
every DSR call. If you write your own DSR calls, do the same.

## Disk controllers in the simulator, and double-density disks

The kernel reaches a disk through whatever DSR answers the device name, so it works with any controller; the simulator (`tools/`) can run the file service against
the real DSR ROM of two cards, on a disk image in the V9T9 format (sectors in the order side 0 track 0 up to the last, then side 1 from the last track back down to 0;
the geometry is read from the volume information block, `tools/fdc.py`):

| Card | Disk | Model | ROM |
| --- | --- | --- | --- |
| TI disk controller | 90K, single density, one side (a 180K two-sided single-density disk also reads) | `tools/tifdc.py` (WD1771, inverted data bus) | TI's, **not** distributed: `TIFDC_ROM` |
| CorComp disk controller (v89) | 360K, double density, two sides (18 sectors a track, 1,440 sectors) | `tools/ccfdc.py` (WD177x, plain data bus, 16K ROM in two banks by CRU bit 11, 128 bytes of RAM at `>4000` in bank 1) | `roms/ccdcc_v89.u3`, `.u4` |
| Myarc DDCC-1 | 360K, double density, two sides | `tools/myfdc.py` (WD1770/72 at the odd addresses `>5F01-5F07`; two 4K ROM banks at `>4000`; 2K RAM at `>5000`; CRU latch and multiplexer; the chip answers 'record not found' for the wrong density, as the DSR's density search needs) | `roms/ddcc1.u3` |
| Myarc HFDC | 360K, double density, two sides (floppy side only; no hard disks, no formatting) | `tools/hfdc.py` (card: four 4K ROM pages, 32K RAM in 1K pages, CRU latch; chip: an HDC9234 at sector level, driven by a register file and DMA into the card's RAM; density from the clock-divider bits) | `roms/hfdc_dsr.u34` |

`python3 tools/skdisk.py out.dsk ... --geometry dsdd` writes a 360K disk (`sssd`, `dssd`, `ssdd`, `dsdd`). Tests: `fileapi` runs every routine on the TI card (90K) and the
CorComp card (360K) alike, and `dsdd` reads a file that lies on the second side, writes a new one there and checks the catalog's size, on the three double-density cards; `dsddworkbench` assembles on the TI from a 360K disk through each of them; `hfdccru` checks the CRU bit order the HFDC's paging uses. What the CorComp card's CRU bits
do (0 ROM, 1 motor strobe, 3 head load, 4-6 and 8 drive select, 7 side, 11 ROM bank; bit 9 reads 1 when the motor is stopped; bit 10 probably density, not used by the model)
was worked out from its ROM and the ROM then ran correctly; the card's own documentation was not available. **Not tried:** a real CorComp or Myarc card.
The simulated CPU gained the `X` instruction for this (the CorComp ROM uses it) and `B Rn` now branches to the register's own address (the Myarc DDCC-1's bank switch runs code in the registers).

**Catalog records differ between controllers.** A catalog opened with an explicit record length of 38 is refused (error 2) by the Myarc HFDC, which wants 0, and the HFDC writes up to 146 bytes per record where TI's controller writes 38: `FCATOP`, the disk browser and the workbench open with length 0 and give it 150 bytes or more. A missing file opened for input answers 2 on TI's controller and the CorComp, 7 on both Myarc cards.

## TIPI and other DSR cards

The kernel finds a device by name in the DSR header of every card (CRU `>1000` to `>1F00`), runs every card's power-up routine once, **except a TIPI's** (the VRAM buffers of a TI controller are made by its power-up, at the top of VRAM, below `>3FFF`; a TIPI at `>1000` or `>1200` has a power-up that only pulses the Pi's reset line, which the console did at start-up, so the kernel skips it: the real TIPI DSR, read in js99er's copy, shows this), and calls the device's routine through the PAB as the console's DSRLNK would.
What I rely on about a TIPI: it has the devices `PI` (`PI.dir.name` for files, `PI.CLOCK`, `PI.PIO`) and may map `DSK1.` to a directory; `PI.CLOCK` answers one record `w,mm/dd/yy,HH:MM:SS` (from the TIPI wiki, as noted in Press's design); `PI.PIO` emulates an Epson ESC/P printer and makes a PDF. All of that is Press's knowledge, from the TIPI wiki: Press was designed to print through `PI.PIO` and to read `PI.CLOCK`, and its load and save speed was measured on a TIPI; I do not know whether its printing and clock reading have been run on a real TIPI. **What I have not seen:** a real TIPI's DSR under this kernel since 1.6.0 (the simulator has a *model* of a TIPI: a card at `>1000` with its own power-up, `PI.` files and a clock), how many files it can hold open, and how it answers a catalog request.

A device that a card lists is not a promise that it will handle it. A DSR says "handled" by returning to R11+2 and "not my device" by returning to R11 (a plain `B *R11`), and the console's own DSRLNK
treats a plain return as "keep looking": the next name in the card's list, then the next card. The kernel's `DSRLNK` once took a plain return for an error and stopped, so a card at a lower CRU address that listed `PIO` (or
any device) and declined it hid the real one. **Found on real hardware by the Press session**: a TI with a TIPI and a TI RS232 card at CRU `>1300` with a dot-matrix printer on its PIO port could not print to `PIO`
(js99er never showed it, because it prints through its own emulation). A TIPI can list devices it is not set up for. Fixed in 1.28.0 (group `files` has a decoy card that lists `DSK1` and declines it).

### The machine the real-hardware facts come from

The owner's TI: console, FinalGROM 99, F18A, SAMS, a TIPI, and a TI RS232 card at CRU `>1300` with a printer on its PIO port. It is tested mainly in js99er (Generic Disk controller, SAMS up to 16M) and on this machine. Press 2.0 also runs
in Classic99 with its built-in PICO9918 (a tester's report, 26 October 2026). **The SAMS Kernel itself, as packaged, has not been run on this machine**: see `HARDWARE-CHECKLIST.md`.

## From TI's own technical documents (added 4 November 2026)

Facts taken from three TI documents the owner supplied: *TI Home Computer Technical Data* (1982), the *TI-99/4A Console and Peripheral Expansion System Technical Data* (1983) and the *Functional Specification for the 99/4 Disk Peripheral* (version 3.0, 28 March 1983). A fact here is TI's; whether this project's code agrees was checked where it says so.

- **Wait states.** The console reaches everything but its own ROM (`>0000-1FFF`) and the 256-byte scratchpad through an 8-bit multiplexer: an external 16-bit read is two 8-bit cycles, and the CPU samples the data in clock cycle 6 where an access without wait states takes 2, so **4 wait cycles per access**
  (a 16-bit write holds `MBE` for 1.8 microseconds). `tools/cycles.py` charged 8 until 1.29.0; it is 4 now.
- **Disallowed instructions.** `LREX`, `CKOF`, `CKON`, `RSET` and `IDLE` must not be executed: `CRUCLK` is decoded without the top three address bits, so the logic behind it takes them for CRU operations. Nothing in the kernel, `lib/` or the examples executes them (the assembler's probe source only assembles them).
- **Read before write.** The TMS9900 reads the destination before writing it, byte or word, and several memory-mapped devices have separate read and write addresses for that reason (VDP read data `>8800`, write data `>8C00`; GROM read `>9800`, write `>9C00`).
  The devices answer anywhere in their 1K block, and the scratchpad repeats at `>8000`, `>8100`, `>8200` and `>8300`; software uses `>8300`.
- **Memory map.** `>0000-1FFF` console ROM; `>2000-3FFF` expansion; `>4000-5FFF` peripheral DSR ROMs; `>6000-7FFF` the cartridge ("command module"); `>8000-9FFF` scratchpad, sound `>8400`, VDP `>8800/8C00`, speech `>9000/9400`, GROM `>9800/9C00`; `>A000-FFFF` expansion.
- **CRU.** `>0000-07FE` internal to the console, `>0800-0FFE` reserved, `>1000-1FFE` peripherals, 128 bits (a `>100` step) each. TI's assignments: `>1000` hard disk, **`>1100` disk controller**, `>1200` modems, **`>1300` RS232 (I)**, `>1500` RS232 (II), `>1800` thermal printer, `>1B00` debugger, `>1C00` VCR, `>1D00` IEEE 488, `>1F00` P-code
  (`>1E00`, which SAMS uses, is marked reserved). The console polls from `>1000` in steps of `>100` to `>1F00` and runs each card's power-up routine if its DSR header asks for one (the kernel's `DSRPWR` does the same). A card's base bit pages its DSR ROM in at `>4000`, and it must stay silent until that bit is set.
- **Interrupts.** One level reaches the CPU from the 9901 (level 1: the VDP's vertical sync on `INT2`, the 9901 timer, the I/O bus); `LOAD` is level 0 and `RESET` the highest.
- **Console power-up** (TI's Q&A): the console clears scratchpad, enables the keyboard and the VDP and external interrupts, then searches DSRs and GROMs for power-up headers and runs them, then builds the menu from the cartridge programs it finds. So a program started from the console's menu, an Editor/Assembler option 5 program among them, starts with every card already powered up.
- **The disk's VRAM buffers.** The disk peripheral takes 534 bytes of overhead and 518 bytes for each file that can be open: three files (the default) are 534 + 3 x 518 = 2,088 bytes, which is **`>4000 - >0828 = >37D8`**, the boundary the file service's buffers (`>3600-37D7`) sit below. This agrees with what the kernel assumes.
- **Disk files.** A name is `DSKx.file` (x = 1 to 3) or `DSK.volume.file` (the drives are searched in order for the volume); the parts are up to 10 characters, any but `.` and space. A catalog is `DSKx.` read as INTERNAL FIXED records of 38: **128 records** (0 to 127), record 0 the volume (name, total AUs, which is 358 on a standard 40-track disk,
  free AUs), 1 to 127 the files: name, a type (1 DISPLAY/FIXED, 2 DISPLAY/VARIABLE, 3 INTERNAL/FIXED, 4 INTERNAL/VARIABLE, **5 memory image, a program file**, negative if protected), AUs, bytes per record. Fixed records are at most 255 bytes, variable at most 254. Program files can be read only with LOAD and written with SAVE. A protected file refuses SAVE and any open but INPUT.
  The error codes are in the programmer's guide, "The disk's error codes".

## Joysticks

The TI reads both joysticks through the keyboard matrix: with the column select (CRU outputs 18-20) at 6 the row lines (inputs 3-10) show joystick 1, at 7 joystick 2: row 0 fire, 1 left, 2 right, 3 down,
4 up, a line low while the switch is closed. `KPOLL` reads both every frame, once a program has used them (`JOYGET` or `JOYKEY`), with output 21 held high (as for the keyboard, so ALPHA LOCK stays off the row lines). The simulator models them (key script tokens `<J1-FIRE>`,
`<J1-LEFT+UP>`, `<J2-DOWN>`). **Not tried on a real joystick**: the column and row assignment is from the console's keyboard scan as I know it, and js99er's joystick settings are another place to check it. **js99er:** it treats a read of columns 6 and 7 as 'this program uses the joystick' (`keyboard.js`, `isKeyDown`) and then, for 250 further reads, does not map the PC's arrow keys to FCTN E S D X (option "Map arrow keys to Fctn+SDEX"): hence the kernel does not read the joysticks for a program that never asks (1.7.3).

## Sound

The TMS9919 (SN76489 family) has three tone voices and a noise voice, written a byte at a time at `>8400`; MUSIC.md has the byte formats, the divider table and the player. The console's interrupt routine also plays *sound lists* from
VDP RAM or GROM (pointer `>83CC`, duration `>83CE`, flag bit 0 of `>83FD`); `>83C2` = `>50` does not turn that off, so both can drive the chip. The kernel silences it on quit (four attenuation bytes `>9F >BF >DF >FF`).

## SAMS

**Cards of more than 1M (up to a 16M SAMS).** Since 1.4.0 the kernel uses all of the card: a page is a number 0-4095 and `AMSSIZ` reports up to 4,096 pages. Page registers are 12 bits on a big card (as js99er models it:
the even byte is the low 8 bits, the odd byte bits 8-11), and `MAPPG` writes a page with its bytes swapped, so the even byte holds the low 8 bits and the odd byte bits 8-11 (0 for a page under 256: a card of 1M or less ignores the odd byte, so
nothing changes for them). `PGFREE` and the page pool run up to `NPAGES`. **History.** Before 1.3.1 the kernel wrote the page in both bytes, which on a big card made page *p* the page `(p AND >F) * 256 + p`; it ran, but at QUIT the mapping was switched off,
the card put its real page >A back in the window the kernel's own code was running in, and the code vanished (found on a 16M card in js99er, 29 October 2026). 1.3.1 wrote the high byte only (1M); 1.4.0 uses the whole card. The simulator models a 12-bit card
(test group `sams16`: 128K, 1M, 2M and 16M, the self-test with pages above 255, the pool's last pages, QUIT). **Not tried on a real card above 1M.** js99er with a card above 1M passed steps 2, 6, 10, 12 and 12a of `docs/HARDWARE-CHECKLIST.md` on 8 November 2026 (the size it was set to was not reported). Start-up tests every page: about 0.25 million
instructions on a 16M card (a second or so, by estimate) against 0.09 million on 1M.

Registers are words at `>4000 + 2 x window` while CRU `>1E00` bit 0 is set; each latches one byte, so a word
is written as (page << 8) | page. CRU bit 1 turns mapping on. The loader maps the identity (page n at window n)
so the kernel at `>A000` is on pages `>0A-0B` and nothing moves. Registers share space with DSR ROMs: they are
hidden again (`SBZ 0`) after each access.

## Devices (the file service)

A DSR is found by walking the CRU bases `>1000-1F00`, checking each ROM's header and device list for the name
before the first dot. It runs in the GPL workspace with `R12` the card's base, `R13 = >9800`, `R15 = >8C02`;
`>8354` holds the device name's length and `>8356` points at the PAB's name length byte; the controller's power-up
routine runs once. The DSR returns to R11+2 when it handled the call (the error, if any, is in the PAB flag byte's top
three bits) and to R11 when the device was not its own.
