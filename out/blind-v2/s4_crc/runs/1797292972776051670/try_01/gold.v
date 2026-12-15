// Unreflected byte update with a flush that takes priority over valid.
module checksum_stream #(
    parameter [15:0] POLY = 16'h1021
) (
    input wire sample_edge,
    input wire rst,
    input wire flush,
    input wire valid,
    input wire [7:0] octet,
    output reg [15:0] digest
);
    function automatic [15:0] update;
        input [15:0] prev;
        input [7:0] data;
        reg [15:0] r;
        integer bit_idx;
        begin
            r = prev;
            for (bit_idx = 7; bit_idx >= 0; bit_idx = bit_idx - 1) begin
                if (r[15] ^ data[bit_idx])
                    r = {r[14:0], 1'b0} ^ POLY;
                else
                    r = {r[14:0], 1'b0};
            end
            update = r;
        end
    endfunction

    always @(posedge sample_edge or posedge rst) begin
        if (rst)
            digest <= 16'hFFFF;
        else if (flush)
            digest <= 16'hFFFF;
        else if (valid)
            digest <= update(digest, octet);
    end
endmodule
