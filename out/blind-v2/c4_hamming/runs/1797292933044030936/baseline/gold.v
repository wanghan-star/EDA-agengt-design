// The helper intentionally precedes the top module and is instantiated three times.
module byte_weight (
    input wire [7:0] word,
    output reg [3:0] count
);
    integer i;
    always @* begin
        count = 0;
        for (i = 0; i < 8; i = i + 1)
            count = count + word[i];
    end
endmodule

module masked_distance (
    input  wire [23:0] sample,
    input  wire [23:0] pattern,
    input  wire [2:0] keep,
    input  wire [4:0] threshold,
    output wire [4:0] distance,
    output wire match
);
    wire [23:0] bits = sample ^ pattern;
    wire [3:0] a, b, c;
    byte_weight w0(bits[7:0], a);
    byte_weight w1(bits[15:8], b);
    byte_weight w2(bits[23:16], c);
    assign distance = (keep[0] ? a : 4'd0)
                    + (keep[1] ? b : 4'd0)
                    + (keep[2] ? c : 4'd0);
    assign match = distance <= threshold;
endmodule
