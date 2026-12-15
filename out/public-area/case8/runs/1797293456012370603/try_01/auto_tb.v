`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [7:0] p2;
reg [7:0] p3;
reg [0:0] p4;
reg [0:0] p5;
reg [0:0] p6;
verified_radix2_div dut(.clk(p0), .rst(p1), .dividend(p2), .divisor(p3), .sign(p4), .opn_valid(p5), .res_ready(p6));
integer i, j;
reg [31:0] x;
reg [18:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<19; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4, p5, p6} = '1;
  else if (i == 4) {p2, p3, p4, p5, p6} = '0;
  else if (i == 5) {p2, p3, p4, p5, p6} = '1;
  else if (i < 25) {p2, p3, p4, p5, p6} = 1'b1 << (i-6);
  else if (i < 44) {p2, p3, p4, p5, p6} = ~(1'b1 << (i-25));
  else if (i % 97 >= 5) {p2, p3, p4, p5, p6} = v;
  p1 = (i<4 || i==719 || i==1055) ? 1 : 0;
  if (i==719) p5 = 1;
  if (i>=800 && i<816) p5 = 0;
  if (i>=816 && i<832) p5 = 1;
  if (i==719) p6 = 1;
  if (i>=800 && i<816) p6 = 0;
  if (i>=816 && i<832) p6 = 1;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
