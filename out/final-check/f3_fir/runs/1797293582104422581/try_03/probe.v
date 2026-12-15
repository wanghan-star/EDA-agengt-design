`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.clk, tb.dut.rst, tb.dut.clear, tb.dut.take, tb.dut.weighted, tb.dut.x, tb.dut.result, tb.dut.full);
endmodule
