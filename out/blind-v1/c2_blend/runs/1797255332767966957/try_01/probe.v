`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.left, tb.dut.right, tb.dut.favour_right, tb.dut.round_nearest, tb.dut.pixel, tb.dut.fraction);
endmodule
