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
    wire [W:0] raised = rtlopt_wide_0(level, amount, 1'b0);
    wire [W-1:0] lowered = level__rtlopt_cmp_0_d[$bits(level)-1:0];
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
                if (level__rtlopt_cmp_0_d[$bits(level)]) begin
                    level <= 0;
                    clipped <= 1'b1;
                end else begin
                    level <= lowered;
                end
            end
        end
    end

    wire [$bits(level):0] level__rtlopt_cmp_0_d;
    assign level__rtlopt_cmp_0_d = {1'b0,level} - {1'b0,amount};

    function automatic [$bits(raised)-1:0] rtlopt_wide_0(
        input [$bits(raised)-1:0] a, input [$bits(raised)-1:0] b, input cin);
        integer i;
        reg [$bits(raised)+6-1:0] ax, bx, sum;
        reg carry;
        begin
            ax = a;
            bx = b;
            sum = 0;
            carry = cin;
            for (i = 0; i < $bits(raised); i = i+6)
                {carry, sum[i +: 6]} = ax[i +: 6] + bx[i +: 6] + carry;
            rtlopt_wide_0 = sum[$bits(raised)-1:0];
        end
    endfunction
endmodule
