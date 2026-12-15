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
    wire [W-1:0] sum = y+x;
    wire [W-1:0] mag = sub ? x-y : sum;
    localparam K = W > 20 ? 20 : W-1;
    // If the low sum is zero, the carry into bit K equals (x | y)[K-1].
    wire nonzero;
    generate
        if (W > 1) begin
            assign nonzero = (|mag[K-1:0]) |
                   ((x[W-1:K] ^ y[W-1:K]) != (x[W-2:K-1] | y[W-2:K-1]));
        end else begin
            assign nonzero = |mag;
        end
    endgenerate
    wire gt = (x != y) & (x >= y);
    wire sign_out = (a[W]&b[W]) | ((gt ? a[W]:b[W]) & nonzero);
    assign c = {sign_out, mag};
endmodule
