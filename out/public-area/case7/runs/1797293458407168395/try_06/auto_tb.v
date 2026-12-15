`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [63:0] p3;
reg [63:0] p4;
verified_adder_64bit dut(.clk(p0), .rst_n(p1), .i_en(p2), .adda(p3), .addb(p4));
integer i, j;
reg [31:0] x;
reg [128:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<129; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4} = '1;
  else if (i == 4) {p2, p3, p4} = '0;
  else if (i == 5) {p2, p3, p4} = '1;
  else if (i < 135) {p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 264) {p2, p3, p4} = ~(1'b1 << (i-135));
  else if (i % 97 >= 5) {p2, p3, p4} = v;
  p1 = (i<4 || i==719 || i==1055) ? 0 : 1;
  if (i==719) p2 = 1;
  if (i>=800 && i<816) p2 = 0;
  if (i>=816 && i<832) p2 = 1;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
