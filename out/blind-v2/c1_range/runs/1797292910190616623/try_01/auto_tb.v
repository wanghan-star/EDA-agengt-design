`timescale 1ps/1ps
module tb;
reg [12:0] p0;
reg [12:0] p1;
reg [12:0] p2;
reg [12:0] p3;
interval_gap dut(.value(p0), .lower(p1), .upper(p2), .margin(p3));
integer i, j;
reg [31:0] x;
reg [51:0] v;
initial begin
x = 32'hDEADBEEF;
for (i=0; i<4096; i=i+1) begin
  for (j=0; j<52; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p0, p1, p2, p3} = '1;
  else if (i == 4) {p0, p1, p2, p3} = '0;
  else if (i == 5) {p0, p1, p2, p3} = '1;
  else if (i < 58) {p0, p1, p2, p3} = 1'b1 << (i-6);
  else if (i < 110) {p0, p1, p2, p3} = ~(1'b1 << (i-58));
  else if (i % 97 >= 5) {p0, p1, p2, p3} = v;
  #10;
end
#1; $finish;
end
endmodule
