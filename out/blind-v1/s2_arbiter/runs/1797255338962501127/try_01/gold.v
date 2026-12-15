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
            2'd0: begin
                if      (request[0]) grant = 4'b0001;
                else if (request[1]) grant = 4'b0010;
                else if (request[2]) grant = 4'b0100;
                else if (request[3]) grant = 4'b1000;
            end
            2'd1: begin
                if      (request[1]) grant = 4'b0010;
                else if (request[2]) grant = 4'b0100;
                else if (request[3]) grant = 4'b1000;
                else if (request[0]) grant = 4'b0001;
            end
            2'd2: begin
                if      (request[2]) grant = 4'b0100;
                else if (request[3]) grant = 4'b1000;
                else if (request[0]) grant = 4'b0001;
                else if (request[1]) grant = 4'b0010;
            end
            2'd3: begin
                if      (request[3]) grant = 4'b1000;
                else if (request[0]) grant = 4'b0001;
                else if (request[1]) grant = 4'b0010;
                else if (request[2]) grant = 4'b0100;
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
