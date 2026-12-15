`timescale 1ps/1ps
module tb;
reg [15:0] p0;
reg [15:0] p1;
reg [0:0] p2;
issue_selector dut(.pending(p0), .disable_mask(p1), .inhibit(p2));
integer i, j;
reg [31:0] x;
reg [32:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<33; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2} = '1;
  else if (i == 4) {p0, p1, p2} = '0;
  else if (i == 5) {p0, p1, p2} = '1;
  else if (i < 39) {p0, p1, p2} = 1'b1 << (i-6);
  else if (i < 72) {p0, p1, p2} = ~(1'b1 << (i-39));
  else if (i % 97 >= 5) {p0, p1, p2} = v;
  #10;
end
#1; $finish;
end
endmodule
