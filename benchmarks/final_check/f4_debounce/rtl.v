// A switch changes state after limit+1 consecutive disagreeing samples.
module switch_bank #(parameter N = 3) (
    input wire scan,
    input wire reset_n,
    input wire enable,
    input wire [2:0] limit,
    input wire [N-1:0] raw,
    output reg [N-1:0] level,
    output reg [N-1:0] rise,
    output reg [N-1:0] fall
);
    genvar k;
    generate
        for (k = 0; k < N; k = k+1) begin : channel
            reg [2:0] high_count, low_count;
            always @(negedge scan or negedge reset_n) begin
                if (!reset_n) begin
                    level[k] <= 0;
                    rise[k] <= 0;
                    fall[k] <= 0;
                    high_count <= 0;
                    low_count <= 0;
                end else begin
                    rise[k] <= 0;
                    fall[k] <= 0;
                    if (enable) begin
                        if (raw[k]) begin
                            low_count <= 0;
                            if (level[k]) high_count <= 0;
                            else if (high_count >= limit) begin
                                level[k] <= 1;
                                rise[k] <= 1;
                                high_count <= 0;
                            end else high_count <= high_count + 1'b1;
                        end else begin
                            high_count <= 0;
                            if (!level[k]) low_count <= 0;
                            else if (low_count >= limit) begin
                                level[k] <= 0;
                                fall[k] <= 1;
                                low_count <= 0;
                            end else low_count <= low_count + 1'b1;
                        end
                    end
                end
            end
        end
    endgenerate
endmodule
