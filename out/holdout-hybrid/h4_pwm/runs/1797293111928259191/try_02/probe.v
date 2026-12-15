`timescale 1ps/1ps
module rtl_probe;
initial $monitor("@RTL %0t %b %b %b %b %b %b %b %b %b", $time, tb.dut.beat, tb.dut.rst, tb.dut.run, tb.dut.write_cfg, tb.dut.terminal_in, tb.dut.high_ticks_in, tb.dut.pwm, tb.dut.wrap, tb.dut.pending);
endmodule
