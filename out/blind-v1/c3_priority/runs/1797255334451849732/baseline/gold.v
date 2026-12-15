// A disabled lane cannot win, even if it has the highest priority.
module issue_selector (
    input  wire [15:0] pending,
    input  wire [15:0] disable_mask,
    input  wire inhibit,
    output reg [3:0] index,
    output reg [15:0] onehot,
    output wire active,
    output wire contended
);
    wire [15:0] eligible = pending & ~disable_mask & {16{!inhibit}};
    integer lane;

    // Lower numbers have higher priority. The idle code is zero.
    always @* begin
        index = 0;
        onehot = 0;
        for (lane = 15; lane >= 0; lane = lane - 1) begin
            if (eligible[lane]) begin
                index = lane[3:0];
                onehot = 16'b1 << lane;
            end
        end
    end

    assign active = |eligible;
    assign contended = |(eligible & ~onehot);
endmodule
