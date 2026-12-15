`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b %b %b %b %b", $time, tb.dut.sample_edge, tb.dut.reset_n, tb.dut.flush, tb.dut.valid_in, tb.dut.octet, tb.dut.last_in, tb.dut.ready_out, tb.dut.ready_in, tb.dut.valid_out, tb.dut.word_out, tb.dut.keep_out, tb.dut.last_out);
endmodule
