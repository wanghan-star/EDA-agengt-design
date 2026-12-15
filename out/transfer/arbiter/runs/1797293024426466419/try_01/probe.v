`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.phi, tb.dut.reset, tb.dut.request, tb.dut.accept, tb.dut.grant, tb.dut.valid);
endmodule
