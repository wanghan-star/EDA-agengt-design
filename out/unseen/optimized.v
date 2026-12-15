// Small design independent of the course test suite.
module shared_sum (
    input [11:0] a, b, c,
    input sel,
    output [12:0] y
);
    wire [6:0] opt_low_b = a[5:0] + b[5:0];
    wire [6:0] opt_low_c = a[5:0] + c[5:0];
    wire [6:0] opt_low = sel ? opt_low_b : opt_low_c;
    wire [5:0] opt_operand = sel ? b[11:6] : c[11:6];
    wire [6:0] opt_high = a[11:6] + opt_operand + opt_low[6];
    assign y = {opt_high, opt_low[5:0]};
endmodule
