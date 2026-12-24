"""Datapath tests. The testbench does what cpu_ctrl would: load imem/dmem,
pulse clear with run_en, wait for halt_req, then read state back and compare
with isa.Cpu (including cycle count).
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

import isa


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    for sig in ("run_en", "clear", "imem_we", "imem_waddr", "imem_wdata",
                "dmem_we", "dmem_waddr", "dmem_wdata", "dbg_addr"):
        getattr(dut, sig).value = 0
    dut.rst_n.value = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def load(dut, prog, dmem=None):
    for addr in range(isa.IMEM_SIZE):
        dut.imem_we.value = 1
        dut.imem_waddr.value = addr
        dut.imem_wdata.value = prog[addr] if addr < len(prog) else 0
        await FallingEdge(dut.clk)
    dut.imem_we.value = 0
    for addr, val in enumerate(dmem or []):
        dut.dmem_we.value = 1
        dut.dmem_waddr.value = addr
        dut.dmem_wdata.value = val
        await FallingEdge(dut.clk)
    dut.dmem_we.value = 0


async def run(dut, max_cycles=5000) -> int:
    """Clear + execute until halt_req, exactly like cpu_ctrl. Returns cycles executed."""
    dut.clear.value = 1
    dut.run_en.value = 1
    await FallingEdge(dut.clk)
    dut.clear.value = 0
    cycles = 0
    while True:
        await Timer(1, unit="ns")          # let combinational logic settle
        cycles += 1
        halting = int(dut.halt_req.value)
        await FallingEdge(dut.clk)         # rising edge in between executes the insn
        if halting:
            dut.run_en.value = 0
            await FallingEdge(dut.clk)
            return cycles
        assert cycles < max_cycles, "program did not halt"


async def readback(dut) -> list[int]:
    vals = []
    for addr in range(8):
        dut.dbg_addr.value = addr
        await Timer(1, unit="ns")
        vals.append(int(dut.dbg_data.value))
    return vals


async def check(dut, prog, dmem=None, name=""):
    model = isa.Cpu()
    model.load(prog + [0] * (isa.IMEM_SIZE - len(prog)))
    if dmem:
        model.dmem = list(dmem)
    model.run()

    await load(dut, prog, dmem)
    cycles = await run(dut)
    got = await readback(dut)

    listing = "\n".join(f"  {i}: {b:02X} {isa.disassemble(b)}" for i, b in enumerate(prog))
    ctx = f"{name}\n{listing}\n"
    assert got == model.readback(), f"{ctx}state: got {got}, want {model.readback()}"
    assert int(dut.pc_out.value) == model.pc, f"{ctx}pc: got {int(dut.pc_out.value)}, want {model.pc}"
    assert int(dut.flag_z.value) == model.z, f"{ctx}Z mismatch"
    assert int(dut.flag_c.value) == model.c, f"{ctx}C mismatch"
    assert cycles == model.cycles, f"{ctx}cycles: got {cycles}, want {model.cycles}"


@cocotb.test()
async def examples(dut):
    await reset(dut)
    for name, src in isa.EXAMPLES.items():
        dmem = [7, 9, 0, 0] if name == "mul_dmem" else [0] * isa.DMEM_SIZE
        await check(dut, isa.assemble(src), dmem, name)
        dut._log.info(f"{name}: ok")


@cocotb.test()
async def random_programs(dut):
    await reset(dut)
    rng = random.Random(1234)
    n = 300
    for i in range(n):
        prog = isa.random_program(rng)
        dmem = [rng.randrange(256) for _ in range(isa.DMEM_SIZE)]
        await check(dut, prog, dmem, f"random #{i}")
    dut._log.info(f"{n} random programs ok")


@cocotb.test()
async def nothing_changes_in_load_mode(dut):
    """With run_en low, imem writes must not disturb CPU state."""
    await reset(dut)
    await check(dut, isa.assemble(isa.EXAMPLES["basic4"]))
    before = await readback(dut)
    pc_before = int(dut.pc_out.value)
    await load(dut, [0x9F] * isa.IMEM_SIZE)     # ADDI r3, 7 everywhere
    for _ in range(20):
        await FallingEdge(dut.clk)
    assert await readback(dut) == before
    assert int(dut.pc_out.value) == pc_before
