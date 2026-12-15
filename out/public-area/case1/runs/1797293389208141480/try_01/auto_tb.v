`timescale 1ps/1ps
module tb;
reg [7:0] p0;
reg [2:0] p1;
barrel_shifter dut(.in(p0), .ctrl(p1));
integer i, j;
reg [31:0] x;
reg [10:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<2048; i=i+1) begin {p0, p1} = i; #10; end
#1; $finish;
end
endmodule
