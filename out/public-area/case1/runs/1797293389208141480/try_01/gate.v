module barrel_shifter (input wire [7:0] in, input wire [2:0] ctrl, output wire [7:0] out);
    wire [7:0] stage1 = ({8{~ctrl[1]}} & in) | ({8{ctrl[1]}} & (in >> 2));
    wire [7:0] stage2 = ctrl[0] ? stage1 >> 1 : stage1;
    assign out = ({8{~ctrl[2]}} & stage2) | ({8{ctrl[2]}} & (stage2 >> 4));
endmodule
