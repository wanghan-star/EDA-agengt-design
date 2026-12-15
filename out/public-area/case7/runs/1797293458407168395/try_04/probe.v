`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b", $time, tb.dut.clk, tb.dut.rst_n, tb.dut.i_en, tb.dut.adda, tb.dut.addb, tb.dut.result, tb.dut.o_en);
endmodule
