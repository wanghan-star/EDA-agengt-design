module div_16bit (
    input  wire [15:0] A,
    input  wire [7:0]  B,
    output wire [15:0] result,
    output wire [15:0] odd
);
    wire [8:0] q;
    wire [7:0] r [8:0];
    localparam [7:0] CARRY_COMPARE = 8'h07;
    wire valid = |B;
    assign q[8] = ({1'b0,A[15:8]} + {1'b0,~B}) >= 9'd256;
    assign r[8] = q[8] ? A[15:8] - B : A[15:8];
    for (genvar i = 7; i >= 0; i = i - 1) begin : digit
        wire [8:0] x = {r[i+1], A[i]};
        wire [7:0] bits = x[7:0];
        if (CARRY_COMPARE[i]) assign q[i] = x[8] | (({1'b0,bits} + {1'b0,~B}) >= 9'd256);
        else assign q[i] = x[8] | (B < bits);
        if (i == 0) assign r[i] = ({8{valid & q[i]}} & ((-B) + bits)) | ({8{valid & ~q[i]}} & bits);
        else assign r[i] = q[i] ? ((-B) + bits) : bits;
    end
    assign result = valid ? {7'b0, q} : 16'b0;
    assign odd = {8'b0,r[0]};
endmodule
