// Four-port rotating priority. Only a completed transfer advances the pointer.
module rotate_arbiter (
    input wire phi,
    input wire reset,
    input wire [3:0] request,
    input wire accept,
    output reg [3:0] grant,
    output wire valid
);
    reg [1:0] first;

    assign valid = |request;

    // mask of requests at or above each position (bit-wise), used to build
    // the rotating-priority suppression terms without long cascades.
    wire r0n, r1n, r2n, r3n;
    assign r0n = ~request[0];
    assign r1n = ~request[1];
    assign r2n = ~request[2];
    assign r3n = ~request[3];

    // grant[i]: requested, and no higher-priority request between first and i.
    // Priority order starting at `first` goes first, first+1, ... wrapping.
    // Expressed per index as mux on `first` selecting the suppression cone.
    reg g0, g1, g2, g3;

    always @* begin
        // defaults derived from full expression, no latch, no X dependence
        g0 = request[0] &
             ( (first == 2'd0) |
               ((first == 2'd3) & r3n) |
               ((first == 2'd2) & r3n & r2n) |
               ((first == 2'd1) & r3n & r2n & r1n) );

        g1 = request[1] &
             ( (first == 2'd1) |
               ((first == 2'd0) & r0n) |
               ((first == 2'd3) & r0n & r3n) |
               ((first == 2'd2) & r0n & r3n & r2n) );

        g2 = request[2] &
             ( (first == 2'd2) |
               ((first == 2'd1) & r1n) |
               ((first == 2'd0) & r1n & r0n) |
               ((first == 2'd3) & r1n & r0n & r3n) );

        g3 = request[3] &
             ( (first == 2'd3) |
               ((first == 2'd2) & r2n) |
               ((first == 2'd1) & r2n & r1n) |
               ((first == 2'd0) & r2n & r1n & r0n) );

        grant = {g3, g2, g1, g0};
    end

    // successor pointer: grant[0]->1, grant[1]->2, grant[2]->3, grant[3]->0
    wire [1:0] nf;
    assign nf[0] = g3;
    assign nf[1] = g0 | g1 | g2;

    always @(posedge phi) begin
        if (reset)
            first <= 2'd0;
        else if (accept && valid)
            first <= nf;
    end
endmodule
