// Small design independent of the course test suite.
module shared_sum (
    input [11:0] a, b, c,
    input sel,
    output [12:0] y
);
    assign y = sel ? (a + b) : (a + c);
endmodule
