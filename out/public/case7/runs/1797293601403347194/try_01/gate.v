module verified_adder_64bit #(
    parameter DATA_WIDTH = 64,
    parameter STG_WIDTH = 16
) (
    input wire clk,
    input wire rst_n,
    input wire i_en,
    input wire [DATA_WIDTH-1:0] adda,
    input wire [DATA_WIDTH-1:0] addb,
    output wire [DATA_WIDTH:0] result,
    output reg o_en
);
    reg [2:0] valid;
    reg [DATA_WIDTH:0] data;
    assign result = data;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            valid <= 0;
            o_en <= 0;
        end else begin
            {o_en, valid} <= {valid, i_en};
        end
    end
    // Stage 1 computes independent lane sums. Only valid data reaches
    // the resettable output register, so pipeline bubbles need no data reset.
    localparam W = 16;
    localparam N = DATA_WIDTH / W;
    reg [W:0] lane [0:N-1];
    reg [W-1:0] value [0:N-1];
    wire [N:0] carries;
    reg [N:0] c;
    wire [DATA_WIDTH-1:0] total;
    reg [DATA_WIDTH:0] aligned;
    assign carries[0] = 1'b0;
    for (genvar i=0; i<N; i=i+1) begin : add_lane
        always @(posedge clk)
            lane[i] <= adda[i*W +: W] + addb[i*W +: W];
        // Stage 2 propagates one carry bit per lane.
        assign carries[i+1] = lane[i][W] | ((&lane[i][W-1:0]) & carries[i]);
        always @(posedge clk) value[i] <= lane[i][W-1:0];
        // Stage 3 applies the incoming carry independently per lane.
        assign total[i*W +: W] = value[i] + c[i];
    end
    always @(posedge clk) begin
        c <= carries;
        aligned <= {c[N],total};
    end
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) data <= 0;
        else if (valid[2]) data <= aligned;
    end
endmodule
