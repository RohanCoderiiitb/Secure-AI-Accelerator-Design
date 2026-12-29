//=====================================================================
// mask_rng.sv -- SIMULATION-ONLY mask generator (xorshift64*)
//
// One instance per PE column. `advance` is wired to wt_load, so a fresh
// mask is drawn for every weight injected at the array's north boundary.
// During a wt_load pulse the splitter sees the PRE-advance value, the PE
// latches it at the clock edge, and the generator advances at the same
// edge (non-blocking).
//
// Pipelined for 100 MHz: the generator runs TWO steps ahead and the 64-bit
// output multiply  out(s) = (s * C)[63 -: W]  is split over two advances,
// using  s*C mod 2^64 = s*C_lo + ((s[31:0]*C_hi) mod 2^32) << 32,
// C = {C_hi, C_lo}:
//   s2  = state two steps after the current mask's state
//   pa  = s1 * C_lo            (s1 = state one step after it)
//   pb  = (s1[31:0] * C_hi) mod 2^32
//   r   = current mask, registered
// On advance: r <= (pa + (pb << 32))[63 -: W];  pa, pb <= partials of s2;
// s2 <= step(s2). Every register-to-register path holds one half of the
// multiply (or the final add), and r drives the splitter from a flip-flop.
// The mask sequence and its timing at the port are bit-identical to the
// original version, where r = out(state) was combinational.
//
// NOT for silicon. A real design needs a TRNG (+ conditioner). The
// simulator-independent PRNG is used for the same reason sca_capture.vh
// uses it: reproducible leakage results across tools.
// Give every column a DIFFERENT SEED -- identical masks across columns
// would leak W_i - W_j (see phase1_design.tex, decision 4).
//=====================================================================
module mask_rng #(
    parameter W    = 32,                 // 1..64
    parameter [63:0] SEED = 64'd1
) (
    input  wire         clk,
    input  wire         reset_n,
    input  wire         advance,
    output reg  [W-1:0] r
);
    localparam [63:0] C    = 64'd2685821657736338717;
    localparam [31:0] C_LO = C[31:0];
    localparam [31:0] C_HI = C[63:32];

    function [63:0] step(input [63:0] s);
        reg [63:0] x1, x2;
        begin
            x1   = s  ^ (s  >> 12);
            x2   = x1 ^ (x1 << 25);
            step = x2 ^ (x2 >> 27);
        end
    endfunction

    function [63:0] part_a(input [63:0] s);      // s * C_lo
        part_a = s * {32'd0, C_LO};
    endfunction

    function [31:0] part_b(input [63:0] s);      // (s[31:0] * C_hi) mod 2^32
        part_b = s[31:0] * C_HI;
    endfunction

    function [W-1:0] finish(input [63:0] a, input [31:0] b);
        reg [63:0] p;
        begin
            p      = a + {b, 32'd0};
            finish = p[63 -: W];                 // upper bits are the best bits
        end
    endfunction

    localparam [63:0]  S0 = 64'd88172645463325252 + SEED;   // reset state
    localparam [63:0]  S1 = step(S0);
    localparam [63:0]  S2 = step(S1);
    localparam [63:0]  PA0 = part_a(S1);
    localparam [31:0]  PB0 = part_b(S1);
    localparam [W-1:0] R0  = finish(part_a(S0), part_b(S0));

    reg [63:0] s2;
    reg [63:0] pa;
    reg [31:0] pb;

    always @(posedge clk) begin
        if (!reset_n) begin
            s2 <= S2;
            pa <= PA0;
            pb <= PB0;
            r  <= R0;
        end else if (advance) begin
            s2 <= step(s2);
            pa <= part_a(s2);
            pb <= part_b(s2);
            r  <= finish(pa, pb);
        end
    end
endmodule
