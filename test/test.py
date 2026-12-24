# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
"""Full chip tests, everything goes through the SPI pins and gets checked
against isa.Cpu. No internal signals are used so this also runs on the
gate level netlist.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

import isa

CLK_NS = 20                      # 50 MHz
SCLK_NS = 16 * CLK_NS + 7.3      # ~3 MHz, deliberately not a multiple of clk
MISO_SETUP_NS = 30               # margin for real-world MISO output path delay

CMD_STOP = 0x00
CMD_WRITE_I = 0x40
CMD_WRITE_D = 0x48
CMD_RUN = 0x80
CMD_READ = 0xC0

UI_SCLK, UI_CS_N, UI_MOSI = 0, 1, 2


def wait_ns(t: float) -> Timer:
    return Timer(round(t * 1000), unit="ps")


class SpiMaster:
    """Bit-banged SPI mode 0 master on ui_in[2:0] / uo_out[0]."""

    def __init__(self, dut, period_ns: float = SCLK_NS):
        self.dut = dut
        self.half = period_ns / 2
        self.ui = 1 << UI_CS_N          # CS high, SCLK low
        self._drive()

    def _drive(self):
        self.dut.ui_in.value = self.ui

    def _set(self, bit: int, val: int):
        self.ui = (self.ui | (1 << bit)) if val else (self.ui & ~(1 << bit))
        self._drive()

    async def xfer(self, tx: list[int]) -> list[int]:
        rx = []
        self._set(UI_CS_N, 0)
        await wait_ns(2 * self.half)
        for byte in tx:
            val = 0
            for bit in range(7, -1, -1):
                self._set(UI_MOSI, (byte >> bit) & 1)
                await wait_ns(self.half - MISO_SETUP_NS)
                val = (val << 1) | (int(self.dut.uo_out.value) & 1)
                await wait_ns(MISO_SETUP_NS)
                self._set(UI_SCLK, 1)
                await wait_ns(self.half)
                self._set(UI_SCLK, 0)
            rx.append(val)
        await wait_ns(self.half)
        self._set(UI_CS_N, 1)
        await wait_ns(2 * self.half)
        return rx

    # ---- protocol helpers ----
    async def status(self) -> int:
        return (await self.xfer([CMD_READ]))[0]       # READ doesn't change anything

    async def write_imem(self, prog: list[int], addr: int = 0):
        await self.xfer([CMD_WRITE_I | addr] + prog)

    async def write_dmem(self, data: list[int], addr: int = 0):
        await self.xfer([CMD_WRITE_D | addr] + data)

    async def run(self):
        await self.xfer([CMD_RUN])

    async def stop(self):
        await self.xfer([CMD_STOP])

    async def read_all(self) -> tuple[int, list[int]]:
        """Returns (status, [r0, r1, r2, r3, dmem0, dmem1, dmem2, dmem3])."""
        rx = await self.xfer([CMD_READ] + [0] * 8)
        return rx[0], rx[1:]

    async def run_to_halt(self, timeout_polls: int = 200) -> int:
        await self.run()
        for _ in range(timeout_polls):
            st = await self.status()
            if st & 0x40:
                return st
        raise AssertionError("CPU did not halt")


async def setup(dut) -> SpiMaster:
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.ena.value = 1
    dut.uio_in.value = 0
    spi = SpiMaster(dut)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    return spi


def model_for(prog, dmem):
    cpu = isa.Cpu()
    cpu.load(prog + [0] * (isa.IMEM_SIZE - len(prog)))
    cpu.dmem = list(dmem)
    cpu.run()
    return cpu


async def run_and_check(dut, spi, prog, dmem, name=""):
    prog = prog + [0] * (isa.IMEM_SIZE - len(prog))
    await spi.write_imem(prog)
    await spi.write_dmem(dmem)
    await spi.run_to_halt()
    status, state = await spi.read_all()
    want = model_for(prog, dmem)
    listing = "\n".join(f"  {i}: {b:02X} {isa.disassemble(b)}" for i, b in enumerate(prog))
    assert state == want.readback(), \
        f"{name}\n{listing}\nstate: got {state}, want {want.readback()}"
    assert status == want.status(), \
        f"{name}\n{listing}\nstatus: got {status:08b}, want {want.status():08b}"


@cocotb.test()
async def reset_state(dut):
    """After reset: idle, nothing halted, everything zero; imem is all HALT."""
    spi = await setup(dut)
    status, state = await spi.read_all()
    assert status == 0x00, f"status {status:08b}"
    assert state == [0] * 8
    assert int(dut.uo_out.value) & 0b110 == 0          # running/halted pins low

    st = await spi.run_to_halt()                        # empty imem halts at pc 0
    assert st == 0b0100_0000, f"status {st:08b}"
    assert int(dut.uo_out.value) & 0b110 == 0b100       # halted pin


@cocotb.test()
async def example_programs(dut):
    spi = await setup(dut)
    for name, src in isa.EXAMPLES.items():
        dmem = [7, 9, 0, 0] if name == "mul_dmem" else [0] * isa.DMEM_SIZE
        await run_and_check(dut, spi, isa.assemble(src), dmem, name)
        dut._log.info(f"{name}: ok")


@cocotb.test()
async def spec_four_instruction_programs(dut):
    """The graded case: 4-instruction programs using the required ALU ops."""
    spi = await setup(dut)
    rng = random.Random(99)
    ops = ["ADD", "SUB", "AND", "OR", "XOR"]
    for i in range(20):
        prog = [isa.enc_i(rng.randrange(4), rng.randint(-8, 7)),
                isa.enc_i(rng.randrange(4), rng.randint(-8, 7))]
        prog += [isa.enc_r(rng.choice(ops), rng.randrange(4), rng.randrange(4)) for _ in range(2)]
        await run_and_check(dut, spi, prog, [0] * 4, f"4-insn #{i}")


@cocotb.test()
async def random_programs(dut):
    spi = await setup(dut)
    rng = random.Random(2026)
    n = 40
    for i in range(n):
        prog = isa.random_program(rng)
        dmem = [rng.randrange(256) for _ in range(isa.DMEM_SIZE)]
        await run_and_check(dut, spi, prog, dmem, f"random #{i}")
    dut._log.info(f"{n} random programs ok")


@cocotb.test()
async def stop_aborts_infinite_loop(dut):
    spi = await setup(dut)
    await spi.write_imem(isa.assemble("""
        loop: ADDI r0, 1
              JMP  loop
    """))
    await spi.run()
    st = await spi.status()
    assert st & 0x80, f"should be running, status {st:08b}"
    assert int(dut.uo_out.value) & 0b010
    await spi.stop()
    st = await spi.status()
    assert st & 0xC0 == 0, f"should be stopped, not halted: {st:08b}"
    status, state = await spi.read_all()
    assert state[0] != 0, "r0 should have counted up"


@cocotb.test()
async def write_at_offset_and_dmem_persists(dut):
    """WRITE with a start address patches imem; RUN keeps dmem from the previous run."""
    spi = await setup(dut)
    prog = isa.assemble(isa.EXAMPLES["mul_3x5"])        # leaves dmem[0] = 15
    await run_and_check(dut, spi, prog, [0] * 4, "mul_3x5")

    # Patch slot 5 (ST r0, [r3]) with ADDI r3, 1 / ST r0, [r3] so the result
    # lands in dmem[1] instead; dmem[0] = 15 from the last run must survive.
    patch = isa.assemble("ADDI r3, 1\nST r0, [r3]")
    await spi.write_imem(patch, addr=5)
    await spi.run_to_halt()
    _, state = await spi.read_all()
    assert state[4:] == [15, 15, 0, 0], f"dmem {state[4:]}"


@cocotb.test()
async def write_stops_running_program(dut):
    spi = await setup(dut)
    await spi.write_imem(isa.assemble("loop: JMP loop"))
    await spi.run()
    assert (await spi.status()) & 0x80
    await spi.write_imem(isa.assemble(isa.EXAMPLES["basic4"]))
    assert (await spi.status()) & 0x80 == 0
    await spi.run_to_halt()
    _, state = await spi.read_all()
    assert state[:2] == [4, 7]
