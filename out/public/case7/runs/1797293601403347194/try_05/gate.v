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
    wire [16:0] step0;
    wire [8:0] c0;
    assign c0[0] = 1'b0;
    assign step0[16] = c0[8];
    for (genvar k = 0; k < 8; k=k+1) begin : add0
        assign {c0[k+1],step0[k*2+:2]} = adda[k*2+:2] + addb[k*2+:2] + c0[k];
    end
    reg [47:0] a1, b1;
    reg [16:0] s1;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            a1 <= 0;
            b1 <= 0;
            s1 <= 0;
        end else begin
            a1 <= adda[63:16];
            b1 <= addb[63:16];
            s1 <= step0;
        end
    end
    wire [16:0] step1;
    wire [8:0] c1;
    assign c1[0] = s1[16];
    assign step1[16] = c1[8];
    for (genvar k = 0; k < 8; k=k+1) begin : add1
        assign {c1[k+1],step1[k*2+:2]} = a1[k*2+:2] + b1[k*2+:2] + c1[k];
    end
    reg [31:0] a2, b2;
    reg [32:0] s2;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            a2 <= 0;
            b2 <= 0;
            s2 <= 0;
        end else begin
            a2 <= a1[47:16];
            b2 <= b1[47:16];
            s2 <= {step1, s1[15:0]};
        end
    end
    wire [16:0] step2;
    wire [8:0] c2;
    assign c2[0] = s2[32];
    assign step2[16] = c2[8];
    for (genvar k = 0; k < 8; k=k+1) begin : add2
        assign {c2[k+1],step2[k*2+:2]} = a2[k*2+:2] + b2[k*2+:2] + c2[k];
    end
    reg [15:0] a3, b3;
    reg [48:0] s3;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            a3 <= 0;
            b3 <= 0;
            s3 <= 0;
        end else begin
            a3 <= a2[31:16];
            b3 <= b2[31:16];
            s3 <= {step2, s2[31:0]};
        end
    end
    wire [16:0] step3;
    wire [8:0] c3;
    assign c3[0] = s3[48];
    assign step3[16] = c3[8];
    for (genvar k = 0; k < 8; k=k+1) begin : add3
        assign {c3[k+1],step3[k*2+:2]} = a3[k*2+:2] + b3[k*2+:2] + c3[k];
    end
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) data <= 0;
        else if (valid[2]) data <= {step3, s3[47:0]};
    end
endmodule