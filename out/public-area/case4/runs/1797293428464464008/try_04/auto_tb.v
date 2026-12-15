`timescale 1ps/1ps
module tb;
reg [15:0] p0;
reg [7:0] p1;
div_16bit dut(.A(p0), .B(p1));
integer i, j;
reg [31:0] x;
reg [23:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<24; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1} = '1;
  else if (i == 4) {p0, p1} = '0;
  else if (i == 5) {p0, p1} = '1;
  else if (i < 30) {p0, p1} = 1'b1 << (i-6);
  else if (i < 54) {p0, p1} = ~(1'b1 << (i-30));
  else if (i % 97 >= 5) {p0, p1} = v;
  #10;
end
#1; $finish;
end
endmodule
