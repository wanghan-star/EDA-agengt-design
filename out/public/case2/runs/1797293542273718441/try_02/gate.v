module fp_rounding #(
    parameter DAT_WIDTH = 24
) (
    input wire [DAT_WIDTH-1:0]  abs_value_i,
    input wire                  sign_i,
    input wire [1:0]            round_sticky_bits_i,
    input wire [2:0]            rnd_mode_i,
    input wire                  effective_subtraction_i,
    output wire [DAT_WIDTH-1:0] abs_rounded_o,
    output wire                 sign_o,
    output wire                 exact_zero_o
);

    localparam FRM_RDN = 3'b010;
    localparam FRM_RMM = 3'b100;

    wire guard_bit = round_sticky_bits_i[1];
    wire sticky = round_sticky_bits_i[0];
    wire nearest = guard_bit & (sticky | abs_value_i[0]);
    wire inexact = guard_bit | sticky;
    wire directed = inexact & (sign_i ^ rnd_mode_i[0]);
    wire increment = rnd_mode_i[1] ? directed : (~rnd_mode_i[0] & (nearest | (guard_bit & rnd_mode_i[2])));
    // Reserved modes keep the entire rounded magnitude undefined.
    wire [DAT_WIDTH-1:0] rounded;
    assign abs_rounded_o = (rnd_mode_i > FRM_RMM) ? {DAT_WIDTH{1'bx}} : rounded;
    localparam STEP = 5;
    wire [DAT_WIDTH:0] carry;
    assign carry[0] = increment;
    for (genvar i=0; i<DAT_WIDTH; i=i+STEP) begin : block_increment
        localparam H = (i + STEP < DAT_WIDTH) ? i + STEP - 1 : DAT_WIDTH - 1;
        assign carry[H+1] = increment & (&abs_value_i[H:0]);
        assign rounded[H:i] = abs_value_i[H:i] + carry[i];
    end

    assign exact_zero_o = (~|abs_value_i) & ~inexact;

    assign sign_o = (exact_zero_o && effective_subtraction_i) ? (rnd_mode_i == FRM_RDN)
                                                              : sign_i;

endmodule
