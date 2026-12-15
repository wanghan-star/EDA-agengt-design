module buffered_pwm (
    input  wire       beat,
    input  wire       rst,
    input  wire       run,
    input  wire       write_cfg,
    input  wire [5:0] terminal_in,
    input  wire [5:0] high_ticks_in,
    output wire       pwm,
    output reg        wrap,
    output reg        pending
);
    reg [5:0] terminal, high_ticks;
    reg [5:0] next_terminal, next_high_ticks;
    reg [5:0] phase;

    wire at_end = (phase == terminal);

    assign pwm = run && (phase < high_ticks);

    always @(posedge beat) begin
        if (rst) begin
            phase           <= 6'd0;
            terminal        <= 6'd3;
            high_ticks      <= 6'd2;
            next_terminal   <= 6'd0;
            next_high_ticks <= 6'd0;
            pending         <= 1'b0;
            wrap            <= 1'b0;
        end else begin
            wrap <= 1'b0;

            if (run && at_end) begin
                phase <= 6'd0;
                wrap  <= 1'b1;
            end else if (run) begin
                phase <= phase + 6'd1;
            end

            if (write_cfg) begin
                next_terminal   <= terminal_in;
                next_high_ticks <= high_ticks_in;
            end

            if (run && at_end && pending) begin
                terminal   <= write_cfg ? terminal_in   : next_terminal;
                high_ticks <= write_cfg ? high_ticks_in : next_high_ticks;
            end

            if (write_cfg) begin
                pending <= 1'b1;
            end else if (run && at_end && pending) begin
                pending <= 1'b0;
            end
        end
    end
endmodule
