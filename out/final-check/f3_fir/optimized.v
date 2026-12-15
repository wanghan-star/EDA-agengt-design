// Two four-tap smoothing kernels. Missing samples are initially zero.
module smooth_window (
    input wire clk,
    input wire rst,
    input wire clear,
    input wire take,
    input wire weighted,
    input wire [7:0] x,
    output reg [7:0] result,
    output reg full
);
    reg [7:0] a, b, c;
    reg [2:0] count;
    wire [10:0] flat_sum = x + a + b + c;
    wire [10:0] bell_sum = x + a + a + a + b + b + b + c;
    always @(posedge clk) begin
        if (rst || clear) begin
            a <= 0;
            b <= 0;
            c <= 0;
            result <= 0;
            full <= 0;
            count <= 0;
        end else if (take) begin
            a <= x;
            b <= a;
            c <= b;
            if (weighted)
                result <= (bell_sum + 4) >> 3;
            else
                result <= (flat_sum + 2) >> 2;
            if (count < 4) count <= count + 1;
            full <= count >= 3;
        end
    end
endmodule
