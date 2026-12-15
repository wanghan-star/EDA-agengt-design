`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b", $time, tb.dut.pending, tb.dut.disable_mask, tb.dut.inhibit, tb.dut.index, tb.dut.onehot, tb.dut.active, tb.dut.contended);
endmodule
