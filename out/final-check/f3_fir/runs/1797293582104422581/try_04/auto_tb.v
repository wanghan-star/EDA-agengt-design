`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [0:0] p4;
reg [7:0] p5;
smooth_window dut(.clk(p0), .rst(p1), .clear(p2), .take(p3), .weighted(p4), .x(p5));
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
  if (i < 4) {p2, p3, p4, p5} = '1;
  else if (i == 4) {p2, p3, p4, p5} = '0;
  else if (i == 5) {p2, p3, p4, p5} = '1;
  else if (i < 17) {p2, p3, p4, p5} = 1'b1 << (i-6);
  else if (i < 28) {p2, p3, p4, p5} = ~(1'b1 << (i-17));
  else if (i % 97 >= 5) {p2, p3, p4, p5} = v;
  p1 = (i<4 || i==719 || i==1055) ? 1 : 0;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
