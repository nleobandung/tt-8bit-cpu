// instruction memory, written over SPI
// resets to 0x00 (HALT) so empty slots stop the cpu
module imem #(
    parameter int IMEM_SIZE = 8,
    localparam int AW = $clog2(IMEM_SIZE)
)(
    input  logic          clk,
    input  logic          rst_n,

    input  logic [AW-1:0] pc,
    output logic [7:0]    instruction,

    input  logic          we,
    input  logic [AW-1:0] waddr,
    input  logic [7:0]    wdata
);

    logic [IMEM_SIZE-1:0][7:0] mem;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            mem <= '0;
        end else if (we) begin
            mem[waddr] <= wdata;
        end
    end

    assign instruction = mem[pc];

endmodule
