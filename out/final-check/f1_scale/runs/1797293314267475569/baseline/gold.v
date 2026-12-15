// Scale a signed difference, round halfway away from zero, then clamp.
module pixel_delta (
    input logic [9:0] sample, black,
    input logic [1:0] shift,
    output logic signed [7:0] value,
    output logic clipped
);
    logic [10:0] distance, scaled;
    always_comb begin
        if (sample >= black)
            distance = sample - black;
        else
            distance = black - sample;
        case (shift)
            0: scaled = distance;
            1: scaled = (distance + 1) >> 1;
            2: scaled = (distance + 2) >> 2;
            3: scaled = (distance + 4) >> 3;
            default: scaled = 0;
        endcase
        clipped = 0;
        if (sample >= black) begin
            if (scaled > 127) begin
                value = 127;
                clipped = 1;
            end else value = scaled;
        end else begin
            if (scaled > 128) begin
                value = 8'h80;
                clipped = 1;
            end else value = -scaled;
        end
    end
endmodule
