"""A MODEL of the TIPI's four ports and the Raspberry Pi's side of its message exchange, for the simulator: lib/tipimsg.a99's
tests (and lib/tipimouse.a99's when it drives the card itself).

From the TIPI's DSR source (jedimatt42/tipi, hardware/dsr/tipi-io.a99, the Unlicense): the ports are bytes in the card's ROM
window, there while its ROM is on: >5FFF the TI's data out, >5FFD the TI's control out, >5FFB the Pi's data in, >5FF9 the Pi's
control in.  The TI writes a control value and waits for the Pi to echo it.  >F1 resets: a message starts there.  >02/>03
(alternating) send the byte at >5FFF; >06/>07 (alternating) ask for the next byte, which the Pi puts at >5FFB before it echoes.
A message is a two-byte length (high byte first) and then the bytes, both ways.  This is a model of that reading, not of the
card or of TipiService.py.

Plug it in with attach(m) (Machine with pi_card and pi_msg set): the card's ROM then also holds, at its recvmsg, the first seven
words of the hardware build's code, as TPFIND looks for.  A message the TI sends goes to m.pi_sent, and m.pi_mouse(message), if
set, makes the reply; otherwise replies come from m.pi_replies (bytes each).

delay       instructions between the TI's control write and the Pi's echo (a number, or a function of the step's count)
dead        the Pi never answers
die_after   the Pi stops answering after this many steps (counted from attach; None: never)
Logged: `steps` (each control value acted on), `errors` (what a driver must not do: the ports used with the ROM off, a data
byte or a read without a reset first, the same control value twice in a row, which the Pi would not see as new, a read past
the message), `polls` (reads of >5FF9).
"""

SIG = (0x0202, 0xF100, 0xD802, 0x5FFD, 0x90A0, 0x5FF9, 0x16FD)


class TipiPorts:
    lo, hi = 0x5FF8, 0x5FFF          # the addresses it answers (sim9900)

    def __init__(self, delay=40, dead=False, die_after=None):
        self.delay = delay
        self.dead = dead
        self.die_after = die_after
        self.m = None
        self.tdout = 0
        self.rcin = 0
        self.rdin = 0
        self.pending = []            # (due, value)
        self.last = None             # the last control value acted on
        self.inbuf = None            # the message coming in (bytes so far), None before a reset
        self.outbuf = None           # the message going out (length bytes + reply), None until asked
        self.mode = None
        self.steps = []
        self.errors = []
        self.polls = 0
        self.nsteps = 0

    def attach(self, m):
        self.m = m
        m.pi_ports = self
        a = int.from_bytes(m.pirom_msg[0x10:0x12], 'big') - 0x4000     # recvmsg
        for i, w in enumerate(SIG):
            m.pirom_msg[a + 2 * i: a + 2 * i + 2] = w.to_bytes(2, 'big')
        return self

    def _sync(self):
        now = self.m.insns
        while self.pending and self.pending[0][0] <= now:
            t, v = self.pending.pop(0)
            self._act(v)

    def _act(self, v):
        if self.dead or (self.die_after is not None and self.nsteps >= self.die_after):
            return
        self.nsteps += 1
        self.steps.append(v)
        if v == 0xF1:
            self.inbuf, self.outbuf, self.mode = bytearray(), None, None
            self.last = v
            self.rcin = v
            return
        if self.inbuf is None:
            self.errors.append('control >%02X before any reset' % v)
            return
        if v == self.last:
            self.errors.append('control >%02X twice in a row: the Pi does not see a new step' % v)
            return
        if v & 0xFE == 0x02:
            if self.mode == 'read':
                self.errors.append('a byte sent in the middle of a message being read')
            self.mode = 'write'
            self.inbuf.append(self.tdout)
            if len(self.inbuf) >= 2 and len(self.inbuf) == 2 + int.from_bytes(self.inbuf[:2], 'big'):
                msg = bytes(self.inbuf[2:])
                self.m.pi_sent.append(msg)
                if self.m.pi_mouse is not None:
                    self.m.pi_replies.append(self.m.pi_mouse(msg))
                self.inbuf = bytearray()
        elif v & 0xFE == 0x06:
            if self.mode == 'write' and self.inbuf:
                self.errors.append('a read in the middle of a message being sent')
            self.mode = 'read'
            if self.outbuf is None:
                reply = self.m.pi_replies.pop(0) if self.m.pi_replies else b''
                self.outbuf = bytearray(len(reply).to_bytes(2, 'big') + reply)
            if self.outbuf:
                self.rdin = self.outbuf.pop(0)
            else:
                self.errors.append('a read past the end of the message')
                self.rdin = 0
        else:
            self.errors.append('control >%02X is not a step' % v)
            return
        self.last = v
        self.rcin = v

    def read(self, addr):
        if not self.m.pi_on:
            self.errors.append('a port read with the ROM off')
        self._sync()
        if addr == 0x5FF9:
            self.polls += 1
            return self.rcin
        if addr == 0x5FFB:
            return self.rdin
        return None

    def write(self, addr, val):
        if not self.m.pi_on:
            self.errors.append('a port written with the ROM off')
        self._sync()
        if addr == 0x5FFF:
            self.tdout = val
        elif addr == 0x5FFD:
            d = self.delay(self.nsteps) if callable(self.delay) else self.delay
            self.pending.append((self.m.insns + d, val))
            self.pending.sort()

    def leftover(self):
        """Bytes of the reply the TI has not read (a driver that stops early leaves some)."""
        return len(self.outbuf) if self.outbuf else 0
