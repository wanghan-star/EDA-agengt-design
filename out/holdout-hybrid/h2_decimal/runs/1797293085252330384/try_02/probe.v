`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.amount, tb.dut.fee, tb.dut.extra, tb.dut.total, tb.dut.carry, tb.dut.invalid);
endmodule
