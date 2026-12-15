`timescale 1ps/1ps
module tb;
reg [8:0] p0;
reg [4:0] p1;
reg [0:0] p2;
line_span dut(.addr(p0), .length_m1(p1), .reverse(p2));
integer i, j;
reg [31:0] x;
reg [14:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<15; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2} = '1;
  else if (i == 4) {p0, p1, p2} = '0;
  else if (i == 5) {p0, p1, p2} = '1;
  else if (i < 21) {p0, p1, p2} = 1'b1 << (i-6);
  else if (i < 36) {p0, p1, p2} = ~(1'b1 << (i-21));
  else if (i % 97 >= 5) {p0, p1, p2} = v;
  #10;
end
#1; $finish;
end
endmodule
