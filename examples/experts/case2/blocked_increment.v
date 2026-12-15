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
    wire directed = (guard_bit | sticky) & (sign_i ^ rnd_mode_i[0]);
    wire round_up = (rnd_mode_i > FRM_RMM) ? 1'bx :
                    rnd_mode_i[2] ? guard_bit :
                    rnd_mode_i[1] ? directed :
                    (~rnd_mode_i[0] & nearest);

    // Each block increments iff every lower bit is one and rounding is enabled.
    // A reserved mode propagates X to every block, just as in a single wide add.
    localparam STEP = 5;
    for (genvar i = 0; i < DAT_WIDTH; i = i + STEP) begin : inc
        localparam H = i + STEP < DAT_WIDTH ? i + STEP - 1 : DAT_WIDTH - 1;
        wire carry;
        if (i == 0) assign carry = round_up;
        else assign carry = (rnd_mode_i > FRM_RMM) ? 1'bx : round_up & (&abs_value_i[i-1:0]);
        assign abs_rounded_o[H:i] = abs_value_i[H:i] + carry;
    end

    assign exact_zero_o = (abs_value_i == 0) && (round_sticky_bits_i == 0);

    assign sign_o = (exact_zero_o && effective_subtraction_i) ? (rnd_mode_i == FRM_RDN)
                                                              : sign_i;

endmodule
