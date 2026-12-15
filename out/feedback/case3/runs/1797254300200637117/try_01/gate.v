module fixed_point_subtractor #(
	parameter Q = 15,
	parameter N = 32
	)
	(
    input [N-1:0] a,
    input [N-1:0] b,
    output [N-1:0] c
    );

reg [N-1:0] res;
wire [N-2:0] a_m = a[N-2:0];
wire [N-2:0] b_m = b[N-2:0];
wire same_sign = (a[N-1] == b[N-1]);
wire a_gt_b = (a_m > b_m);
wire [N-2:0] mag = same_sign ? (a_m - b_m) : (a_m + b_m);
wire mag_zero = ~(|(a_m | b_m));
wire res_sign = same_sign ? a[N-1] :
                ((a[N-1] == 1'b0) ? (a_gt_b ? 1'b0 : ~mag_zero) :
                                     (a_gt_b ? ~mag_zero : 1'b0));

assign c = res;

always @(a,b) begin
	res = {res_sign, mag};
end
endmodule
