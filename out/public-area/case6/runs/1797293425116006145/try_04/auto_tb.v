`timescale 1ps/1ps
module tb;
reg [3:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [0:0] p4;
LIFObuffer dut(.dataIn(p0), .RW(p1), .EN(p2), .Rst(p3), .clk(p4));
integer i, j;
reg [31:0] x;
reg [5:0] v;
initial begin
x = 32'hDEADBEEF;
p4 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<6; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2} = '1;
  else if (i == 4) {p0, p1, p2} = '0;
  else if (i == 5) {p0, p1, p2} = '1;
  else if (i < 12) {p0, p1, p2} = 1'b1 << (i-6);
  else if (i < 18) {p0, p1, p2} = ~(1'b1 << (i-12));
  else if (i % 97 >= 5) {p0, p1, p2} = v;
  p3 = (i<4 || i==719 || i==1055) ? 1 : 0;
  if (i==719) p2 = 1;
  if (i>=800 && i<816) p2 = 0;
  if (i>=816 && i<832) p2 = 1;
  #5; p4=1; #5; p4=0;
end
#1; $finish;
end
endmodule
