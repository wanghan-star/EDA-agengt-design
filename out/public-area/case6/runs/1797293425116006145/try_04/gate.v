module LIFObuffer (
    input wire [3:0] dataIn,
    input wire RW,
    input wire EN,
    input wire Rst,
    input wire clk,
    output wire EMPTY,
    output reg FULL,
    output reg [3:0] dataOut
);
    // Each bit marks an occupied slot, starting from the low end.
    reg [3:0] occupied;
    reg [3:0] s0, s1, s2, s3;
    assign EMPTY = !occupied[0];

    always @(posedge clk) begin
        if (EN) begin
            if (Rst) begin
                occupied <= 4'd0;
                dataOut <= 4'd0;
                // FULL is deliberately held on a reset edge, as in the source.
            end else if (RW && occupied[0]) begin
                occupied <= {1'b0, occupied[3:1]};
                FULL <= 1'b0;
                dataOut <= occupied[3] ? s3 :
                           occupied[2] ? s2 :
                           occupied[1] ? s1 :
                           occupied[0] ? s0 : 4'hx;
            end else if (!RW && !occupied[3]) begin
                occupied <= {occupied[2:0], 1'b1};
                FULL <= occupied[2];
                dataOut <= 4'hx;
                // A slot is always overwritten before it can be read.
                if (!occupied[0]) s0 <= dataIn;
                if (occupied[0] && !occupied[1]) s1 <= dataIn;
                if (occupied[1] && !occupied[2]) s2 <= dataIn;
                if (occupied[2] && !occupied[3]) s3 <= dataIn;
            end else begin
                FULL <= occupied[3];
                dataOut <= 4'hx;
            end
        end
    end
endmodule
