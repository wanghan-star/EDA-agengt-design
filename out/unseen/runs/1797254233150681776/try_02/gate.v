// Small design independent of the course test suite.
module shared_sum (
    input [11:0] a, b, c,
    input sel,
    output [12:0] y
);
    wire [2:0] opt_low_b = a[1:0] + b[1:0];
    wire [2:0] opt_low_c = a[1:0] + c[1:0];
    wire [2:0] opt_low = sel ? opt_low_b : opt_low_c;
    wire [9:0] opt_operand = sel ? b[11:2] : c[11:2];
    wire [10:0] opt_high = a[11:2] + opt_operand + opt_low[2];
    assign y = {opt_high, opt_low[1:0]};
endmodule
