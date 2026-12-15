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
    // Stage 1 adds independent, possibly unequal slices.
    // The valid shift register masks all pipeline bubbles after reset.
    localparam N = 10;
    wire [N-1:0] g, p;
    wire [N:0] carry;
    reg [N:0] c;
    wire [DATA_WIDTH-1:0] total;
    reg [DATA_WIDTH:0] aligned;
    assign carry[0] = 1'b0;
    for (genvar i = 0; i < N; i = i+1) begin : add_lane
        localparam LO = i * DATA_WIDTH / N;
        localparam HI = (i+1) * DATA_WIDTH / N;
        localparam W = HI - LO;
        reg [W:0] lane;
        reg [W-1:0] value;
        localparam S = W > 3 ? 3 : W / 2;
        wire [S:0] lo_sum = adda[LO+:S] + addb[LO+:S];
        wire [W-S:0] hi_sum = adda[HI-1:LO+S] + addb[HI-1:LO+S] + lo_sum[S];
        always @(posedge clk) lane <= {hi_sum, lo_sum[S-1:0]};
        // Stage 2 resolves the carry into each lane.
        always @(posedge clk) value <= lane[W-1:0];
        assign g[i] = lane[W];
        assign p[i] = &lane[W-1:0];
        if (i < 2) assign carry[i+1] = g[i] | (p[i] & carry[i]);
        else assign carry[i+1] = g[i] | (p[i] & g[i-1]) | (&p[i:i-1] & g[i-2]) | (&p[i:i-2] & carry[i-2]);
        // Stage 3 applies each incoming carry independently.
        assign total[HI-1:LO] = value + c[i];
    end
    always @(posedge clk) begin
        c <= carry;
        aligned <= {c[N],total};
    end
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) data <= 0;
        else if (valid[2]) data <= aligned;
    end
endmodule
