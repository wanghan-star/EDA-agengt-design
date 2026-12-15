`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.tick, tb.dut.rst_n, tb.dut.deposit, tb.dut.withdraw, tb.dut.amount, tb.dut.level, tb.dut.clipped, tb.dut.empty);
endmodule
