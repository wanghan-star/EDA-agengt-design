// Pixel mix. Swap the weights when favour_right is asserted.
module weighted_pixel (
    input  wire [7:0] left,
    input  wire [7:0] right,
    input  wire favour_right,
    input  wire round_nearest,
    output wire [7:0] pixel,
    output wire [2:0] fraction
);
    wire [10:0] sum_a = left * 3'd5 + right * 3'd3;
    wire [10:0] sum_b = left * 3'd3 + right * 3'd5;
    wire [10:0] raw = favour_right ? sum_b : sum_a;
    wire [10:0] rounded = raw + (round_nearest ? 11'd4 : 11'd0);

    assign pixel = rounded[10:3];
    assign fraction = raw[2:0];
endmodule
