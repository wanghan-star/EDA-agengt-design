`timescale 1ps/1ps
module tb;
reg [11:0] p0;
reg [11:0] p1;
reg [0:0] p2;
decimal_total dut(.amount(p0), .fee(p1), .extra(p2));
integer i, j;
reg [31:0] x;
reg [24:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<25; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2} = '1;
  else if (i == 4) {p0, p1, p2} = '0;
  else if (i == 5) {p0, p1, p2} = '1;
  else if (i < 31) {p0, p1, p2} = 1'b1 << (i-6);
  else if (i < 56) {p0, p1, p2} = ~(1'b1 << (i-31));
  else if (i % 97 >= 5) {p0, p1, p2} = v;
  #10;
end
#1; $finish;
end
endmodule
