# ISA Draft (v1): proposal for team review

A small 8-bit, single-cycle, load/store CPU. It has 4 general-purpose
registers, Zero and Carry flags, flag-based conditional branches and jumps,
and a small data memory. All of it fits in one TinyTapeout tile.

## Design philosophy

We are not copying an existing ISA. We start from the capabilities that every
working general-purpose computer provides (the lecture's "what should a
programmer be able to do?" list) and find the cheapest hardware that delivers
each one inside an 8-bit instruction.

| Capability | How we provide it | Cost |
|---|---|---|
| Arithmetic and logic | `ADD SUB AND OR XOR` (+ `ADDI`) | ALU |
| Getting constants in | `ADDI` with a signed 4-bit immediate; registers clear on `RUN` | shares the adder |
| Moving data | `MOV` | one mux input |
| Memory beyond registers | `LD` / `ST`, register-indirect (a load/store architecture) | 4 × 8 FF data memory |
| Decisions (if/else) | `SUB` sets Z and C; `BZ BNZ BC` branch on them | 2 flag FFs |
| Loops | `ADDI r, -1` sets Z, then `BNZ` | free |
| Unconditional control flow | `JMP` | free (cc = 11) |
| A defined end state | `HALT` = `0x00`; memory resets to all `HALT`s | 1 comparator |
| I/O | SPI: load programs **and input data**, start/stop, read registers and memory | SPI slave + FSM |

We left out function calls (`CALL`/`RET`, a stack), interrupts, multiply, and
signed compare. With 8 instruction slots, none of them pays for its area.

### Why flags instead of register-compare branches?

A branch that tests a register has to spend 2 of its 8 bits naming that
register. Branching on flags frees those bits, and that buys three things:
- **4 branch conditions** instead of 2, which includes a true unconditional `JMP`
  for if/else.
- **A 4-bit target**, so imem can grow to 16 entries without changing the
  encoding.
- **Unsigned less-than comes free**: after `SUB`, C = 1 means rd < rs.

The cost is 2 flip-flops (Z, C). There is no pipeline hazard: the flags are
written at the end of one instruction's cycle and read during the next.

## At a glance

| Feature | Choice |
|---|---|
| Registers | 4 × 8-bit, `r0`–`r3`, all general purpose |
| Flags | Z (result == 0), C (carry out / borrow) |
| Instruction memory | 8 × 8-bit FFs (encoding supports 16), written over SPI, resets to `0x00` |
| Data memory | 4 × 8-bit FFs, addressed by `rs[1:0]`. Readable **and writable** over SPI, so the master can preload input data. Keeps its contents across `RUN` |
| Format | 2-address: `rd = rd op rs` |
| Execution | single cycle, 1 instruction per clock |

## Instruction encoding

```
          7   6   5   4   3   2   1   0
        +---+-----------+-------+-------+
R-type  | 0 |   op[2:0] |  rs   |  rd   |   rd = rd op rs
        +---+---+-------+-------+-------+
I-type  | 1   0 |   imm[3:0]    |  rd   |   rd = rd + sext(imm)
        +-------+-------+---------------+
B-type  | 1   1 |  cc   |  target[3:0]  |   if cond(cc): pc = target
        +-------+-------+---------------+
```

`rd` is always in bits [1:0] and `rs` is always in bits [3:2]. The
register-file address ports connect straight to instruction bits, with no
muxes.

### R-type (`0 ooo ss dd`)

| op | Mnemonic | Operation | Flags |
|---|---|---|---|
| 000 | `MOV rd, rs` | rd = rs | unchanged. **`0x00` (`MOV r0, r0`) = `HALT`** |
| 001 | `ADD rd, rs` | rd = rd + rs | Z, C = carry out |
| 010 | `SUB rd, rs` | rd = rd − rs | Z, C = borrow (1 if rd < rs, unsigned) |
| 011 | `AND rd, rs` | rd = rd & rs | Z, C = 0 |
| 100 | `OR  rd, rs` | rd = rd \| rs | Z, C = 0 |
| 101 | `XOR rd, rs` | rd = rd ^ rs | Z, C = 0 |
| 110 | `LD  rd, [rs]` | rd = dmem[rs[1:0]] | unchanged |
| 111 | `ST  rd, [rs]` | dmem[rs[1:0]] = rd | unchanged |

Common idioms: `ADD rd, rd` (shift left by 1), `XOR rd, rd` (clear),
`MOV rN, rN` with N ≠ 0 (`NOP`).

### I-type (`10 iiii dd`)

| Mnemonic | Operation | Flags |
|---|---|---|
| `ADDI rd, imm` | rd = rd + sign_extend(imm[3:0]), imm ∈ [−8, 7] | Z, C = carry out |

### B-type (`11 cc tttt`)

| cc | Mnemonic | Taken when |
|---|---|---|
| 00 | `BZ target` | Z = 1 |
| 01 | `BNZ target` | Z = 0 |
| 10 | `BC target` | C = 1 (after `SUB`: rd < rs) |
| 11 | `JMP target` | always |

`target` is an absolute imem address. With an 8-entry imem, bit 3 must be 0.

### Halting

The CPU returns to load mode with `halted = 1` when it executes `HALT`
(`0x00`) or when the PC would increment past the last imem slot.

## Example programs

**Required-style 4-instruction test**

| Addr | Asm | Hex | After |
|---|---|---|---|
| 0 | `ADDI r0, 7` | `9C` | r0 = 7 |
| 1 | `ADDI r1, 3` | `8D` | r1 = 3 |
| 2 | `SUB r0, r1` | `24` | r0 = 4 |
| 3 | `XOR r1, r0` | `51` | r1 = 7 |
| 4 | `HALT` | `00` | stop |

**Loop + store: multiply 3 × 5, write the result to memory**

| Addr | Asm | Hex | |
|---|---|---|---|
| 0 | `ADDI r1, 3` | `8D` | counter |
| 1 | `ADDI r2, 5` | `96` | addend |
| 2 | `ADD r0, r2` | `18` | loop: r0 += 5 |
| 3 | `ADDI r1, -1` | `BD` | counter−−, sets Z |
| 4 | `BNZ 2` | `D2` | |
| 5 | `ST r0, [r3]` | `7C` | dmem[0] = 15 (r3 = 0) |
| 6 | `HALT` | `00` | |

**If/else: r2 = max(r0, r1)**

| Addr | Asm | Hex | |
|---|---|---|---|
| 0 | `ADDI r0, 6` | `98` | a |
| 1 | `ADDI r1, 4` | `91` | b |
| 2 | `MOV r2, r0` | `02` | |
| 3 | `SUB r2, r1` | `26` | C = (a < b) |
| 4 | `BC 7` | `E7` | |
| 5 | `MOV r2, r0` | `02` | else: r2 = a |
| 6 | `HALT` | `00` | |
| 7 | `MOV r2, r1` | `06` | then: r2 = b, then the PC runs off the end, which halts |

## Decode logic

```
is_r      = ~insn[7]
is_i      = insn[7] & ~insn[6]
is_b      = insn[7] &  insn[6]
op        = insn[6:4]
halt      = (insn == 8'h00)

alu_op    = is_i ? ADD : op
alu_src   = is_i                                  // 1: immediate
reg_write = is_i | (is_r & op != ST & ~halt)
mem_write = is_r & (op == ST)
mem_to_reg= is_r & (op == LD)
flag_we   = is_i | (is_r & op != MOV & op != LD & op != ST)

imm       = {{4{insn[5]}}, insn[5:2]}
rd_addr   = insn[1:0]
rs_addr   = insn[3:2]

taken     = is_b & (cc==00 ? Z : cc==01 ? ~Z : cc==10 ? C : 1)
target    = insn[3:0]
```

## Microarchitecture

```mermaid
flowchart LR
    subgraph SPI["SPI slave (mode 0)"]
        SYNC["2-FF sync + edge detect"] --> SHIFT["shift reg<br/>rx_byte / tx_byte"]
    end
    SHIFT -- rx_byte, rx_valid --> FSM["Control FSM<br/>LOAD / EXEC mode<br/>cmd parser"]
    FSM -- tx_byte --> SHIFT
    FSM -- "we, waddr, wdata" --> IMEM["imem<br/>8 × 8 FF"]
    FSM -- "SPI write (LOAD mode)" --> DMEM
    FSM -- "run_en, clear" --> PC
    PC["PC"] --> IMEM
    IMEM -- insn --> DEC["decode"]
    IMEM -- "rd = insn[1:0]<br/>rs = insn[3:2]" --> RF["regfile<br/>4 × 8"]
    DEC -- imm --> MUX{{"src mux"}}
    RF -- rd_val --> ALU
    RF -- rs_val --> MUX --> ALU["ALU"]
    RF -- "rd_val (st data)" --> DMEM["dmem<br/>4 × 8 FF"]
    RF -- "rs_val[1:0] (addr)" --> DMEM
    ALU -- result --> WB{{"wb mux"}}
    DMEM -- ld data --> WB --> RF
    ALU -- "Z, C" --> FLAGS["flags<br/>Z C"]
    FLAGS --> BR["branch cond"]
    DEC -- "cc, target" --> BR --> PC
    DEC -- halt --> FSM
    RF -- "SPI read port" --> FSM
    DMEM -- "SPI read port" --> FSM
```

The critical path is imem 8:1 mux → decode → RF 4:1 mux → 8-bit add/sub →
result mux → RF. The data-memory read path (RF → dmem 4:1 mux → wb mux) runs
in parallel with the ALU and is shorter. We expect both to be well under the
20 ns cycle, but STA has to confirm it.

## SPI protocol and control FSM

**SPI mode 0** (CPOL = 0, CPHA = 0), MSB first. Keep **SCLK ≤ clk / 16** (3 MHz at 50 MHz),
because the synchronizers add about 3 cycles of latency before MISO updates.

### Command byte (first byte after CS falls)

```
 7 6 | 5 4 | 3   | 2 1 0
 cmd |  -  | sel | addr
```

| cmd | Name | Effect | Following bytes |
|---|---|---|---|
| `00` | `STOP` | Leave exec mode (abort a runaway loop) | ignored |
| `01` | `WRITE` | Leave exec mode. `sel` = 0: imem pointer = `addr`. `sel` = 1: dmem pointer = `addr[1:0]` | each byte → `imem[ptr++]` or `dmem[ptr++]` |
| `10` | `RUN` | Clear regs, flags and PC; clear `halted`; enter exec mode. **dmem is kept** | ignored |
| `11` | `READ` | Read pointer = `addr` (**0–3 = r0–r3, 4–7 = dmem[0–3]**) | MISO returns `[ptr++]` |

Data memory is not cleared by `RUN`, so input preloaded over SPI survives into
the program. To start from a clean data memory, write zeros to it, or pulse
`rst_n`, which resets everything.

CS rising always returns the parser to the "expect command" state.

**imem is only cleared by `rst_n`.** A shorter program written after a longer
one leaves the old instructions behind it, so always end a program with `HALT`
(`00`).

**Poll with `READ` (`0xC0`), not `0x00`.** `0x00` is `STOP`, which would abort
the program. `READ` changes nothing, and its first MISO byte is STATUS. The
`halted` pin (`uo[2]`) can also be watched directly.

**MISO during the command byte is always STATUS:**
`{running, halted, Z, C, pc[3:0]}`.

### Typical master sequence

```
CS↓  0x40 9C 8D 24 51 00          CS↑   # WRITE imem at addr 0 (trailing HALT!)
CS↓  0x48 03 05                   CS↑   # WRITE dmem[0]=3, dmem[1]=5 (optional input)
CS↓  0x80                         CS↑   # RUN
CS↓  0xC0                         CS↑   # poll: READ's first MISO byte is STATUS; wait for bit6 (halted)
CS↓  0xC0 00 00 00 00 00 00 00 00 CS↑   # READ r0..r3, dmem0..3
```

**Input → compute → output example:** multiply two numbers supplied by the
master (dmem[0] × dmem[1]); the result is written to dmem[2].

| Addr | Asm | Hex | |
|---|---|---|---|
| 0 | `LD r1, [r3]` | `6D` | r1 = dmem[0] (r3 = 0): counter |
| 1 | `ADDI r3, 1` | `87` | r3 = 1 |
| 2 | `LD r2, [r3]` | `6E` | r2 = dmem[1]: addend |
| 3 | `ADD r0, r2` | `18` | loop: r0 += r2 |
| 4 | `ADDI r1, -1` | `BD` | counter−−, sets Z |
| 5 | `BNZ 3` | `D3` | |
| 6 | `ADDI r3, 1` | `87` | r3 = 2 |
| 7 | `ST r0, [r3]` | `7C` | dmem[2] = product, then the PC runs off the end, which halts |

Assumes dmem[0] ≥ 1. (A zero counter wraps around to 255 iterations. A
16-entry imem would leave room for a `BZ` guard.)

### Modes

```mermaid
stateDiagram-v2
    [*] --> LOAD
    LOAD --> EXEC: RUN (clear state, pc = 0)
    EXEC --> LOAD: HALT / PC overflow (halted = 1)
    EXEC --> LOAD: STOP or WRITE
```

PC, registers and flags change only in EXEC mode. In LOAD mode, only SPI
writes happen (to imem or dmem). dmem can be written by `ST` in EXEC mode or
by SPI in LOAD mode, never by both at once. That means the write-port mux needs
no arbitration: select by mode.

## Pinout (proposal)

| Pin | Dir | Signal |
|---|---|---|
| `ui[0]` | in | SCLK |
| `ui[1]` | in | CS_N |
| `ui[2]` | in | MOSI |
| `uo[0]` | out | MISO (always driven; we are the only slave) |
| `uo[1]` | out | running |
| `uo[2]` | out | halted |
| `uo[3]` | out | 0 |
| `uo[7:4]` | out | PC (for debug LEDs) |
| `uio[7:0]` | – | unused, `uio_oe = 0` |

## Area estimate

| Block | Flip-flops |
|---|---|
| imem 8 × 8 | 64 |
| regfile 4 × 8 | 32 |
| dmem 4 × 8 | 32 |
| SPI (sync, edge, rx, tx, counter) | ~28 |
| PC, flags, mode, halted, parser state, pointer | ~13 |
| **Total** | **~169** |

That is about 3.4–4.2k µm² of flip-flops. Adding logic brings the estimate to
about 7–8k µm² of the ~18k µm² tile, which still leaves room to grow imem to 16.

## Implementation map

| File | Contents |
|---|---|
| `src/project.v` | `tt_um_nleobandung_cpu8` top level: pins, SPI slave, control FSM, datapath |
| `src/cpu_ctrl.sv` | Load/exec mode FSM + SPI command parser |
| `src/datapath.sv` | Single-cycle datapath, Z/C flags, branch condition, dmem write-port mux |
| `src/ctrl_unit.sv` | Instruction decode |
| `src/alu.sv` | ALU (one shared adder for ADD/SUB/ADDI) |
| `src/rf.sv`, `src/imem.sv`, `src/dmem.sv`, `src/pc.sv` | State elements |
| `src/spi_*.sv` | SPI slave (from the course skeleton, unchanged) |
| `test/isa.py` | Assembler, disassembler, golden model, random program generator |
| `test/unit/` | Per-module cocotb tests |
| `test/test.py` | Full-chip tests over SPI only (also run on the gate-level netlist) |

## Open questions for the team

1. **Imem size: 8 or 16?** The encoding already supports 16, at about +64 FFs.
   More slots make the loop and if/else examples much more comfortable.
2. **Constants:** `ADDI` only reaches −8…7 per instruction. Is that acceptable?
3. **Multi-byte math:** adding `ADC` (add with carry) would allow 16-bit
   arithmetic, a classic 8-bit-CPU feature. It needs an op slot; `MOV` is the
   only candidate.
4. **The spec lists "ADD" and "Addition" separately.** Confirm with the leads
   that it means AND (we support it either way).
