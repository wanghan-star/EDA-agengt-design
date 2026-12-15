`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b", $time, tb.dut.abs_value_i, tb.dut.sign_i, tb.dut.round_sticky_bits_i, tb.dut.rnd_mode_i, tb.dut.effective_subtraction_i, tb.dut.abs_rounded_o, tb.dut.sign_o, tb.dut.exact_zero_o);
endmodule
