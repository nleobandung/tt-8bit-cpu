![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# 8-bit Load/Store CPU with SPI Loader

An 8-bit, single-cycle CPU designed from ISA to GDSII to fit one TinyTapeout
tile (161 × 111.5 µm). A microcontroller loads programs and input data over
SPI, starts execution, and reads registers and data memory back over SPI.

- 4 general-purpose 8-bit registers, Zero and Carry flags
- `MOV ADD SUB AND OR XOR`, `ADDI` (signed 4-bit immediate)
- `LD` / `ST` (load/store architecture, register-indirect addressing)
- Conditional branches `BZ BNZ BC` plus `JMP`, enough for loops and if/else
- 8-entry instruction memory and 4-entry data memory, both written over SPI
- Self-terminating programs: `0x00` is `HALT`, and memory resets to all `HALT`s

Full specification: **[docs/isa.md](docs/isa.md)**.

## Architecture

```mermaid
flowchart LR
    MCU(["Microcontroller<br/>(SPI master)"]) <-- "SCLK CS_N MOSI / MISO" --> SPI
    subgraph chip["tt_um_nleobandung_cpu8"]
        SPI["SPI slave<br/>2-FF sync + edge detect<br/>shift register"] -- "rx_byte / rx_valid" --> CTRL["cpu_ctrl<br/>LOAD / EXEC mode FSM<br/>command parser"]
        CTRL -- "tx_byte (status / data)" --> SPI
        CTRL -- "SPI writes" --> IMEM["imem 8×8"]
        CTRL -- "SPI writes" --> DMEM["dmem 4×8"]
        CTRL -- "run_en, clear" --> PC
        PC["PC"] --> IMEM
        IMEM -- insn --> DEC["ctrl_unit<br/>decode"]
        IMEM -- "rd=insn[1:0], rs=insn[3:2]" --> RF["regfile 4×8"]
        RF -- rd --> ALU["ALU"]
        RF -- rs --> MUX{{"rs / imm"}} --> ALU
        DEC -- imm --> MUX
        RF -- "rs[1:0] addr, rd data" --> DMEM
        ALU --> WB{{"wb mux"}}
        DMEM -- "ld data" --> WB --> RF
        ALU -- "Z, C" --> FL["flags"] --> BR["branch cond"] --> PC
        DEC -- "cc, target" --> BR
        RF -. "SPI readback" .-> CTRL
        DMEM -. "SPI readback" .-> CTRL
    end
```

Every instruction completes in one clock cycle. The register addresses come
straight from fixed instruction bits (rd = `[1:0]`, rs = `[3:2]` in every
format), so there are no muxes on the register-file address ports.

## ISA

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

| Encoding | Instruction | Operation | Flags |
|---|---|---|---|
| `0 000 ss dd` | `MOV rd, rs` | rd = rs | – |
| `0 001 ss dd` | `ADD rd, rs` | rd = rd + rs | Z, C = carry |
| `0 010 ss dd` | `SUB rd, rs` | rd = rd − rs | Z, C = borrow (rd < rs) |
| `0 011 ss dd` | `AND rd, rs` | rd = rd & rs | Z, C = 0 |
| `0 100 ss dd` | `OR rd, rs` | rd = rd \| rs | Z, C = 0 |
| `0 101 ss dd` | `XOR rd, rs` | rd = rd ^ rs | Z, C = 0 |
| `0 110 ss dd` | `LD rd, [rs]` | rd = dmem[rs] | – |
| `0 111 ss dd` | `ST rd, [rs]` | dmem[rs] = rd | – |
| `10 iiii dd` | `ADDI rd, imm` | rd = rd + sext(imm), −8…7 | Z, C = carry |
| `11 00 tttt` | `BZ t` | if Z: pc = t | – |
| `11 01 tttt` | `BNZ t` | if !Z: pc = t | – |
| `11 10 tttt` | `BC t` | if C: pc = t | – |
| `11 11 tttt` | `JMP t` | pc = t | – |
| `0x00` | `HALT` | stop, return to load mode | – |

The CPU also halts if the PC would run past the last instruction slot.

**Design choices** (details in [docs/isa.md](docs/isa.md#design-philosophy)):
- **Flags instead of register-compare branches.** Branches don't need a
  register field, which frees bits for 4 conditions (including `JMP`) and a
  4-bit target. Unsigned less-than comes free from `SUB`'s borrow. The cost is
  2 flip-flops.
- **Load/store with SPI-writable data memory.** The microcontroller can supply
  input data, so the chip runs a real input → compute → output loop.
- **One shared adder** serves `ADD`, `SUB` and `ADDI`.

### Example: multiply two inputs from data memory

```
      LD   r1, [r3]     ; 6D  r1 = dmem[0]
      ADDI r3, 1        ; 87
      LD   r2, [r3]     ; 6E  r2 = dmem[1]
loop: ADD  r0, r2       ; 18
      ADDI r1, -1       ; BD
      BNZ  loop         ; D3
      ADDI r3, 1        ; 87
      ST   r0, [r3]     ; 7C  dmem[2] = product, then runs off the end -> halt
```

## SPI interface

SPI mode 0, MSB first, **SCLK ≤ clk/16** (3 MHz at 50 MHz). The first byte of each CS-low
transaction is a command. MISO returns STATUS
`{running, halted, Z, C, pc[3:0]}` during that byte.

| Command | Meaning | Following bytes |
|---|---|---|
| `0x00` | STOP (abort execution) | – |
| `0x40 \| a` | WRITE imem from address `a` | instruction bytes (imem keeps old contents: end programs with `00`) |
| `0x48 \| a` | WRITE dmem from address `a` | data bytes |
| `0x80` | RUN (clear regs/flags/PC, keep dmem) | – |
| `0xC0 \| a` | READ from `a` (0–3 = r0–r3, 4–7 = dmem) | MISO returns data |

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| `ui[0]` | SCLK | `uo[0]` | MISO |
| `ui[1]` | CS_N | `uo[1]` | running |
| `ui[2]` | MOSI | `uo[2]` | halted |
| | | `uo[7:4]` | PC |

### Why must the system clock be faster than SCLK?

The SPI signals come from another clock domain, so each one goes through a
2-flip-flop synchronizer, and SCLK edges are found by comparing consecutive
samples. Two limits follow (measured in `test/unit/test_spi_slave.py`,
`spi_speed_sweep`):

| clk / SCLK | Master → chip (MOSI) | Chip → master (MISO) |
|---|---|---|
| 2–5 | ok | **fails** |
| 6 and up | ok | ok |

- **Detecting edges (MOSI): clk ≥ 2 × SCLK.** Every SCLK high and low phase
  must last at least one `clk` period, or the synchronizer can miss it
  entirely (the Nyquist limit for sampling SCLK).
- **Responding in time (MISO): about clk ≥ 6 × SCLK.** The slave only notices a
  falling SCLK edge about 3 `clk` cycles later (2 sync flops plus 1 edge-detect
  flop), and only then shifts out the next bit. The master samples that bit
  half an SCLK period later, so half an SCLK period must be longer than about
  3 `clk` cycles.

The sweep is zero-delay. On silicon, the MISO bit also has to cross the
TinyTapeout output mux, the pad and the board before the master's setup window,
so we **specify SCLK ≤ clk/16**. That leaves about 100 ns of slack after the 3-cycle
response. The system tests run at clk/16 and sample MISO 30 ns early to model
those delays. 3 MHz still loads a full program in about 30 µs.

## Verification

| Level | Test | What it checks |
|---|---|---|
| Golden model | [test/isa.py](test/isa.py) | Assembler, disassembler, instruction-level simulator. This is the executable spec |
| ALU | `test/unit/test_alu.py` | All 8 ops × all 65,536 operand pairs: result, Z, C |
| Decode | `test/unit/test_ctrl_unit.py` | All 256 instruction bytes |
| Register file, PC | `test/unit/test_rf.py`, `test_pc.py` | Random reads and writes, clear priority, branch, overflow |
| Datapath | `test/unit/test_datapath.py` | Example programs plus 300 random programs vs. the model: regs, dmem, flags, PC and **exact cycle count** |
| SPI slave | `test/unit/test_spi_slave.py` | Full-duplex multi-byte transfers with unrelated clocks and random phase; speed sweep |
| Full chip | [test/test.py](test/test.py) | **SPI pins only**: examples, random 4-instruction programs with the required ops, 40 random programs, STOP/abort, WRITE at an offset, dmem kept across RUN. Also runs on the gate-level netlist in CI |

Random programs use only forward branches, so they always terminate. A
deliberately planted ALU bug (inverted borrow) fails 3 of the 7 full-chip tests.

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r test/requirements.txt
cd test && make          # full-chip SPI tests  (results.xml, tb.fst)
cd unit && make          # all unit tests       (make alu, make datapath, ...)
python ../isa.py prog.s  # assemble + simulate a program
```

## Physical design (PnR & STA)

Hardened on Sky130A (`sky130_fd_sc_hd`) for a single 1×1 Tiny Tapeout tile
(17,954.7 µm² die / 16,493.3 µm² core) via the LibreLane `gds` GitHub Action
at a 50 MHz target clock (20 ns period).

| Metric | Value |
|---|---|
| Utilization / std-cell area | 82.8% / 13,656.8 µm² (core 16,493.3 µm²) |
| Standard cells / flip-flops | 1,554 cells / 171 FFs |
| Worst setup slack (SS corner) | 8.435 ns (`max_ss_100C_1v60`) |
| Worst hold slack (FF corner) | 0.117 ns (`min_ff_n40C_1v95`) |
| Setup WNS / TNS | 0 ns / 0 ns (all corners) |
| Hold WNS / TNS / violations | 0 ns / 0 ns / 0 (all corners) |
| Max frequency = 1 / (20 ns − worst setup slack) | ~86.5 MHz (≥ 50 MHz target met) |
| Hold buffers inserted | 91 (`timing_repair_buffer`: 1,641.57 µm²) |
| Power (total / internal / switching / leakage) | 1.28 mW (0.940 mW / 0.335 mW / 0.015 µW) |
| Violations (overall / antenna / cap / fanout / slew) | 0 / 0 / 0 / 1 / 337 (slew in SS corner only) |

### Timing & layout notes

- **Critical path:** `_1850_` → `_1829_` in `max_ss_100C_1v60` (`8.435 ns` slack, `0` setup/hold violations across all corners).
- **DRC caveats:** Overall `design__violations` is `0`, though OpenSTA/OpenRCX reports `1` max-fanout violation and `337` max-slew violations in the SS corner.
- **Hold buffers:** `91` hold buffers were inserted across short register-to-register paths (worst clock skew `-0.477 ns` at `max_ss_100C_1v60`, `-0.337 ns` at `min_ff_n40C_1v95`).

### Layout (ALU and instruction memory)
(overview and net-tree highlights)

The Tiny Tapeout 3D/GDS viewer exports flattened net-tree IDs (such as
`5602`, `3004`, and `3326`) rather than Verilog module hierarchy paths
(`u_cpu.u_alu`, `u_cpu.u_imem`), so the captures below document the full
die alongside three high-area routed signal trees:

| View | Capture |
|---|---|
| Full tile overview | ![Full die layout overview](docs/overview.png) |
| Tree `5602` highlight | ![Layout with Tree 5602 highlighted](docs/5602.png) |
| Tree `3004` highlight | ![Layout with Tree 3004 highlighted](docs/3004.png) |
| Tree `3326` highlight | ![Layout with Tree 3326 highlighted](docs/3326.png) |


## Resources

- [Capstone ISA specification](docs/isa.md)
- [TinyTapeout FAQ](https://tinytapeout.com/faq/)
- [Build your design locally](https://www.tinytapeout.com/guides/local-hardening/)
