`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b", $time, tb.dut.a, tb.dut.b, tb.dut.c, tb.dut.sel, tb.dut.y);
endmodule
