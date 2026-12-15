// Three decimal digits per input, packed most significant digit first.
module decimal_total (
    input wire [11:0] amount,
    input wire [11:0] fee,
    input wire extra,
    output wire [11:0] total,
    output wire carry,
    output wire invalid
);
    wire [3:0] c;
    wire [2:0] bad;
    wire [11:0] digits;
    assign c[0] = extra;

    genvar i;
    generate
        for (i = 0; i < 3; i = i + 1) begin : digit
            wire [3:0] a = amount[4*i +: 4];
            wire [3:0] b = fee[4*i +: 4];
            wire [4:0] raw = {1'b0,a} + {1'b0,b} + c[i];
            assign bad[i] = (a > 9) || (b > 9);
            assign c[i+1] = raw >= 5'd10;
            assign digits[4*i +: 4] = c[i+1] ? (raw - 5'd10) : raw[3:0];
        end
    endgenerate

    assign invalid = |bad;
    assign total = invalid ? 12'h000 : digits;
    assign carry = invalid ? 1'b0 : c[3];
endmodule
