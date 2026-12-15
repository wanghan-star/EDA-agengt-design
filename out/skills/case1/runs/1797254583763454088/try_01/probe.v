`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b", $time, tb.dut.in, tb.dut.ctrl, tb.dut.out);
endmodule
