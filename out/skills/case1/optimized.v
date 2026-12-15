module barrel_shifter (in, ctrl, out);
  input  [7:0] in;
  input [2:0] ctrl;
  output [7:0] out;

  // Stage 1: shift right by 2, controlled by ctrl[1]
  wire [7:0] s1;
  assign s1 = ({8{ctrl[1]}} & {2'b00, in[7:2]})
            | ({8{~ctrl[1]}} & in);

  // Stage 2: shift right by 1, controlled by ctrl[0]
  wire [7:0] s2;
  assign s2 = ctrl[0] ? {1'b0, s1[7:1]} : s1;

  // Stage 3: shift right by 4, controlled by ctrl[2]
  assign out = ({8{ctrl[2]}} & {4'b0000, s2[7:4]})
             | ({8{~ctrl[2]}} & s2);
endmodule
