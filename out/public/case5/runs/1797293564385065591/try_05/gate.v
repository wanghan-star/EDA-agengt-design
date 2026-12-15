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
    wire [9:0] a = data_out;
    wire [7:0] b = data_in;
    wire [9:0] sum = a + b;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 0;
            valid_out <= 0;
            data_out <= 0;
        end else begin
            // valid_out implies count=0, so every 3-to-0 wrap is enabled.
            valid_out <= &count;
            count <= {count[1]^count[0], take & ~count[0]};
            data_out <= (|count) ? sum : (take ? data_in : data_out);
        end
    end
endmodule
