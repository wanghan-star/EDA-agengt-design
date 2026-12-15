`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.p, tb.dut.q, tb.dut.r, tb.dut.median, tb.dut.selected, tb.dut.spread);
endmodule
