// ALU. ADD and SUB share one adder (sub = a + ~b + 1).
// c is the carry for ADD, borrow for SUB (1 if a < b), 0 otherwise.
module alu (
    input  logic [2:0] op,
    input  logic [7:0] src_1,   // a: rd value
    input  logic [7:0] src_2,   // b: rs value or immediate

    output logic [7:0] dst_val,
    output logic       z,
    output logic       c
);

    localparam logic [2:0] OP_MOV = 3'b000;
    localparam logic [2:0] OP_ADD = 3'b001;
    localparam logic [2:0] OP_SUB = 3'b010;
    localparam logic [2:0] OP_AND = 3'b011;
    localparam logic [2:0] OP_OR  = 3'b100;
    localparam logic [2:0] OP_XOR = 3'b101;

    logic       sub;
    logic [8:0] sum;

    assign sub = (op == OP_SUB);
    assign sum = {1'b0, src_1} + {1'b0, src_2 ^ {8{sub}}} + {8'b0, sub};

    always_comb begin
        dst_val = src_2;
        c       = 1'b0;
        case (op)
            OP_MOV: dst_val = src_2;
            OP_ADD: begin dst_val = sum[7:0]; c =  sum[8]; end
            OP_SUB: begin dst_val = sum[7:0]; c = ~sum[8]; end
            OP_AND: dst_val = src_1 & src_2;
            OP_OR:  dst_val = src_1 | src_2;
            OP_XOR: dst_val = src_1 ^ src_2;
            default: dst_val = src_2;   // LD, ST (result unused)
        endcase
    end

    assign z = (dst_val == 8'h00);

endmodule
