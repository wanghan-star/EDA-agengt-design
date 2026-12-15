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
    wire [W-1:0] mag = sub ? x - y : y + x;
    // For unlike signs a tie selects b. Test zero after truncating the sum.
    wire sign_out = sub ? a[W] : ((x > y ? a[W] : b[W]) & (|mag));
    assign c = {sign_out, mag};
endmodule
