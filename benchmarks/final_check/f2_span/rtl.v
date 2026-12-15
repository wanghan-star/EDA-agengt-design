// Split a transfer of 1..32 bytes at a 32-byte line boundary.
module line_span (
    input wire [8:0] addr,
    input wire [4:0] length_m1,
    input wire reverse,
    output reg [5:0] bytes_first,
    output reg [5:0] bytes_second,
    output reg [8:0] last,
    output reg wrapped
);
    wire [5:0] length = length_m1 + 6'd1;
    always @* begin
        if (reverse) begin
            last = addr - length_m1;
            wrapped = addr < length_m1;
            if (length > addr[4:0] + 6'd1) begin
                bytes_first = addr[4:0] + 6'd1;
                bytes_second = length - addr[4:0] - 1;
            end else begin
                bytes_first = length;
                bytes_second = 0;
            end
        end else begin
            last = addr + length_m1;
            wrapped = (addr + {5'b0,length_m1}) > 10'd511;
            if (length > 6'd32 - addr[4:0]) begin
                bytes_first = 6'd32 - addr[4:0];
                bytes_second = length - (6'd32 - addr[4:0]);
            end else begin
                bytes_first = length;
                bytes_second = 0;
            end
        end
    end
endmodule
