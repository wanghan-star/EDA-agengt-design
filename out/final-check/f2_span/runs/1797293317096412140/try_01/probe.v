`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b", $time, tb.dut.addr, tb.dut.length_m1, tb.dut.reverse, tb.dut.bytes_first, tb.dut.bytes_second, tb.dut.last, tb.dut.wrapped);
endmodule
