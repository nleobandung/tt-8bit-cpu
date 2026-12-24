"""Assembler + reference model for the ISA in docs/isa.md.

The tests compare the RTL against Cpu, so keep this in sync with the RTL.
Run directly to assemble and simulate a file: python isa.py prog.s
"""

from __future__ import annotations

import random
import re
import sys
from dataclasses import dataclass, field

IMEM_SIZE = 8
DMEM_SIZE = 4
NUM_REGS = 4

R_OPS = {"MOV": 0, "ADD": 1, "SUB": 2, "AND": 3, "OR": 4, "XOR": 5, "LD": 6, "ST": 7}
B_OPS = {"BZ": 0, "BNZ": 1, "BC": 2, "JMP": 3}
R_NAMES = {v: k for k, v in R_OPS.items()}
B_NAMES = {v: k for k, v in B_OPS.items()}

HALT = 0x00


# encoding helpers
def enc_r(op: str, rd: int, rs: int) -> int:
    return (R_OPS[op] << 4) | (rs << 2) | rd


def enc_i(rd: int, imm: int) -> int:
    if not -8 <= imm <= 7:
        raise ValueError(f"ADDI immediate {imm} out of range [-8, 7]")
    return 0x80 | ((imm & 0xF) << 2) | rd


def enc_b(op: str, target: int) -> int:
    if not 0 <= target < IMEM_SIZE:
        raise ValueError(f"branch target {target} out of range [0, {IMEM_SIZE - 1}]")
    return 0xC0 | (B_OPS[op] << 4) | target


# assembler
def _reg(tok: str) -> int:
    m = re.fullmatch(r"r([0-3])", tok.strip().lower())
    if not m:
        raise ValueError(f"bad register '{tok}'")
    return int(m.group(1))


def assemble(src: str) -> list[int]:
    """Assemble source text into a list of instruction bytes.

    Syntax: one instruction per line, ';' or '#' comments, 'label:' prefixes.
        ADD r0, r1      ADDI r1, -1     LD r2, [r3]     ST r0, [r3]
        BNZ loop        JMP 5           HALT            NOP
    """
    lines = []
    labels: dict[str, int] = {}
    for raw in src.splitlines():
        line = re.split(r"[;#]", raw, maxsplit=1)[0].strip()
        while True:
            m = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", line)
            if not m:
                break
            labels[m.group(1)] = len(lines)
            line = m.group(2).strip()
        if line:
            lines.append(line)

    out = []
    for line in lines:
        parts = line.replace(",", " ").split(None, 1)
        mnem = parts[0].upper()
        args = parts[1].split() if len(parts) > 1 else []
        if mnem == "HALT":
            out.append(HALT)
        elif mnem == "NOP":
            out.append(enc_r("MOV", 1, 1))
        elif mnem in ("LD", "ST"):
            rd = _reg(args[0])
            rs = _reg(args[1].strip("[]"))
            out.append(enc_r(mnem, rd, rs))
        elif mnem in R_OPS:
            out.append(enc_r(mnem, _reg(args[0]), _reg(args[1])))
        elif mnem == "ADDI":
            out.append(enc_i(_reg(args[0]), int(args[1], 0)))
        elif mnem in B_OPS:
            tgt = args[0]
            out.append(enc_b(mnem, labels[tgt] if tgt in labels else int(tgt, 0)))
        else:
            raise ValueError(f"unknown mnemonic '{mnem}' in: {line}")
    return out


def disassemble(insn: int) -> str:
    if insn == HALT:
        return "HALT"
    if insn & 0x80 == 0:
        op, rs, rd = (insn >> 4) & 7, (insn >> 2) & 3, insn & 3
        name = R_NAMES[op]
        if name in ("LD", "ST"):
            return f"{name} r{rd}, [r{rs}]"
        return f"{name} r{rd}, r{rs}"
    if insn & 0x40 == 0:
        imm = (insn >> 2) & 0xF
        imm = imm - 16 if imm & 8 else imm
        return f"ADDI r{insn & 3}, {imm}"
    return f"{B_NAMES[(insn >> 4) & 3]} {insn & 0xF}"


# golden model
@dataclass
class Cpu:
    imem: list[int] = field(default_factory=lambda: [0] * IMEM_SIZE)
    dmem: list[int] = field(default_factory=lambda: [0] * DMEM_SIZE)
    regs: list[int] = field(default_factory=lambda: [0] * NUM_REGS)
    z: int = 0
    c: int = 0
    pc: int = 0
    running: bool = False
    halted: bool = False
    cycles: int = 0

    def load(self, prog: list[int], addr: int = 0) -> None:
        for i, b in enumerate(prog):
            self.imem[(addr + i) % IMEM_SIZE] = b & 0xFF

    def start(self) -> None:
        """RUN command: clear regs/flags/PC, keep dmem."""
        self.regs = [0] * NUM_REGS
        self.z = self.c = 0
        self.pc = 0
        self.running = True
        self.halted = False
        self.cycles = 0

    def step(self) -> None:
        """Execute one instruction (one clock cycle in the RTL)."""
        assert self.running
        insn = self.imem[self.pc]
        self.cycles += 1

        if insn == HALT:
            self.running, self.halted = False, True
            return

        taken = False
        if insn & 0x80 == 0:                      # R-type
            op, rs, rd = (insn >> 4) & 7, (insn >> 2) & 3, insn & 3
            a, b = self.regs[rd], self.regs[rs]
            if op == 0:                           # MOV
                self.regs[rd] = b
            elif op == 6:                         # LD
                self.regs[rd] = self.dmem[b % DMEM_SIZE]
            elif op == 7:                         # ST
                self.dmem[b % DMEM_SIZE] = a
            else:
                if op == 1:
                    v = a + b
                    c = v >> 8
                elif op == 2:
                    v = a - b
                    c = int(a < b)
                else:
                    v = {3: a & b, 4: a | b, 5: a ^ b}[op]
                    c = 0
                v &= 0xFF
                self.regs[rd] = v
                self.z, self.c = int(v == 0), c
        elif insn & 0x40 == 0:                    # ADDI
            rd = insn & 3
            imm = (insn >> 2) & 0xF
            imm8 = (imm | 0xF0) if imm & 8 else imm
            v = self.regs[rd] + imm8
            self.regs[rd] = v & 0xFF
            self.z, self.c = int((v & 0xFF) == 0), v >> 8
        else:                                     # branch
            cc, tgt = (insn >> 4) & 3, insn & 0xF
            taken = [self.z, 1 - self.z, self.c, 1][cc] == 1
            if taken:
                self.pc = tgt % IMEM_SIZE
                return

        if self.pc == IMEM_SIZE - 1:              # ran off the end
            self.running, self.halted = False, True
        else:
            self.pc += 1

    def run(self, max_cycles: int = 10_000) -> "Cpu":
        self.start()
        while self.running:
            if self.cycles >= max_cycles:
                raise RuntimeError("program did not halt")
            self.step()
        return self

    def status(self) -> int:
        return (int(self.running) << 7) | (int(self.halted) << 6) | \
               (self.z << 5) | (self.c << 4) | (self.pc & 0xF)

    def readback(self) -> list[int]:
        """What SPI READ from address 0 returns: r0..r3, dmem0..3."""
        return list(self.regs) + list(self.dmem)


# random program generator (always terminates: branches only go forward)
def random_program(rng: random.Random, length: int = IMEM_SIZE) -> list[int]:
    prog = []
    for pc in range(length):
        kind = rng.choices(["r", "i", "b", "halt"], weights=[6, 3, 2, 0.3])[0]
        if kind == "r":
            prog.append(enc_r(rng.choice(list(R_OPS)), rng.randrange(4), rng.randrange(4)))
            if prog[-1] == HALT:              # MOV r0, r0 -> keep it a real op
                prog[-1] = enc_r("MOV", 1, 0)
        elif kind == "i":
            prog.append(enc_i(rng.randrange(4), rng.randint(-8, 7)))
        elif kind == "b" and pc + 1 < length:
            prog.append(enc_b(rng.choice(list(B_OPS)), rng.randint(pc + 1, length - 1)))
        else:
            prog.append(HALT)
    return prog


# example programs (also used by the tests)
EXAMPLES = {
    "basic4": """
        ADDI r0, 7
        ADDI r1, 3
        SUB  r0, r1      ; r0 = 4
        XOR  r1, r0      ; r1 = 7
    """,
    "mul_3x5": """
              ADDI r1, 3
              ADDI r2, 5
        loop: ADD  r0, r2
              ADDI r1, -1
              BNZ  loop
              ST   r0, [r3]   ; dmem[0] = 15
              HALT
    """,
    "max": """
              ADDI r0, 6
              ADDI r1, 4
              MOV  r2, r0
              SUB  r2, r1     ; C = (a < b)
              BC   then
              MOV  r2, r0     ; else: r2 = a
              HALT
        then: MOV  r2, r1     ; then: r2 = b, falls off the end
    """,
    "mul_dmem": """          ; dmem[2] = dmem[0] * dmem[1]
              LD   r1, [r3]
              ADDI r3, 1
              LD   r2, [r3]
        loop: ADD  r0, r2
              ADDI r1, -1
              BNZ  loop
              ADDI r3, 1
              ST   r0, [r3]
    """,
}


if __name__ == "__main__":
    src = open(sys.argv[1]).read() if len(sys.argv) > 1 else EXAMPLES["mul_3x5"]
    prog = assemble(src)
    for i, b in enumerate(prog):
        print(f"{i}: {b:02X}  {disassemble(b)}")
    cpu = Cpu()
    cpu.load(prog)
    cpu.run()
    print(f"regs={cpu.regs} dmem={cpu.dmem} Z={cpu.z} C={cpu.c} pc={cpu.pc} cycles={cpu.cycles}")
