// Three signed measurements, with deterministic ownership of equal values.
module middle_sample #(
    parameter W = 6
) (
    input  logic signed [W-1:0] p, q, r,
    output logic signed [W-1:0] median,
    output logic [1:0] selected,
    output logic [W-1:0] spread
);
    // Pairwise unsigned borrows: lt_xy = (x < y) as unsigned magnitude compare
    // For signed values, compare via sign bit first, then magnitude.
    logic signed [W:0] dq_p, dr_p, dr_q;
    logic lt_qp, lt_rp, lt_rq;
    logic ge_qp, ge_rp, ge_rq;

    // Zero-extended subtract to get borrow for signed compare:
    // signed x < y  <=>  (x[W-1] & ~y[W-1]) | (~(x[W-1]^y[W-1]) & (x_mag < y_mag))
    // Use W+1 bit difference with sign handling.
    logic [W:0] dpq, dpr, dqr;
    logic sp, sq, sr;

    assign sp = p[W-1];
    assign sq = q[W-1];
    assign sr = r[W-1];

    // dxy low bit: borrow of x - y when signs equal (treat as unsigned diff of two's complement)
    assign dpq = {1'b0, p} - {1'b0, q};
    assign dpr = {1'b0, p} - {1'b0, r};
    assign dqr = {1'b0, q} - {1'b0, r};

    // signed p < q: if sp != sq then sp; else borrow of unsigned (p - q) ignoring sign bit
    // Use dpq[W] as borrow (since {0,p}-{0,q} for W-bit values, bit W is borrow only if p<q unsigned)
    // For same sign, signed compare equals unsigned compare of two's complement.
    assign lt_qp = (sq & ~sp) | (~(sq ^ sp) & dpq[W]);
    assign lt_rp = (sr & ~sp) | (~(sr ^ sp) & dpr[W]);
    assign lt_rq = (sr & ~sq) | (~(sr ^ sq) & dqr[W]);

    // p <= q  <=>  !(q < p)
    assign ge_qp = ~lt_qp; // q >= p
    assign ge_rp = ~lt_rp; // r >= p
    assign ge_rq = ~lt_rq; // r >= q

    // Also need p >= q, p >= r, p <= q, p <= r, q <= r, q >= r
    logic ge_pq, ge_pr, le_pq, le_pr, le_qr, ge_qr;
    assign ge_pq = ~lt_qp; // p >= q  <=> !(q < p) ... wait need p>=q = !(p<q)
    // Fix: define lt_pq = p<q = based on q>=p
    // Redo cleanly with lt defined for (a<b):
    logic lt_pq, lt_pr, lt_qr, lt_qp2, lt_rp2, lt_rq2;
    // lt_ab = a < b
    assign lt_pq = (sp & ~sq) | (~(sp ^ sq) & ({1'b0,p} < {1'b0,q}));
    assign lt_pr = (sp & ~sr) | (~(sp ^ sr) & ({1'b0,p} < {1'b0,r}));
    assign lt_qr = (sq & ~sr) | (~(sq ^ sr) & ({1'b0,q} < {1'b0,r}));
    assign lt_qp2 = (sq & ~sp) | (~(sq ^ sp) & ({1'b0,q} < {1'b0,p}));
    assign lt_rp2 = (sr & ~sp) | (~(sr ^ sp) & ({1'b0,r} < {1'b0,p}));
    assign lt_rq2 = (sr & ~sq) | (~(sr ^ sq) & ({1'b0,r} < {1'b0,q}));

    // high selection: p>=q && p>=r  <=> !(p<q) && !(p<r)
    logic hi_p, hi_q;
    assign hi_p = ~lt_pq & ~lt_pr;
    assign hi_q = ~lt_qr; // q >= r

    // low selection: p<=q && p<=r  <=> !(q<p) && !(r<p)
    logic lo_p, lo_q;
    assign lo_p = ~lt_qp2 & ~lt_rp2;
    assign lo_q = ~lt_rq2; // q <= r

    logic signed [W-1:0] high, low;
    assign high = hi_p ? p : (hi_q ? q : r);
    assign low  = lo_p ? p : (lo_q ? q : r);

    // median selection, preserve original priority
    logic med_p, med_q;
    // p median: (q<=p && p<=r) || (r<=p && p<=q)  <=> !(p<q) && !(r<p) || !(p<r) && !(q<p)
    assign med_p = (~lt_pq & ~lt_rp2) | (~lt_pr & ~lt_qp2);
    // q median: (p<=q && q<=r) || (r<=q && q<=p)  <=> !(q<p) && !(r<q) || !(q<r) && !(p<q)
    assign med_q = (~lt_qp2 & ~lt_rq2) | (~lt_qr & ~lt_pq);

    logic [1:0] sel;
    logic signed [W-1:0] med;
    assign med = med_p ? p : (med_q ? q : r);
    assign sel = med_p ? 2'd0 : (med_q ? 2'd1 : 2'd2);

    assign median = med;
    assign selected = sel;
    assign spread = high - low;
endmodule
