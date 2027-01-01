// program counter
// overflow = last slot and not branching, pc holds and the cpu halts
module pc #(
    parameter int IMEM_SIZE = 8,
    localparam int AW = $clog2(IMEM_SIZE)
)(
    input  logic          clk,
    input  logic          rst_n,
    input  logic          clear,
    input  logic          en,

    input  logic          branch_taken,
    input  logic [AW-1:0] branch_pc,

    output logic [AW-1:0] pc_out,
    output logic          overflow
);

    assign overflow = ~branch_taken & (pc_out == AW'(IMEM_SIZE - 1));

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc_out <= '0;
        end else if (clear) begin
            pc_out <= '0;
        end else if (en & ~overflow) begin
            pc_out <= branch_taken ? branch_pc : pc_out + AW'(1);
        end
    end

endmodule
