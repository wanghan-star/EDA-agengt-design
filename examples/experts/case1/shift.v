module barrel_shifter (input wire [7:0] in, input wire [2:0] ctrl, output wire [7:0] out);
    assign out = in >> ctrl;
endmodule
