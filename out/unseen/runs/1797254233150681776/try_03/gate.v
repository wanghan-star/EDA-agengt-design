// Small design independent of the course test suite.
module shared_sum (
    input [11:0] a, b, c,
    input sel,
    output [12:0] y
);
    wire [4:0] opt_low_b = a[3:0] + b[3:0];
    wire [4:0] opt_low_c = a[3:0] + c[3:0];
    wire [4:0] opt_low = sel ? opt_low_b : opt_low_c;
    wire [7:0] opt_operand = sel ? b[11:4] : c[11:4];
    wire [8:0] opt_high = a[11:4] + opt_operand + opt_low[4];
    assign y = {opt_high, opt_low[3:0]};
endmodule
