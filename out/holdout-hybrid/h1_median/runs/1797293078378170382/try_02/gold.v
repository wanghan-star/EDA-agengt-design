// Three signed measurements, with deterministic ownership of equal values.
module middle_sample #(
    parameter W = 6
) (
    input  logic signed [W-1:0] p, q, r,
    output logic signed [W-1:0] median,
    output logic [1:0] selected,
    output logic [W-1:0] spread
);
    logic signed [W-1:0] high, low;
    always_comb begin
        if (p >= q && p >= r)
            high = p;
        else if (q >= r)
            high = q;
        else
            high = r;

        if (p <= q && p <= r)
            low = p;
        else if (q <= r)
            low = q;
        else
            low = r;

        if ((q <= p && p <= r) || (r <= p && p <= q)) begin
            median = p;
            selected = 0;
        end else if ((p <= q && q <= r) || (r <= q && q <= p)) begin
            median = q;
            selected = 1;
        end else begin
            median = r;
            selected = 2;
        end
        spread = high - low;
    end
endmodule
