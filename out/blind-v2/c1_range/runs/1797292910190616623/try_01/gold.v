// Distance to a closed interval. If endpoints cross, the first branch wins.
module interval_gap #(
    parameter W = 13
) (
    input  wire [W-1:0] value,
    input  wire [W-1:0] lower,
    input  wire [W-1:0] upper,
    input  wire [W-1:0] margin,
    output reg  [W-1:0] gap,
    output reg  [1:0] side,
    output wire outside_margin
);
    always @* begin
        if (value < lower) begin
            gap = lower - value;
            side = 2'b01;
        end else if (value > upper) begin
            gap = value - upper;
            side = 2'b10;
        end else begin
            gap = {W{1'b0}};
            side = 2'b00;
        end
    end

    assign outside_margin = gap > margin;
endmodule
