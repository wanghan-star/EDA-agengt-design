module div_16bit (
    input  wire [15:0] A,
    input  wire [7:0]  B,
    output wire [15:0] result,
    output wire [15:0] odd
);
    wire [8:0] q;
    wire [7:0] r [0:9];
    wire valid = |B;
    // The first trial is A[15:8]. Each later trial appends one lower bit.
    assign r[9] = {1'b0, A[15:9]};
    for (genvar i = 8; i >= 0; i = i - 1) begin : digit
        wire [8:0] x = {r[i+1], A[i]};
        wire [7:0] bits = x[7:0];
        // Carry of bits + (255 - B) tests strict >, including the equality boundary.
        assign q[i] = x[8] | (({1'b0,bits} + {1'b0,~B}) >= 9'd256);
        assign r[i] = q[i] ? (bits + (-B)) : bits;
    end
    assign result = valid ? {7'b0, q} : 16'b0;
    assign odd = valid ? {8'b0, r[0]} : 16'b0;
endmodule
