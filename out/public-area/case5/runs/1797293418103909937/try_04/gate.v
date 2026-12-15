`timescale 1ns/1ns
module verified_accu(
    input wire clk,
    input wire rst_n,
    input wire [7:0] data_in,
    input wire valid_in,
    output reg valid_out,
    output reg [9:0] data_out
);
    reg [1:0] count;
    wire take = !valid_out || valid_in;
    // Count wraps naturally after four samples.
    wire [5:0] low_sum = data_in[4:0] + data_out[4:0];
    wire [4:0] high_sum = data_out[9:5] + data_in[7:5] + low_sum[5];
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 0;
            valid_out <= 0;
            data_out <= 0;
        end else begin
            // valid_out implies count=0, so every 3-to-0 wrap is enabled.
            valid_out <= &count;
            if (take) begin
                count <= count + 1'b1;
                data_out <= (|count) ? {high_sum, low_sum[4:0]} : data_in;
            end
        end
    end
endmodule
