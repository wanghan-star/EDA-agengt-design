module middle_sample #(
    parameter W = 6
) (
    input  logic signed [W-1:0] p, q, r,
    output logic signed [W-1:0] median,
    output logic [1:0] selected,
    output logic [W-1:0] spread
);
    logic signed [W-1:0] high, low;
    logic signed [W-1:0] pq_min, pq_max, pr_min, pr_max, qr_min, qr_max;
    logic [2:0] less_cnt;

    always_comb begin
        if (p >= q) begin pq_min = q; pq_max = p; end
        else        begin pq_min = p; pq_max = q; end
        if (p >= r) begin pr_min = r; pr_max = p; end
        else        begin pr_min = p; pr_max = r; end
        if (q >= r) begin qr_min = r; qr_max = q; end
        else        begin qr_min = q; qr_max = r; end

        high = (pq_max >= pr_max) ? ((pq_max >= qr_max) ? pq_max : qr_max)
                                  : ((pr_max >= qr_max) ? pr_max : qr_max);
        low  = (pq_min <= pr_min) ? ((pq_min <= qr_min) ? pq_min : qr_min)
                                  : ((pr_min <= qr_min) ? pr_min : qr_min);

        less_cnt = {2'd0, (p < q)} + {2'd0, (p < r)} + {2'd0, (q < r)};

        case (less_cnt)
            3'd1: begin median = q; selected = 2'd1; end
            3'd2: begin median = r; selected = 2'd2; end
            default: begin median = p; selected = 2'd0; end
        endcase

        spread = high - low;
    end
endmodule
