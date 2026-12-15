`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.clock_i, tb.dut.reset_n, tb.dut.arm, tb.dut.pin, tb.dut.limit, tb.dut.width, tb.dut.strobe, tb.dut.too_long);
endmodule
