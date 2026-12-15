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
    wire [3:0] g;
    wire [1:0] next_first;

    assign valid = |request;

    // Rotating priority: each bit is granted only if it is requested and
    // every request between `first` and that bit (exclusive, wrapping down)
    // is empty.  This is the explicit expansion of the original case arms.
    assign g[0] = request[0] &
                  ( (first == 2'd0) |
                    ((first == 2'd3) & ~request[3]) |
                    ((first == 2'd2) & ~request[3] & ~request[2]) |
                    ((first == 2'd1) & ~request[3] & ~request[2] & ~request[1]) );

    assign g[1] = request[1] &
                  ( (first == 2'd1) |
                    ((first == 2'd0) & ~request[0]) |
                    ((first == 2'd3) & ~request[0] & ~request[3]) |
                    ((first == 2'd2) & ~request[0] & ~request[3] & ~request[2]) );

    assign g[2] = request[2] &
                  ( (first == 2'd2) |
                    ((first == 2'd1) & ~request[1]) |
                    ((first == 2'd0) & ~request[1] & ~request[0]) |
                    ((first == 2'd3) & ~request[1] & ~request[0] & ~request[3]) );

    assign g[3] = request[3] &
                  ( (first == 2'd3) |
                    ((first == 2'd2) & ~request[2]) |
                    ((first == 2'd1) & ~request[2] & ~request[1]) |
                    ((first == 2'd0) & ~request[2] & ~request[1] & ~request[0]) );

    always @* begin
        grant = g;
    end

    // Next pointer is the OR of the one-hot grant bits mapped to their
    // successor index: grant[0]->1, grant[1]->2, grant[2]->3, grant[3]->0.
    assign next_first[0] = g[3];
    assign next_first[1] = g[0] | g[1] | g[2];

    always @(posedge phi) begin
        if (reset)
            first <= 2'd0;
        else if (accept && valid)
            first <= next_first;
    end
endmodule
