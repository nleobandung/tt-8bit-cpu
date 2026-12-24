"""Exhaustive ALU test."""

import cocotb
from cocotb.triggers import Timer


def model(op: int, a: int, b: int) -> tuple[int, int]:
    if op == 1:
        v = a + b
        return v & 0xFF, v >> 8
    if op == 2:
        return (a - b) & 0xFF, int(a < b)
    if op == 3:
        return a & b, 0
    if op == 4:
        return a | b, 0
    if op == 5:
        return a ^ b, 0
    return b, 0  # MOV / LD / ST pass src_2 through


@cocotb.test()
async def alu_exhaustive(dut):
    errors = 0
    for op in range(8):
        for a in range(256):
            for b in range(256):
                dut.op.value = op
                dut.src_1.value = a
                dut.src_2.value = b
                await Timer(1, unit="ns")
                y, c = model(op, a, b)
                got_y = int(dut.dst_val.value)
                got_z = int(dut.z.value)
                got_c = int(dut.c.value)
                if (got_y, got_z, got_c) != (y, int(y == 0), c):
                    errors += 1
                    if errors < 10:
                        dut._log.error(
                            f"op={op} a={a:02X} b={b:02X}: got y={got_y:02X} z={got_z} c={got_c}, "
                            f"want y={y:02X} z={int(y == 0)} c={c}")
    assert errors == 0, f"{errors} mismatches"
