`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.dataIn, tb.dut.RW, tb.dut.EN, tb.dut.Rst, tb.dut.clk, tb.dut.EMPTY, tb.dut.FULL, tb.dut.dataOut);
endmodule
