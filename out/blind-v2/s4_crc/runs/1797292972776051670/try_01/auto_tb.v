`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [7:0] p4;
checksum_stream dut(.sample_edge(p0), .rst(p1), .flush(p2), .valid(p3), .octet(p4));
integer i, j;
reg [31:0] x;
reg [9:0] v;
initial begin
x = 32'hDEADBEEF;
p0 = 0;
for (i=0; i<1536; i=i+1) begin
  for (j=0; j<10; j=j+32) begin
    x = x ^ (x << 13); x = x ^ (x >> 17); x = x ^ (x << 5);
    v = (v << 32) | x;
  end
  if (i < 4) {p2, p3, p4} = '1;
  else if (i == 4) {p2, p3, p4} = '0;
  else if (i == 5) {p2, p3, p4} = '1;
  else if (i < 16) {p2, p3, p4} = 1'b1 << (i-6);
  else if (i < 26) {p2, p3, p4} = ~(1'b1 << (i-16));
  else if (i % 97 >= 5) {p2, p3, p4} = v;
  p1 = (i<4 || i==719 || i==1055) ? 1 : 0;
  if (i==719) p3 = 1;
  if (i>=800 && i<816) p3 = 0;
  if (i>=816 && i<832) p3 = 1;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
