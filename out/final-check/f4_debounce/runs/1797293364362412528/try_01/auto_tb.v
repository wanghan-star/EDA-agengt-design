`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [2:0] p3;
reg [2:0] p4;
switch_bank dut(.scan(p0), .reset_n(p1), .enable(p2), .limit(p3), .raw(p4));
integer i, j;
reg [31:0] x;
reg [6:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 1;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<7; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4} = '1;
  else if (i == 4) {p2, p3, p4} = '0;
  else if (i == 5) {p2, p3, p4} = '1;
  else if (i < 13) {p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 20) {p2, p3, p4} = ~(1'b1 << (i-13));
  else if (i % 97 >= 5) {p2, p3, p4} = v;
  p1 = (i<4 || i==719 || i==1055) ? 0 : 1;
  #5; p0=0; #5; p0=1;
end
#1; $finish;
end
endmodule
