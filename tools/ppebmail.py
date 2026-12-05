"""A MODEL of the PicoPEB's TIPI message buffer and the Pico's side of it, for the simulator: lib/tipimsg.a99's PicoPEB tests
(and lib/tipimouse.a99's through it).

From the PicoPEB's DSR ROM (DSR.ROM in the PicoPEB's release, read as a disassembly; its device list starts with TIPI): the
words at >4010 and >4012 point at its recvmsg and sendmsg, as on a TIPI, but they do not use the TIPI's four ports.
sendmsg writes the length (a word) at >5002 and the bytes from >5004 (stopping at >6000), then writes >E400 to >5000 and
waits, with no limit, until the word at >5000 is something else: the Pico has taken the message and put its reply in the same
buffer.  recvmsg waits for nothing: it copies the length at >5002 and that many bytes from >5004 (stopping at >6000) to the
caller's buffer, whatever its size.  This is a model of that reading, not of the PicoPEB's firmware: what the Pico writes to
>5000 when it is done is not known (the model writes 0), nor whether a message can ever have more than one reply.

Plug it in with attach(m) (Machine with pi_card and pi_msg set): the card's ROM then starts its recvmsg and sendmsg with the
words TPFIND looks for.  A message goes to m.pi_sent; m.pi_mouse(message), if set, makes the reply, otherwise m.pi_replies.

delay   instructions between the >E400 and the Pico's answer
dead    the Pico never answers
Logged: `errors` (the buffer written while the Pico has a message, the buffer used with the ROM off), `triggers`.
"""

RECV = (0x04C5, 0x0202, 0x5002, 0xC032)
SEND = (0x04C4, 0x0202, 0x5002, 0xCC80)
SEND20 = (0x0202, 0xE400, 0xC802, 0x5000)      # the words at sendmsg + >20


class PpebMailbox:
    lo, hi = 0x5000, 0x5FFF

    def __init__(self, delay=200, dead=False):
        self.delay = delay
        self.dead = dead
        self.m = None
        self.ram = bytearray(0x1000)
        self.due = None
        self.errors = []
        self.triggers = 0

    def attach(self, m):
        self.m = m
        m.pi_ports = self
        rom = m.pirom_msg
        r = int.from_bytes(rom[0x10:0x12], 'big') - 0x4000
        s = int.from_bytes(rom[0x12:0x14], 'big') - 0x4000
        for base, words in ((r, RECV), (s, SEND), (s + 0x20, SEND20)):
            for i, w in enumerate(words):
                rom[base + 2 * i: base + 2 * i + 2] = w.to_bytes(2, 'big')
        return self

    def _sync(self):
        if self.due is not None and self.m.insns >= self.due:
            self.due = None
            if self.dead:
                return
            n = int.from_bytes(self.ram[2:4], 'big')
            msg = bytes(self.ram[4:4 + min(n, 0x1000 - 4)])
            self.m.pi_sent.append(msg)
            if self.m.pi_mouse is not None:
                reply = self.m.pi_mouse(msg)
            else:
                reply = self.m.pi_replies.pop(0) if self.m.pi_replies else b''
            self.ram[2:4] = len(reply).to_bytes(2, 'big')
            self.ram[4:4 + len(reply)] = reply[:0x1000 - 4]
            self.ram[0:2] = b'\x00\x00'

    def busy(self):
        return self.ram[0:2] == b'\xE4\x00'

    def read(self, addr):
        if not self.m.pi_on:
            self.errors.append('the buffer read with the ROM off')
        self._sync()
        return self.ram[addr - 0x5000]

    def write(self, addr, val):
        if not self.m.pi_on:
            self.errors.append('the buffer written with the ROM off')
        self._sync()
        if self.busy() and addr >= 0x5002:
            self.errors.append('the buffer written while the Pico has a message (>%04X)' % addr)
        self.ram[addr - 0x5000] = val
        if addr in (0x5000, 0x5001) and self.busy() and self.due is None:
            self.triggers += 1
            self.due = self.m.insns + self.delay
