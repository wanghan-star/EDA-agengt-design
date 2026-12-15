module LIFObuffer (
    input wire [3:0] dataIn,
    input wire RW,
    input wire EN,
    input wire Rst,
    input wire clk,
    output wire EMPTY,
    output reg FULL,
    output wire [3:0] dataOut
);
    // used is a thermometer code. On pop the new first free slot holds
    // the old top. Its contents stay intact through arbitrary EN stalls.
    reg [2:0] used;
    reg [3:0] s0, s1, s2, s3;
    reg reset_out, read_valid;
    assign EMPTY = !used[0];
    wire full_now = FULL && used[2];
    wire push = EN && !RW;
    wire [3:0] popped = used[1] ? (used[2] ? s3 : s2) : (used[0] ? s1 : s0);
    assign dataOut = reset_out ? 4'h0 : read_valid ? popped : 4'hx;

    always @(posedge clk) begin
        if (EN) begin
            reset_out <= Rst;
            read_valid <= RW && used[0];
            if (Rst) begin
                used <= 0;
                // The original FULL register holds on this edge.
            end else if (RW) begin
                if (used[0]) used <= {full_now, used[2:1]};
                FULL <= !used[0] && used[2];
            end else begin
                if (!full_now) used <= {used[1:0], 1'b1};
                FULL <= used[2];
            end
        end
        if (push) begin
            if (!used[0]) s0 <= dataIn;
            if (used[0] && !used[1]) s1 <= dataIn;
            if (used[1] && !used[2]) s2 <= dataIn;
            if (used[2] && !full_now) s3 <= dataIn;
        end
    end
endmodule
