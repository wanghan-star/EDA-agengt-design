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
    // Johnson counter sequence 00, 01, 11, 10, then 00.
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 0;
            valid_out <= 0;
            data_out <= 0;
        end else begin
            valid_out <= take && count[1] && !count[0];
            if (take) begin
                count <= {count[0], !count[1]};
                data_out <= (|count) ? data_out + data_in : data_in;
            end
        end
    end
endmodule
