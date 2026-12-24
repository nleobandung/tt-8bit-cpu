## How it works

This is an 8-bit, single-cycle, load/store CPU with 4 general-purpose
registers, Zero and Carry flags, an 8-entry instruction memory and a 4-entry
data memory. It supports `MOV ADD SUB AND OR XOR LD ST`, `ADDI` with a signed
4-bit immediate, and the branches `BZ BNZ BC JMP`. `0x00` is `HALT`.

An SPI slave (mode 0) and a control FSM wrap the CPU. In **load mode** the
master writes instruction and data memory. `RUN` switches to **execute mode**,
and the CPU runs one instruction per clock until it executes `HALT` or runs
past the last instruction. Then it returns to load mode, and the master reads
the registers and data memory back over SPI.

The full ISA and protocol are in `docs/isa.md` in the project repository.

## How to test

Connect an SPI master (e.g. the RP2040 on the demo board): `ui[0]` SCLK,
`ui[1]` CS_N, `ui[2]` MOSI, `uo[0]` MISO. Use mode 0 with SCLK ≤ clk / 16 (3 MHz at a 50 MHz clock).

1. `40 9C 8D 24 51 00`: write a 4-instruction program and a trailing `HALT` at imem
   address 0. Instruction memory keeps old contents until reset, so always end
   with `00`.
2. `80`: RUN.
3. `C0`: poll until bit 6 of the returned byte (halted) is set, or watch `uo[2]`.
4. `C0 00 00 00 00 00 00 00 00`: read r0–r3 and dmem[0–3]. The expected
   result is r0 = 4 and r1 = 7.

Each line is one CS-low transaction.

## External hardware

Any SPI master (microcontroller). `uo[1]` (running), `uo[2]` (halted) and
`uo[7:4]` (PC) can drive LEDs for debugging.
