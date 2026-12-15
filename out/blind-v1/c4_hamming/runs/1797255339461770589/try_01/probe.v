`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.sample, tb.dut.pattern, tb.dut.keep, tb.dut.threshold, tb.dut.distance, tb.dut.match);
endmodule
