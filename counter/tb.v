`timescale 1ns/1ps
module tb;
    reg clk = 0, rst_n = 0, en = 0;
    wire [7:0] count;
    reg  [7:0] expect_count = 0;
    integer i, errors = 0;
    counter dut (.clk(clk), .rst_n(rst_n), .en(en), .count(count));
    always #5 clk = ~clk;
    initial begin
        repeat (2) @(negedge clk);
        if (count !== 8'd0) errors = errors + 1;
        rst_n = 1;
        for (i = 0; i < 1000; i = i + 1) begin
            en = (i < 300) ? 1'b1 : $random;       // long run first, to force wraparound
            @(negedge clk);
            if (en) expect_count = expect_count + 1;
            if (count !== expect_count) errors = errors + 1;
        end
        rst_n = 0; #1; if (count !== 8'd0) errors = errors + 1;
        if (errors == 0) $display("TEST PASSED"); else $display("TEST FAILED %0d", errors);
        $finish;
    end
endmodule
