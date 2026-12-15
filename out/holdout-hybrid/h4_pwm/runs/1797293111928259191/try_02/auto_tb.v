`timescale 1ps/1ps
module tb;
reg [0:0] p0;
reg [0:0] p1;
reg [0:0] p2;
reg [0:0] p3;
reg [5:0] p4;
reg [5:0] p5;
buffered_pwm dut(.beat(p0), .rst(p1), .run(p2), .write_cfg(p3), .terminal_in(p4), .high_ticks_in(p5));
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
  if (i < 4) {p2, p3, p4, p5} = '1;
  else if (i == 4) {p2, p3, p4, p5} = '0;
  else if (i == 5) {p2, p3, p4, p5} = '1;
  else if (i < 20) {p2, p3, p4, p5} = 1'b1 << (i-6);
  else if (i < 34) {p2, p3, p4, p5} = ~(1'b1 << (i-20));
  else if (i % 97 >= 5) {p2, p3, p4, p5} = v;
  p1 = (i<4 || i==719 || i==1055) ? 1 : 0;
  #5; p0=1; #5; p0=0;
end
#1; $finish;
end
endmodule
