`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [11:0] p4;
pulse_length dut(.clock_i(p0), .reset_n(p1), .arm(p2), .pin(p3), .limit(p4));
integer i, j;
reg [31:0] x;
reg [13:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<14; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4} = '1;
  else if (i == 4) {p2, p3, p4} = '0;
  else if (i == 5) {p2, p3, p4} = '1;
  else if (i < 20) {p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 34) {p2, p3, p4} = ~(1'b1 << (i-20));
  else if (i % 97 >= 5) {p2, p3, p4} = v;
  p1 = (i<4 || i==719 || i==1055) ? 0 : 1;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
