//Requantization block design
//Essential to convert the 32 bit acc to INT8
//Adopts tflite's quantization algorithm to convert to INT8

module requantize #(
    parameter N    = 8,
    parameter ACCW = 32,
    parameter MW   = 32,
    parameter SW   = 6
)(
    input wire                   clk,
    input wire                   reset_n,
    input wire                   valid_in,
    input wire signed [ACCW-1:0] acc_in,
    input wire signed [ACCW-1:0] bias_in,
    input wire signed [MW-1:0]   m0_in,
    input wire        [SW-1:0]   shift_in,
    output reg                   valid_out,
    output reg        [N-1:0]    q_out,
    output reg                   sat_out
);

    localparam PW   = ACCW + MW;
    localparam LH   = MW / 2;                    // m0 is split into a high and a low half
    localparam signed [N-1:0]  Q_HI   =  (1 <<< (N-1)) - 1;
    localparam signed [N-1:0]  Q_LO   = -(1 <<< (N-1));
    localparam signed [PW-1:0] LIM_HI =  (1 <<< (N-1)) - 1;
    localparam signed [PW-1:0] LIM_LO = -(1 <<< (N-1));
    localparam        [PW-1:0] ONE    = {{(PW-1){1'b0}}, 1'b1};

    //5-stage pipeline, one result per cycle (100 MHz at the slow corner; the
    //earlier 3-stage version did the full ACCW x MW product, and the
    //round + shift + clamp, in one cycle each)
    //Stage 1: addition with the bias
    //Stage 2: the two partial products acc x m0[LH-1:0], acc x m0[MW-1:LH]
    //Stage 3: partial products combined, + rounding constant
    //Stage 4: arithmetic shift
    //Stage 5: final bounds check, clamping accordingly
    //q_out = clamp((acc + bias) * m0 + round) >>> shift), as before

    //Pipeline register for stage 1
    reg v1;
    reg signed [ACCW-1:0] biased_s1;
    reg signed [MW-1:0]   m0_s1;
    reg        [SW-1:0]   sh_s1;

    //Pipeline register for stage 2
    wire signed [ACCW+LH:0]      pl = biased_s1 * $signed({1'b0, m0_s1[LH-1:0]});
    wire signed [ACCW+MW-LH-1:0] ph = biased_s1 * $signed(m0_s1[MW-1:LH]);
    wire signed [PW-1:0] round_add  = (sh_s1 == 0) ? {PW{1'b0}} : (ONE <<< (sh_s1 - 1));
    reg v2;
    reg signed [ACCW+LH:0]      pl_s2;
    reg signed [ACCW+MW-LH-1:0] ph_s2;
    reg signed [PW-1:0]         ra_s2;
    reg        [SW-1:0]         sh_s2;

    //Pipeline register for stage 3
    reg v3;
    reg signed [PW-1:0] sum_s3;
    reg        [SW-1:0] sh_s3;

    //Pipeline register for stage 4
    reg v4;
    reg signed [PW-1:0] scaled;
    wire                over_hi = (scaled > LIM_HI);
    wire                over_lo = (scaled < LIM_LO);

    always @(posedge clk) begin
        if(!reset_n) begin
            v1        <= 1'b0;
            biased_s1 <= {ACCW{1'b0}};
            m0_s1     <= {MW{1'b0}};
            sh_s1     <= {SW{1'b0}};
            v2        <= 1'b0;
            pl_s2     <= {(ACCW+LH+1){1'b0}};
            ph_s2     <= {(ACCW+MW-LH){1'b0}};
            ra_s2     <= {PW{1'b0}};
            sh_s2     <= {SW{1'b0}};
            v3        <= 1'b0;
            sum_s3    <= {PW{1'b0}};
            sh_s3     <= {SW{1'b0}};
            v4        <= 1'b0;
            scaled    <= {PW{1'b0}};
            q_out     <= {N{1'b0}};
            sat_out   <= 1'b0;
            valid_out <= 1'b0;
        end
        else begin
            //Stage 1
            v1        <= valid_in;
            biased_s1 <= acc_in + bias_in;
            m0_s1     <= m0_in;
            sh_s1     <= shift_in;
            //Stage 2
            v2      <= v1;
            pl_s2   <= pl;
            ph_s2   <= ph;
            ra_s2   <= round_add;
            sh_s2   <= sh_s1;
            //Stage 3
            v3      <= v2;
            sum_s3  <= pl_s2 + (ph_s2 <<< LH) + ra_s2;
            sh_s3   <= sh_s2;
            //Stage 4
            v4      <= v3;
            scaled  <= sum_s3 >>> sh_s3;
            //Stage 5
            valid_out <= v4;
            sat_out   <= over_hi | over_lo;
            q_out     <= (over_hi) ? Q_HI : ((over_lo) ? Q_LO : scaled[N-1:0]);
        end
    end

endmodule
