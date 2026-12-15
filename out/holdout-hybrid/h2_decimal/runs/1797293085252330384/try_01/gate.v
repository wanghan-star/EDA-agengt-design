module decimal_total (
    input  wire [11:0] amount,
    input  wire [11:0] fee,
    input  wire        extra,
    output wire [11:0] total,
    output wire        carry,
    output wire        invalid
);
    wire [4:0] r0, r1, r2;
    wire [2:0] bad;
    wire [11:0] digits;
    wire       c1, c2, c3;

    wire [3:0] a0 = amount[3:0];
    wire [3:0] b0 = fee[3:0];
    wire [3:0] a1 = amount[7:4];
    wire [3:0] b1 = fee[7:4];
    wire [3:0] a2 = amount[11:8];
    wire [3:0] b2 = fee[11:8];

    // 5-bit sum per digit; digit 0 uses extra as carry-in.
    assign r0 = {1'b0, a0} + {1'b0, b0} + {4'b0, extra};
    assign r1 = {1'b0, a1} + {1'b0, b1} + {4'b0, c1};
    assign r2 = {1'b0, a2} + {1'b0, b2} + {4'b0, c2};

    // raw <= 19, so >=10 iff bit4, or bit3 with a non-zero low pair.
    assign c1 = r0[4] | (r0[3] & (r0[2] | r0[1]));
    assign c2 = r1[4] | (r1[3] & (r1[2] | r1[1]));
    assign c3 = r2[4] | (r2[3] & (r2[2] | r2[1]));

    // digit = ge10 ? (raw - 10) : raw[3:0] = ge10 ? (raw[3:0] + 6) : raw[3:0]
    assign digits[3:0]  = c1 ? (r0[3:0] + 4'd6) : r0[3:0];
    assign digits[7:4]  = c2 ? (r1[3:0] + 4'd6) : r1[3:0];
    assign digits[11:8] = c3 ? (r2[3:0] + 4'd6) : r2[3:0];

    // bad digit iff value > 9
    assign bad[0] = (a0[3] & (a0[2] | a0[1])) | (b0[3] & (b0[2] | b0[1]));
    assign bad[1] = (a1[3] & (a1[2] | a1[1])) | (b1[3] & (b1[2] | b1[1]));
    assign bad[2] = (a2[3] & (a2[2] | a2[1])) | (b2[3] & (b2[2] | b2[1]));

    assign invalid = |bad;
    assign total   = invalid ? 12'h000 : digits;
    assign carry   = invalid ? 1'b0 : c3;
endmodule
