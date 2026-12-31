// A plain CPU that takes one cycle for each instruction. It is here to try the checker, which has
// to find it right and each of the faults that test_cpu_check.py plants in it wrong.
module cpu (
    input  logic        clk, rst,
    output logic [31:0] imem_addr,
    input  logic [31:0] imem_rdata,
    output logic [31:0] dmem_addr, dmem_wdata,
    input  logic [31:0] dmem_rdata,
    output logic [ 3:0] dmem_we,
    output logic        halted, retire_valid,
    output logic [31:0] retire_pc, retire_value,
    output logic [ 4:0] retire_rd
);
  logic [31:0] x[1:31], pc, next, a, b, i, imm_i, imm_s, imm_b, imm_u, imm_j, y, value, word;
  logic [2:0] f3;
  logic taken, writes, alt;
  assign i = imem_rdata;
  assign f3 = i[14:12];
  assign imem_addr = pc;
  assign a = i[19:15] == 0 ? 0 : x[i[19:15]];
  assign b = i[24:20] == 0 ? 0 : x[i[24:20]];
  assign imm_i = {{20{i[31]}}, i[31:20]};
  assign imm_s = {{20{i[31]}}, i[31:25], i[11:7]};
  assign imm_b = {{20{i[31]}}, i[7], i[30:25], i[11:8], 1'b0};
  assign imm_u = {i[31:12], 12'b0};
  assign imm_j = {{12{i[31]}}, i[19:12], i[20], i[30:21], 1'b0};
  assign y = i[5] ? b : imm_i;
  assign alt = i[30] && (i[5] || f3 == 5);
  assign word = dmem_rdata >> {dmem_addr[1:0], 3'b0};
  assign dmem_addr = a + (i[6:0] == 7'h23 ? imm_s : imm_i);
  assign dmem_wdata = b << {dmem_addr[1:0], 3'b0};
  always_comb begin
    case (f3)
      0: taken = a == b;
      1: taken = a != b;
      4: taken = $signed(a) < $signed(b);
      5: taken = $signed(a) >= $signed(b);
      6: taken = a < b;
      default: taken = a >= b;
    endcase
    value = 0;
    writes = 1;
    next = pc + 4;
    dmem_we = 0;
    case (i[6:0])
      7'h37: value = imm_u;
      7'h17: value = pc + imm_u;
      7'h6f: begin value = pc + 4; next = pc + imm_j; end
      7'h67: begin value = pc + 4; next = (a + imm_i) & ~32'd1; end
      7'h63: begin writes = 0; if (taken) next = pc + imm_b; end
      7'h03:
      case (f3)
        0: value = {{24{word[7]}}, word[7:0]};
        1: value = {{16{word[15]}}, word[15:0]};
        4: value = {24'b0, word[7:0]};
        5: value = {16'b0, word[15:0]};
        default: value = dmem_rdata;
      endcase
      7'h23: begin
        writes = 0;
        if (retire_valid) dmem_we = (f3 == 0 ? 4'h1 : f3 == 1 ? 4'h3 : 4'hf) << dmem_addr[1:0];
      end
      7'h13, 7'h33:
      case (f3)
        0: value = alt ? a - y : a + y;
        1: value = a << y[4:0];
        2: value = {31'b0, $signed(a) < $signed(y)};
        3: value = {31'b0, a < y};
        4: value = a ^ y;
        5: if (alt) value = $signed(a) >>> y[4:0]; else value = a >> y[4:0];
        6: value = a | y;
        default: value = a & y;
      endcase
      default: writes = 0;
    endcase
  end
  assign retire_valid = !rst && !halted;
  assign retire_pc = pc;
  assign retire_rd = writes ? i[11:7] : 0;
  assign retire_value = value;
  always_ff @(posedge clk)
    if (rst) begin
      pc <= 0;
      halted <= 0;
    end else if (!halted) begin
      pc <= next;
      if (i[6:0] == 7'h73) halted <= 1;
      if (retire_rd != 0) x[retire_rd] <= value;
    end
endmodule
