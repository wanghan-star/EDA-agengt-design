// Small design independent of the course test suite.
module shared_sum (
    input [11:0] a, b, c,
    input sel,
    output [12:0] y
);
    wire [11:0] operand = sel ? b : c;
    assign y = a + operand;
endmodule
