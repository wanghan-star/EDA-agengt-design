`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.scan, tb.dut.reset_n, tb.dut.enable, tb.dut.limit, tb.dut.raw, tb.dut.level, tb.dut.rise, tb.dut.fall);
endmodule
