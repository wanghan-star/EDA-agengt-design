`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b", $time, tb.dut.value, tb.dut.lower, tb.dut.upper, tb.dut.margin, tb.dut.gap, tb.dut.side, tb.dut.outside_margin);
endmodule
