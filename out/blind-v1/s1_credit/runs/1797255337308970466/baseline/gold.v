// Credit bucket, simultaneous deposit and withdrawal cancel.
module quota_cell #(
    parameter W = 9,
    parameter [W-1:0] LIMIT = 9'd301
) (
    input wire tick,
    input wire rst_n,
    input wire deposit,
    input wire withdraw,
    input wire [W-1:0] amount,
    output reg [W-1:0] level,
    output reg clipped,
    output wire empty
);
    wire [W:0] raised = {1'b0, level} + {1'b0, amount};
    wire [W-1:0] lowered = level - amount;
    assign empty = level == 0;

    always @(posedge tick or negedge rst_n) begin
        if (!rst_n) begin
            level <= 0;
            clipped <= 1'b0;
        end else begin
            clipped <= 1'b0;
            if (deposit && !withdraw) begin
                if (raised > LIMIT) begin
                    level <= LIMIT;
                    clipped <= 1'b1;
                end else begin
                    level <= raised[W-1:0];
                end
            end else if (withdraw && !deposit) begin
                if (amount > level) begin
                    level <= 0;
                    clipped <= 1'b1;
                end else begin
                    level <= lowered;
                end
            end
        end
    end
endmodule
