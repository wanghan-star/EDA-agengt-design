`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [8:0] p4;
quota_cell dut(.tick(p0), .rst_n(p1), .deposit(p2), .withdraw(p3), .amount(p4));
integer i, j;
reg [31:0] x;
reg [10:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<11; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4} = '1;
  else if (i == 4) {p2, p3, p4} = '0;
  else if (i == 5) {p2, p3, p4} = '1;
  else if (i < 17) {p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 28) {p2, p3, p4} = ~(1'b1 << (i-17));
  else if (i % 97 >= 5) {p2, p3, p4} = v;
  p1 = (i<4 || i==719 || i==1055) ? 0 : 1;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
