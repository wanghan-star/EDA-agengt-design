// Two little-endian bytes per word. A final lone byte is zero-padded.
module frame_packer (
    input wire sample_edge,
    input wire reset_n,
    input wire flush,
    input wire valid_in,
    output wire ready_in,
    input wire [7:0] octet,
    input wire last_in,
    output reg valid_out,
    input wire ready_out,
    output reg [15:0] word_out,
    output reg [1:0] keep_out,
    output reg last_out
);
    reg waiting;
    reg [7:0] first_byte;

    assign ready_in = reset_n && !flush && (!valid_out || ready_out);

    always @(posedge sample_edge or negedge reset_n) begin
        if (!reset_n) begin
            waiting <= 0;
            first_byte <= 0;
            valid_out <= 0;
            word_out <= 0;
            keep_out <= 0;
            last_out <= 0;
        end else if (flush) begin
            // Drop both an unpaired byte and any pending output.
            waiting <= 0;
            first_byte <= 0;
            valid_out <= 0;
            last_out <= 0;
            keep_out <= 0;
        end else begin
            if (valid_out && ready_out) valid_out <= 0;
            if (valid_in && ready_in) begin
                if (waiting) begin
                    waiting <= 0;
                    valid_out <= 1;
                    word_out <= {octet, first_byte};
                    keep_out <= 2'b11;
                    last_out <= last_in;
                end else if (last_in) begin
                    valid_out <= 1;
                    word_out <= {8'd0, octet};
                    keep_out <= 2'b01;
                    last_out <= 1;
                end else begin
                    first_byte <= octet;
                    waiting <= 1;
                end
            end
        end
    end
endmodule
