`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.sample_edge, tb.dut.rst, tb.dut.flush, tb.dut.valid, tb.dut.octet, tb.dut.digest);
endmodule
