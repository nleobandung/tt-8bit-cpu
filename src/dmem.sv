// data memory
// write port is shared between ST and SPI (muxed in datapath)
// not cleared on RUN so inputs can be preloaded over SPI
module dmem #(
    parameter int DMEM_SIZE = 4,
    localparam int AW = $clog2(DMEM_SIZE)
)(
    input  logic          clk,
    input  logic          rst_n,

    input  logic          mem_write,
    input  logic [AW-1:0] st_address,
    input  logic [7:0]    st_data,

    input  logic [AW-1:0] ld_addr,
    output logic [7:0]    ld_data,

    input  logic [AW-1:0] dbg_addr,
    output logic [7:0]    dbg_data
);

    logic [DMEM_SIZE-1:0][7:0] mem;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            mem <= '0;
        end else if (mem_write) begin
            mem[st_address] <= st_data;
        end
    end

    assign ld_data  = mem[ld_addr];
    assign dbg_data = mem[dbg_addr];

endmodule
