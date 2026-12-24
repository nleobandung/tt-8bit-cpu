"""Check decode of all 256 instructions."""

import cocotb
from cocotb.triggers import Timer


def decode(insn: int) -> dict[str, int]:
    is_r = insn >> 7 == 0
    is_i = insn >> 6 == 0b10
    is_b = insn >> 6 == 0b11
    op = (insn >> 4) & 7
    halt = insn == 0
    imm = (insn >> 2) & 0xF
    return {
        "halt": int(halt),
        "reg_write": int(is_i or (is_r and op != 7 and not halt)),
        "mem_write": int(is_r and op == 7),
        "mem_to_reg": int(is_r and op == 6),
        "flag_we": int(is_i or (is_r and op not in (0, 6, 7))),
        "branch": int(is_b),
        "cc": (insn >> 4) & 3,
        "alu_op": 1 if is_i else op,
        "alu_src": int(is_i),
        "imm": (imm | 0xF0) if imm & 8 else imm,
    }


@cocotb.test()
async def ctrl_all_encodings(dut):
    errors = 0
    for insn in range(256):
        dut.insn.value = insn
        await Timer(1, unit="ns")
        for sig, want in decode(insn).items():
            # alu_op / alu_src / imm / cc only matter for some formats, but the
            # RTL defines them for every byte, so check them all.
            got = int(getattr(dut, sig).value)
            if got != want:
                errors += 1
                dut._log.error(f"insn={insn:02X} {sig}: got {got}, want {want}")
    assert errors == 0
