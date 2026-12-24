// register file, 2 read ports + 1 for SPI readback
// clear zeroes everything on RUN
module rf #(
    parameter int RF_SIZE = 4,
    localparam int AW = $clog2(RF_SIZE)
)(
    input  logic          clk,
    input  logic          rst_n,
    input  logic          clear,

    input  logic [AW-1:0] rs1,        // rd field: read port A
    input  logic [AW-1:0] rs2,        // rs field: read port B
    output logic [7:0]    rs1_val,
    output logic [7:0]    rs2_val,

    input  logic [AW-1:0] dbg_addr,   // SPI readback port
    output logic [7:0]    dbg_val,

    input  logic [AW-1:0] dst_reg,
    input  logic [7:0]    wr_data,
    input  logic          wr_enable
);

    logic [RF_SIZE-1:0][7:0] regs;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            regs <= '0;
        end else if (clear) begin
            regs <= '0;
        end else if (wr_enable) begin
            regs[dst_reg] <= wr_data;
        end
    end

    assign rs1_val = regs[rs1];
    assign rs2_val = regs[rs2];
    assign dbg_val = regs[dbg_addr];

endmodule
