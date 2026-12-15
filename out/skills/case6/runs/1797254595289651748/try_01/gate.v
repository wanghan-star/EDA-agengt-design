module LIFObuffer (
    input [3:0] dataIn,
    input RW,
    input EN,
    input Rst,
    input clk,
    output reg EMPTY,
    output reg FULL,
    output reg [3:0] dataOut
);

    reg [3:0] s0, s1, s2, s3;
    reg [3:0] occ;          // 低位连续 1 表示占用槽数，0 为空，4'hF 为满
    reg [2:0] SP;           // 保留原 SP 语义用于边界译码
    integer i;

    always @ (posedge clk) begin
        if (EN == 0) begin
            // 保持所有状态
        end else begin
            if (Rst == 1) begin
                SP = 3'd4;
                EMPTY = SP[2];
                dataOut = 4'h0;
                occ = 4'b0000;
                s0 = 4'h0;
                s1 = 4'h0;
                s2 = 4'h0;
                s3 = 4'h0;
            end else if (Rst == 0) begin
                FULL = SP ? 0 : 1;
                EMPTY = SP[2];
                dataOut = 4'hx;

                if (FULL == 1'b0 && RW == 1'b0) begin
                    // 压栈：SP--，写入新 SP 位置
                    SP = SP - 1'b1;
                    FULL = SP ? 0 : 1;
                    EMPTY = SP[2];
                    case (SP)
                        3'd0: s0 = dataIn;
                        3'd1: s1 = dataIn;
                        3'd2: s2 = dataIn;
                        3'd3: s3 = dataIn;
                        default: ;
                    endcase
                    case (SP)
                        3'd0: occ = 4'b1000;
                        3'd1: occ = 4'b1100;
                        3'd2: occ = 4'b1110;
                        3'd3: occ = 4'b1111;
                        default: ;
                    endcase
                end else if (EMPTY == 1'b0 && RW == 1'b1) begin
                    // 弹栈：读 SP 位置，清零该槽，SP++
                    case (SP)
                        3'd0: begin dataOut = s0; s0 = 4'h0; end
                        3'd1: begin dataOut = s1; s1 = 4'h0; end
                        3'd2: begin dataOut = s2; s2 = 4'h0; end
                        3'd3: begin dataOut = s3; s3 = 4'h0; end
                        default: dataOut = 4'hx;
                    endcase
                    SP = SP + 1;
                    FULL = SP ? 0 : 1;
                    EMPTY = SP[2];
                    case (SP)
                        3'd0: occ = 4'b1000;
                        3'd1: occ = 4'b1100;
                        3'd2: occ = 4'b1110;
                        3'd3: occ = 4'b1111;
                        3'd4: occ = 4'b0000;
                        default: ;
                    endcase
                end else begin
                    // 空弹或满压：保持
                end
            end else begin
                // 不可达
            end
        end
    end

endmodule
