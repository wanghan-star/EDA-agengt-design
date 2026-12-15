module fixed_point_subtractor #(
    parameter Q = 15,
    parameter N = 32
) (
    input wire [N-1:0] a,
    input wire [N-1:0] b,
    output wire [N-1:0] c
);
    localparam W = N - 1;
    wire [W-1:0] x = a[W-1:0];
    wire [W-1:0] y = b[W-1:0];
    wire sub = a[W] == b[W];
    wire [W-1:0] sum = x + y;
    wire [W-1:0] mag = sub ? x - y : sum;
    // A zero sum requires x[i] ^ y[i] == carry_in[i] at each bit.
    // When this holds the next carry equals x[i] | y[i].
    // Check the whole chain in parallel, dropping the overflow bit.
    wire nonzero = (x ^ y) != ((x | y) << 1);
    wire sign_out = sub ? a[W] : ((x > y ? a[W] : b[W]) & nonzero);
    assign c = {sign_out, mag};
endmodule
