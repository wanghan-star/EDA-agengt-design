`timescale 1ps/1ps
module tb;
reg [23:0] p0;
reg [0:0] p1;
reg [1:0] p2;
reg [2:0] p3;
reg [0:0] p4;
fp_rounding dut(.abs_value_i(p0), .sign_i(p1), .round_sticky_bits_i(p2), .rnd_mode_i(p3), .effective_subtraction_i(p4));
integer i, j;
reg [31:0] x;
reg [30:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<31; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2, p3, p4} = '1;
  else if (i == 4) {p0, p1, p2, p3, p4} = '0;
  else if (i == 5) {p0, p1, p2, p3, p4} = '1;
  else if (i < 37) {p0, p1, p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 68) {p0, p1, p2, p3, p4} = ~(1'b1 << (i-37));
  else if (i % 97 >= 5) {p0, p1, p2, p3, p4} = v;
  #10;
end
#1; $finish;
end
endmodule
