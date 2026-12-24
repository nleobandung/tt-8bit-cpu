"""PC test: increment, branch, enable, clear, overflow."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

IMEM_SIZE = 8


@cocotb.test()
async def pc_random(dut):
    random.seed(2)
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    dut.clear.value = dut.en.value = dut.branch_taken.value = dut.branch_pc.value = 0
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)

    pc = 0
    for _ in range(1000):
        en = random.random() < 0.8
        clr = random.random() < 0.05
        taken = random.random() < 0.25
        tgt = random.randrange(IMEM_SIZE)
        dut.en.value, dut.clear.value = int(en), int(clr)
        dut.branch_taken.value, dut.branch_pc.value = int(taken), tgt
        # combinational overflow, sampled before the next rising edge
        await Timer(1, unit="ns")
        want_ovf = int(not taken and pc == IMEM_SIZE - 1)
        assert int(dut.overflow.value) == want_ovf, f"pc={pc} taken={taken}"
        await FallingEdge(dut.clk)
        if clr:
            pc = 0
        elif en and not want_ovf:
            pc = tgt if taken else pc + 1
        assert int(dut.pc_out.value) == pc
