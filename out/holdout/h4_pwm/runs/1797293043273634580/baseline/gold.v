// Updates take effect at the next wrap, after the current period.
module buffered_pwm (
    input wire beat,
    input wire rst,
    input wire run,
    input wire write_cfg,
    input wire [5:0] terminal_in,
    input wire [5:0] high_ticks_in,
    output wire pwm,
    output reg wrap,
    output reg pending
);
    reg [5:0] terminal, high_ticks;
    reg [5:0] next_terminal, next_high_ticks;
    reg [5:0] phase;

    assign pwm = run && (phase < high_ticks);

    always @(posedge beat) begin
        if (rst) begin
            phase <= 0;
            terminal <= 6'd3;
            high_ticks <= 6'd2;
            next_terminal <= 0;
            next_high_ticks <= 0;
            pending <= 0;
            wrap <= 0;
        end else begin
            wrap <= 0;
            if (run) begin
                if (phase == terminal) begin
                    phase <= 0;
                    wrap <= 1;
                    if (pending) begin
                        terminal <= next_terminal;
                        high_ticks <= next_high_ticks;
                        pending <= 0;
                    end
                end else begin
                    phase <= phase + 1'b1;
                end
            end
            // A write on the commit edge belongs to the following period.
            if (write_cfg) begin
                next_terminal <= terminal_in;
                next_high_ticks <= high_ticks_in;
                pending <= 1;
            end
        end
    end
endmodule
