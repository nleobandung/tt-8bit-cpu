// load/exec mode fsm + spi command parser
// first byte of a transaction is the command: cmd[7:6], sel[3], addr[2:0]
//   00 STOP, 01 WRITE (sel: 0 imem, 1 dmem), 10 RUN, 11 READ
// status byte = {running, halted, Z, C, pc}
module cpu_ctrl #(
    parameter int IMEM_SIZE = 8,
    localparam int AW = $clog2(IMEM_SIZE),
    localparam int PW = (AW > 3) ? AW : 3
)(
    input  logic          clk,
    input  logic          rst_n,

    // SPI slave
    input  logic          cs_active,   // CS low (synchronized)
    input  logic [7:0]    rx_byte,
    input  logic          rx_valid,
    output logic [7:0]    tx_byte,

    // datapath
    output logic          run_en,
    output logic          clear,
    input  logic          halt_req,

    output logic          imem_we,
    output logic [AW-1:0] imem_waddr,
    output logic [7:0]    imem_wdata,

    output logic          dmem_we,
    output logic [1:0]    dmem_waddr,
    output logic [7:0]    dmem_wdata,

    output logic [2:0]    dbg_addr,
    input  logic [7:0]    dbg_data,

    input  logic [AW-1:0] pc,
    input  logic          flag_z,
    input  logic          flag_c,

    output logic          halted
);

    typedef enum logic [2:0] {
        S_CMD     = 3'd0,
        S_WRITE_I = 3'd1,
        S_WRITE_D = 3'd2,
        S_READ    = 3'd3,
        S_IGNORE  = 3'd4
    } state_t;

    localparam logic [1:0] CMD_STOP  = 2'b00;
    localparam logic [1:0] CMD_WRITE = 2'b01;
    localparam logic [1:0] CMD_RUN   = 2'b10;
    localparam logic [1:0] CMD_READ  = 2'b11;

    state_t     state;
    logic [PW-1:0] ptr;

    // mode + parser
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state  <= S_CMD;
            ptr    <= '0;
            run_en <= 1'b0;
            clear  <= 1'b0;
            halted <= 1'b0;
        end else begin
            clear <= 1'b0;

            // halt from the cpu
            if (run_en && halt_req) begin
                run_en <= 1'b0;
                halted <= 1'b1;
            end

            if (rx_valid) begin
                case (state)
                    S_CMD: begin
                        ptr <= PW'(rx_byte[2:0]);
                        case (rx_byte[7:6])
                            CMD_STOP: begin
                                run_en <= 1'b0;
                                state  <= S_IGNORE;
                            end
                            CMD_WRITE: begin
                                run_en <= 1'b0;
                                if (rx_byte[3]) state <= S_WRITE_D;
                                else            state <= S_WRITE_I;
                            end
                            CMD_RUN: begin
                                clear  <= 1'b1;
                                run_en <= 1'b1;
                                halted <= 1'b0;
                                state  <= S_IGNORE;
                            end
                            CMD_READ: begin
                                state <= S_READ;
                            end
                            default: ;
                        endcase
                    end
                    S_WRITE_I, S_WRITE_D, S_READ: ptr <= ptr + PW'(1);
                    default: ;
                endcase
            end

            // cs high, next byte is a new command
            if (!cs_active) state <= S_CMD;
        end
    end

    // SPI-side memory ports
    // rx_byte is stable while rx_valid is high
    assign imem_we    = rx_valid & (state == S_WRITE_I);
    assign imem_waddr = ptr[AW-1:0];
    assign imem_wdata = rx_byte;

    assign dmem_we    = rx_valid & (state == S_WRITE_D);
    assign dmem_waddr = ptr[1:0];
    assign dmem_wdata = rx_byte;

    assign dbg_addr = ptr[2:0];

    // MISO data
    logic [3:0] pc4;
    assign pc4 = 4'(pc);

    assign tx_byte = (state == S_READ) ? dbg_data
                                       : {run_en, halted, flag_z, flag_c, pc4};

endmodule
