`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b", $time, tb.dut.clk, tb.dut.rst_n, tb.dut.data_in, tb.dut.valid_in, tb.dut.valid_out, tb.dut.data_out);
endmodule
