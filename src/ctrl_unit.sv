// instruction decode, encoding in docs/isa.md
//   0 ooo ss dd  R-type
//   10 iiii dd   ADDI
//   11 cc tttt   branch
module ctrl_unit (
    input  logic [7:0] insn,

    output logic       halt,         // insn == 0x00
    output logic       reg_write,    // write rd
    output logic       mem_write,    // ST
    output logic       mem_to_reg,   // LD
    output logic       flag_we,      // update Z/C
    output logic       branch,       // B-type
    output logic [1:0] cc,           // branch condition
    output logic [2:0] alu_op,
    output logic       alu_src,      // 1: immediate as ALU src_2
    output logic [7:0] imm           // sign-extended 4-bit immediate
);

    localparam logic [2:0] OP_MOV = 3'b000;
    localparam logic [2:0] OP_ADD = 3'b001;
    localparam logic [2:0] OP_LD  = 3'b110;
    localparam logic [2:0] OP_ST  = 3'b111;

    logic       is_r, is_i;
    logic [2:0] op;

    assign op     = insn[6:4];
    assign is_r   = ~insn[7];
    assign is_i   =  insn[7] & ~insn[6];
    assign branch =  insn[7] &  insn[6];
    assign halt   = (insn == 8'h00);

    assign alu_op     = is_i ? OP_ADD : op;
    assign alu_src    = is_i;
    assign reg_write  = is_i | (is_r & (op != OP_ST) & ~halt);
    assign mem_write  = is_r & (op == OP_ST);
    assign mem_to_reg = is_r & (op == OP_LD);
    assign flag_we    = is_i | (is_r & (op != OP_MOV) & (op != OP_LD) & (op != OP_ST));

    assign cc  = insn[5:4];
    assign imm = {{4{insn[5]}}, insn[5:2]};

endmodule
