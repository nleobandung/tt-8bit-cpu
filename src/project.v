/*
 * Copyright (c) 2026 nleobandung
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

module tt_um_nleobandung_cpu8 (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  localparam IMEM_SIZE = 8;
  localparam AW = $clog2(IMEM_SIZE);

  // SPI slave
  wire       miso, cs_active;
  wire [7:0] rx_byte, tx_byte;
  wire       rx_valid;

  spi_slave u_spi (
      .clk        (clk),
      .rst_n      (rst_n),
      .sclk       (ui_in[0]),
      .cs_n       (ui_in[1]),
      .mosi       (ui_in[2]),
      .tx_byte    (tx_byte),
      .miso       (miso),
      .miso_enable(cs_active),
      .rx_byte    (rx_byte),
      .rx_valid   (rx_valid)
  );

  // control FSM
  wire          run_en, clear, halt_req, halted;
  wire          imem_we, dmem_we;
  wire [AW-1:0] imem_waddr, pc;
  wire [1:0]    dmem_waddr;
  wire [7:0]    imem_wdata, dmem_wdata, dbg_data;
  wire [2:0]    dbg_addr;
  wire          flag_z, flag_c;

  cpu_ctrl #(.IMEM_SIZE(IMEM_SIZE)) u_ctrl (
      .clk       (clk),
      .rst_n     (rst_n),
      .cs_active (cs_active),
      .rx_byte   (rx_byte),
      .rx_valid  (rx_valid),
      .tx_byte   (tx_byte),
      .run_en    (run_en),
      .clear     (clear),
      .halt_req  (halt_req),
      .imem_we   (imem_we),
      .imem_waddr(imem_waddr),
      .imem_wdata(imem_wdata),
      .dmem_we   (dmem_we),
      .dmem_waddr(dmem_waddr),
      .dmem_wdata(dmem_wdata),
      .dbg_addr  (dbg_addr),
      .dbg_data  (dbg_data),
      .pc        (pc),
      .flag_z    (flag_z),
      .flag_c    (flag_c),
      .halted    (halted)
  );

  // CPU
  datapath #(.IMEM_SIZE(IMEM_SIZE)) u_cpu (
      .clk       (clk),
      .rst_n     (rst_n),
      .run_en    (run_en),
      .clear     (clear),
      .halt_req  (halt_req),
      .imem_we   (imem_we),
      .imem_waddr(imem_waddr),
      .imem_wdata(imem_wdata),
      .dmem_we   (dmem_we),
      .dmem_waddr(dmem_waddr),
      .dmem_wdata(dmem_wdata),
      .dbg_addr  (dbg_addr),
      .dbg_data  (dbg_data),
      .pc_out    (pc),
      .flag_z    (flag_z),
      .flag_c    (flag_c)
  );

  // pins
  wire [3:0] pc4;
  generate
    if (AW < 4) begin : g_pc_pad
      assign pc4 = {{(4-AW){1'b0}}, pc};
    end else begin : g_pc_full
      assign pc4 = pc[3:0];
    end
  endgenerate

  assign uo_out  = {pc4, 1'b0, halted, run_en, miso};
  assign uio_out = 8'h00;
  assign uio_oe  = 8'h00;

  wire _unused = &{ena, ui_in[7:3], uio_in, 1'b0};

endmodule
