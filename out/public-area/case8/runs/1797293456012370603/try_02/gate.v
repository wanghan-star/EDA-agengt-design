`timescale 1ns/1ps
module verified_radix2_div(
    input wire clk,
    input wire rst,
    input wire [7:0] dividend,
    input wire [7:0] divisor,
    input wire sign,
    input wire opn_valid,
    output reg res_valid,
    input wire res_ready,
    output wire [15:0] result
);
    reg [2:0] cnt;
    reg busy;
    wire last = busy && !cnt;
    reg [15:0] SR;
    reg [7:0] neg_d;
    reg dividend_neg, quotient_neg;

    // In two's complement, bits up to the least significant 1 are unchanged.
    function automatic [7:0] maybe_negate(input [7:0] x, input neg);
        integer i;
        reg seen;
        begin
            seen = 1'b0;
            for (i = 0; i < 8; i = i+1) begin
                maybe_negate[i] = x[i] ^ (seen & neg);
                seen = seen | x[i];
            end
        end
    endfunction

    // sign is a live input here, even when the output is stalled.
    assign result = {maybe_negate(SR[15:8], sign & dividend_neg),
                     maybe_negate(SR[7:0], sign & quotient_neg)};
    wire [7:0] abs_a = maybe_negate(dividend, sign & dividend[7]);
    // The 9th bit of the original negated divisor is 1 for every nonzero
    // divisor. For zero, the low byte cannot produce a carry either.
    wire [8:0] diff = {1'b0, SR[15:8]} + {1'b0, neg_d};
    wire [7:0] rem = diff[8] ? diff[7:0] : SR[15:8];
    wire load = !busy && opn_valid && !res_valid;

    always @(posedge clk) begin
        if (rst) begin
            cnt <= 0;
            busy <= 0;
            dividend_neg <= 0;
            quotient_neg <= 0;
            res_valid <= 0;
        end else begin
            if (load || (|cnt)) cnt <= cnt + 1'b1;
            res_valid <= last || (res_valid && !res_ready);
            if (load) begin
                busy <= 1;
                neg_d <= maybe_negate(divisor, !(sign & divisor[7]));
                dividend_neg <= dividend[7];
                quotient_neg <= dividend[7] ^ divisor[7];
            end else if (last) begin
                busy <= 0;
            end
        end
    end

    always @(posedge clk) begin
        if (rst || load)
            SR[15:9] <= 0;
        else if (last)
            SR[15:9] <= rem[7:1];
        else if (|cnt)
            SR[15:9] <= rem[6:0];

        if (rst)
            SR[8] <= 0;
        else if (load)
            SR[8] <= abs_a[7];
        else if (busy)
            SR[8] <= last ? rem[0] : SR[7];

        if (rst)
            SR[7:1] <= 0;
        else if (load)
            SR[7:1] <= abs_a[6:0];
        else if (|cnt)
            SR[7:1] <= {SR[6:1], diff[8]};

        if (rst || load)
            SR[0] <= 0;
        else if (last)
            SR[0] <= diff[8];
    end
endmodule
