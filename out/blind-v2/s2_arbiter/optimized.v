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

    always @* begin
        grant = 4'b0000;
        case (first)
            0, 1, 2, 3: begin
                grant[0] = request[0] & (((first == 0)) | ((first == 3) & ~request[3]) | ((first == 2) & ~request[3] & ~request[2]) | ((first == 1) & ~request[3] & ~request[2] & ~request[1]));
                grant[1] = request[1] & (((first == 1)) | ((first == 0) & ~request[0]) | ((first == 3) & ~request[0] & ~request[3]) | ((first == 2) & ~request[0] & ~request[3] & ~request[2]));
                grant[2] = request[2] & (((first == 2)) | ((first == 1) & ~request[1]) | ((first == 0) & ~request[1] & ~request[0]) | ((first == 3) & ~request[1] & ~request[0] & ~request[3]));
                grant[3] = request[3] & (((first == 3)) | ((first == 2) & ~request[2]) | ((first == 1) & ~request[2] & ~request[1]) | ((first == 0) & ~request[2] & ~request[1] & ~request[0]));
            end
        endcase
    end

    always @(posedge phi) begin
        if (reset)
            first <= 0;
        else if (accept && valid) begin
            if      (grant[0]) first <= 2'd1;
            else if (grant[1]) first <= 2'd2;
            else if (grant[2]) first <= 2'd3;
            else               first <= 2'd0;
        end
    end
endmodule
