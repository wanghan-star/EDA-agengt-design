// Three decimal digits per input, packed most significant digit first.
module decimal_total (
    input wire [11:0] amount,
    input wire [11:0] fee,
    input wire extra,
    output wire [11:0] total,
    output wire carry,
    output wire invalid
);
    // ---- per-digit operands ----
    wire [3:0] a0 = amount[3:0];
    wire [3:0] b0 = fee[3:0];
    wire [3:0] a1 = amount[7:4];
    wire [3:0] b1 = fee[7:4];
    wire [3:0] a2 = amount[11:8];
    wire [3:0] b2 = fee[11:8];

    // ---- validity (each bad bit: a>9 || b>9) ----
    wire bad0 = a0[3] | a0[2] & a0[1] | b0[3] | b0[2] & b0[1];
    wire bad1 = a1[3] | a1[2] & a1[1] | b1[3] | b1[2] & b1[1];
    wire bad2 = a2[3] | a2[2] & a2[1] | b2[3] | b2[2] & b2[1];
    wire invalid_n = ~(bad0 | bad1 | bad2);
    assign invalid = ~invalid_n;

    // ---- 4-bit sums without input carry (higher bits), precomputed ----
    wire [3:0] s0n = a0 + b0;
    wire [3:0] s1n = a1 + b1;
    wire [3:0] s2n = a2 + b2;

    // carry-in to each digit is c[i]; c0 = extra.
    // raw_i = s_in_i + c[i] where s_in_0 = s0n (plus extra folded),
    // but we keep a uniform structure: raw_i lo4 = s_i + c[i].
    // When sum >= 10 subtract 10; output digit is raw-10 or raw.
    // Equivalent: raw' = s_i + c[i] (4 bits); if s_i >= 10 or (s_i==9 && c[i]) then digit = raw'-10 = s_i - 10 + c[i] (still 4-bit wrap), carry out = 1.

    // precompute s_i - 10 (4-bit wrap) and the >=10 compare
    wire [3:0] d0 = s0n - 4'd10;
    wire [3:0] d1 = s1n - 4'd10;
    wire [3:0] d2 = s2n - 4'd10;

    // ge10 flags (s >= 10). Use 4-bit: s[3]&s[2] | s[3]&s[1]... simpler: s>=10 <=> s[3]&s[2] | s[3]&s[1] | (s==10..15).
    // s in 0..15; s>=10 means s[3]&(s[2]|s[1]) | (s==10). Actually 10..15 all have s[3]=1 and s>=10:
    // 10=1010,11=1011,12=1100,13=1101,14=1110,15=1111. bits: s[3]=1 and (s[2]|(s[1]&s[0])).
    wire ge0 = s0n[3] & (s0n[2] | (s0n[1] & s0n[0]));
    wire ge1 = s1n[3] & (s1n[2] | (s1n[1] & s1n[0]));
    wire ge2 = s2n[3] & (s2n[2] | (s2n[1] & s2n[0]));

    // eq9 flags (s == 9)
    wire eq9_0 = (s0n == 4'd9);
    wire eq9_1 = (s1n == 4'd9);
    wire eq9_2 = (s2n == 4'd9);

    // carry out of digit i: c[i+1] = ge_i | (eq9_i & c[i])
    wire c1 = ge0 | (eq9_0 & extra);
    wire c2 = ge1 | (eq9_1 & c1);
    wire c3 = ge2 | (eq9_2 & c2);

    // digit select: when carry out -> d_i + c[i] (which is s-10+c, wrap fine since d_i is s-10 4-bit)
    // when no carry -> s_i + c[i] 4-bit
    // Both computed, mux by carry-out.
    // Actually raw_i exactly = s_i + c[i]; carry = raw>=10 = c[i+1]. digit = carry ? raw-10 : raw.
    // raw_i = (carry ? d_i + c[i] : s_i + c[i])  -- note d_i + c[i] == raw-10 in 4-bit wrap.
    // share: base_i = carry ? d_i : s_i ; digit = base_i + c[i].
    wire [3:0] base0 = c1 ? d0 : s0n;
    wire [3:0] base1 = c2 ? d1 : s1n;
    wire [3:0] base2 = c3 ? d2 : s2n;

    wire [3:0] dig0 = base0 + {3'b000, extra};
    wire [3:0] dig1 = base1 + {3'b000, c1};
    wire [3:0] dig2 = base2 + {3'b000, c2};

    wire [11:0] digits = {dig2, dig1, dig0};

    assign total = invalid_n ? digits : 12'h000;
    assign carry = invalid_n ? c3 : 1'b0;
endmodule
