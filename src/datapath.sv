// single cycle datapath
// state only changes when run_en is high, clear resets pc/regs/flags on RUN
// dbg_addr: 0-3 = r0-r3, 4-7 = dmem
module datapath #(
    parameter int IMEM_SIZE = 8,
    localparam int AW = $clog2(IMEM_SIZE)
)(
    input  logic          clk,
    input  logic          rst_n,

    input  logic          run_en,
    input  logic          clear,
    output logic          halt_req,   // HALT executed or ran off the end

    input  logic          imem_we,
    input  logic [AW-1:0] imem_waddr,
    input  logic [7:0]    imem_wdata,

    input  logic          dmem_we,
    input  logic [1:0]    dmem_waddr,
    input  logic [7:0]    dmem_wdata,

    input  logic [2:0]    dbg_addr,
    output logic [7:0]    dbg_data,

    output logic [AW-1:0] pc_out,
    output logic          flag_z,
    output logic          flag_c
);

    // fetch
    logic [7:0] insn;
    logic       exec;
    logic       taken, overflow;

    assign exec = run_en & ~clear;

    imem #(.IMEM_SIZE(IMEM_SIZE)) u_imem (
        .clk        (clk),
        .rst_n      (rst_n),
        .pc         (pc_out),
        .instruction(insn),
        .we         (imem_we),
        .waddr      (imem_waddr),
        .wdata      (imem_wdata)
    );

    // decode
    logic       halt, reg_write, mem_write, mem_to_reg, flag_we, branch, alu_src;
    logic [1:0] cc;
    logic [2:0] alu_op;
    logic [7:0] imm;

    ctrl_unit u_ctrl (
        .insn      (insn),
        .halt      (halt),
        .reg_write (reg_write),
        .mem_write (mem_write),
        .mem_to_reg(mem_to_reg),
        .flag_we   (flag_we),
        .branch    (branch),
        .cc        (cc),
        .alu_op    (alu_op),
        .alu_src   (alu_src),
        .imm       (imm)
    );

    // register read
    logic [7:0] rd_val, rs_val, wb_val, rf_dbg;

    rf #(.RF_SIZE(4)) u_rf (
        .clk      (clk),
        .rst_n    (rst_n),
        .clear    (clear),
        .rs1      (insn[1:0]),
        .rs2      (insn[3:2]),
        .rs1_val  (rd_val),
        .rs2_val  (rs_val),
        .dbg_addr (dbg_addr[1:0]),
        .dbg_val  (rf_dbg),
        .dst_reg  (insn[1:0]),
        .wr_data  (wb_val),
        .wr_enable(exec & reg_write)
    );

    // execute
    logic [7:0] alu_out;
    logic       alu_z, alu_c;

    alu u_alu (
        .op     (alu_op),
        .src_1  (rd_val),
        .src_2  (alu_src ? imm : rs_val),
        .dst_val(alu_out),
        .z      (alu_z),
        .c      (alu_c)
    );

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            flag_z <= 1'b0;
            flag_c <= 1'b0;
        end else if (clear) begin
            flag_z <= 1'b0;
            flag_c <= 1'b0;
        end else if (exec & flag_we) begin
            flag_z <= alu_z;
            flag_c <= alu_c;
        end
    end

    always_comb begin
        case (cc)
            2'b00:   taken = branch &  flag_z;   // BZ
            2'b01:   taken = branch & ~flag_z;   // BNZ
            2'b10:   taken = branch &  flag_c;   // BC
            default: taken = branch;             // JMP
        endcase
    end

    pc #(.IMEM_SIZE(IMEM_SIZE)) u_pc (
        .clk         (clk),
        .rst_n       (rst_n),
        .clear       (clear),
        .en          (exec & ~halt),
        .branch_taken(taken),
        .branch_pc   (insn[AW-1:0]),
        .pc_out      (pc_out),
        .overflow    (overflow)
    );

    assign halt_req = exec & (halt | overflow);

    // memory
    // ST writes in exec mode, SPI writes in load mode
    logic [7:0] ld_data, dmem_dbg;

    dmem #(.DMEM_SIZE(4)) u_dmem (
        .clk       (clk),
        .rst_n     (rst_n),
        .mem_write (run_en ? (exec & mem_write) : dmem_we),
        .st_address(run_en ? rs_val[1:0]        : dmem_waddr),
        .st_data   (run_en ? rd_val             : dmem_wdata),
        .ld_addr   (rs_val[1:0]),
        .ld_data   (ld_data),
        .dbg_addr  (dbg_addr[1:0]),
        .dbg_data  (dmem_dbg)
    );

    // write back
    assign wb_val   = mem_to_reg ? ld_data : alu_out;
    assign dbg_data = dbg_addr[2] ? dmem_dbg : rf_dbg;

endmodule
