"""Register file random test."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    dut.clear.value = 0
    dut.wr_enable.value = 0
    dut.rs1.value = dut.rs2.value = dut.dbg_addr.value = dut.dst_reg.value = 0
    dut.wr_data.value = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def check_reads(dut, model):
    for _ in range(4):
        a, b, d = (random.randrange(4) for _ in range(3))
        dut.rs1.value, dut.rs2.value, dut.dbg_addr.value = a, b, d
        await FallingEdge(dut.clk)
        assert int(dut.rs1_val.value) == model[a]
        assert int(dut.rs2_val.value) == model[b]
        assert int(dut.dbg_val.value) == model[d]


@cocotb.test()
async def rf_random(dut):
    random.seed(1)
    await reset(dut)
    model = [0] * 4
    await check_reads(dut, model)

    for _ in range(500):
        we = random.random() < 0.7
        clr = random.random() < 0.03
        r, v = random.randrange(4), random.randrange(256)
        dut.wr_enable.value = int(we)
        dut.clear.value = int(clr)
        dut.dst_reg.value = r
        dut.wr_data.value = v
        await FallingEdge(dut.clk)
        if clr:
            model = [0] * 4            # clear has priority over a write
        elif we:
            model[r] = v
        dut.wr_enable.value = 0
        dut.clear.value = 0
        await check_reads(dut, model)
