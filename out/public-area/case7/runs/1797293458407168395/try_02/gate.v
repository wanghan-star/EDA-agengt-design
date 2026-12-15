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
    localparam N = 5;
    wire [N:0] carry;
    reg [N:0] c;
    wire [DATA_WIDTH-1:0] total;
    reg [DATA_WIDTH:0] aligned;
    assign carry[0] = 1'b0;
    for (genvar i = 0; i < N; i = i+1) begin : add_lane
        localparam LO = i == 0 ? 0 : DATA_WIDTH - (N - i) * (DATA_WIDTH / N);
        localparam HI = DATA_WIDTH - (N - (i+1)) * (DATA_WIDTH / N);
        localparam W = HI - LO;
        reg [W:0] lane;
        reg [W-1:0] value;
        always @(posedge clk) lane <= adda[HI-1:LO] + addb[HI-1:LO];
        // Stage 2 resolves the carry into each lane.
        always @(posedge clk) value <= lane[W-1:0];
        assign carry[i+1] = lane[W] | ((&lane[W-1:0]) & carry[i]);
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
