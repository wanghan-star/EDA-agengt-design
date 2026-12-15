`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b %b", $time, tb.dut.clk, tb.dut.rst, tb.dut.dividend, tb.dut.divisor, tb.dut.sign, tb.dut.opn_valid, tb.dut.res_ready, tb.dut.res_valid, tb.dut.result);
endmodule
