"""SPI slave tests. The master runs on its own timebase (not a multiple of
clk) so edges drift relative to clk. spi_speed_sweep logs the fastest SCLK
that works in each direction.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

CLK_NS = 20.0


def wait_ns(t: float) -> Timer:
    """Timer rounded to the 1 ps simulator resolution."""
    return Timer(round(t * 1000), unit="ps")


async def run_master(dut, period_ns: float, tx: list[int], miso_setup_ns: float = 0) -> list[int]:
    """Clock out tx, return the bytes seen on MISO (sampled miso_setup_ns before SCLK rises)."""
    half = period_ns / 2
    rx = []
    dut.cs_n.value = 0
    await wait_ns(period_ns)
    for byte in tx:
        val = 0
        for bit in range(7, -1, -1):
            dut.mosi.value = (byte >> bit) & 1
            await wait_ns(half - miso_setup_ns)
            val = (val << 1) | int(dut.miso.value)
            if miso_setup_ns:
                await wait_ns(miso_setup_ns)
            dut.sclk.value = 1
            await wait_ns(half)
            dut.sclk.value = 0
        rx.append(val)
    await wait_ns(half)
    dut.cs_n.value = 1
    await wait_ns(period_ns)
    return rx


async def slave_side(dut, tx_bytes: list[int], received: list[int]):
    """Present tx_bytes[0] before the transfer, then the next one after each rx_valid."""
    idx = 0
    dut.tx_byte.value = tx_bytes[0]
    while True:
        await RisingEdge(dut.clk)
        if int(dut.rx_valid.value):
            received.append(int(dut.rx_byte.value))
            idx += 1
            dut.tx_byte.value = tx_bytes[idx] if idx < len(tx_bytes) else 0


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
    dut.sclk.value = 0
    dut.cs_n.value = 1
    dut.mosi.value = 0
    dut.tx_byte.value = 0
    dut.rst_n.value = 0
    await wait_ns(50)
    dut.rst_n.value = 1
    await wait_ns(50)


async def one_transfer(dut, period_ns, n_bytes, rng, miso_setup_ns=0):
    master_tx = [rng.randrange(256) for _ in range(n_bytes)]
    slave_tx = [rng.randrange(256) for _ in range(n_bytes)]
    received = []
    task = cocotb.start_soon(slave_side(dut, slave_tx, received))
    await wait_ns(rng.uniform(0, CLK_NS))          # random phase
    miso = await run_master(dut, period_ns, master_tx, miso_setup_ns)
    task.cancel()
    return master_tx == received, slave_tx == miso, (master_tx, received, slave_tx, miso)


@cocotb.test()
async def spi_full_duplex(dut):
    await setup(dut)
    rng = random.Random(7)
    period = 16 * CLK_NS + 7.3         # ~clk/16, deliberately not a multiple of clk
    for i in range(50):
        ok_mosi, ok_miso, detail = await one_transfer(dut, period, rng.randint(1, 9), rng, 30)
        assert ok_mosi, f"transfer {i}: MOSI bytes lost/corrupted {detail}"
        assert ok_miso, f"transfer {i}: MISO bytes lost/corrupted {detail}"
    assert int(dut.miso_enable.value) == 0


@cocotb.test()
async def spi_speed_sweep(dut):
    """Report the clk/SCLK ratio at which each direction starts failing."""
    await setup(dut)
    rng = random.Random(11)
    results = {}
    for ratio in [2, 3, 4, 5, 6, 7, 8, 10, 12, 16]:
        period = ratio * CLK_NS + 0.37
        mosi_ok = miso_ok = True
        for _ in range(20):
            a, b, _ = await one_transfer(dut, period, 4, rng)
            mosi_ok &= a
            miso_ok &= b
        results[ratio] = (mosi_ok, miso_ok)
        dut._log.info(f"clk/SCLK = {ratio:2d}  (SCLK {1000 / period:5.2f} MHz):  "
                      f"MOSI {'ok ' if mosi_ok else 'FAIL'}   MISO {'ok ' if miso_ok else 'FAIL'}")
    for ratio in (8, 10, 12, 16):
        assert all(results[ratio]), f"SPI must work at clk/{ratio}"
