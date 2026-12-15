`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b", $time, tb.dut.A, tb.dut.B, tb.dut.result, tb.dut.odd);
endmodule
