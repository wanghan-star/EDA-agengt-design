// Pulse length capture, including an idle hold and modular wrap.
module pulse_length (
    input wire clock_i,
    input wire reset_n,
    input wire arm,
    input wire pin,
    input wire [11:0] limit,
    output reg [11:0] width,
    output reg strobe,
    output reg too_long
);
    reg [11:0] timestamp;
    reg [11:0] rising;
    reg measuring;
    wire [11:0] elapsed = timestamp - rising;

    always @(posedge clock_i) begin
        if (!reset_n) begin
            timestamp <= 0;
            rising <= 0;
            measuring <= 0;
            width <= 0;
            strobe <= 0;
            too_long <= 0;
        end else begin
            timestamp <= rtlopt_arith_7(timestamp, 12'd1);
            strobe <= 0;
            if (!arm) begin
                measuring <= 0;
            end else if (pin && !measuring) begin
                measuring <= 1;
                rising <= timestamp;
            end else if (!pin && measuring) begin
                width <= elapsed;
                too_long <= elapsed > limit;
                strobe <= 1;
                measuring <= 0;
            end
        end
    end

    function automatic [$bits(timestamp)-1:0] rtlopt_arith_7(input [$bits(timestamp)-1:0] a, input en);
        integer i;
        begin
            rtlopt_arith_7[0] = a[0] ^ en;
            for (i = 1; i < $bits(timestamp); i = i+1)
                rtlopt_arith_7[i] = a[i] ^ (en & !(|(~a << ($bits(timestamp)-i))));
        end
    endfunction
endmodule
