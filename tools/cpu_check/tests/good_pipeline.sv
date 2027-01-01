// A CPU with five stages for cpu_pipeline.md. It is here to try the checker, like good_cpu.sv.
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
  // what the later stages hold
  logic ex_v, alt, taken;
  logic [31:0] ex_pc, ex_i, ex_imm, ex_a, ex_b, a, b, y, value;
  logic [6:0] ex_op;
  logic [4:0] ex_rd;
  logic [2:0] f3;
  logic mem_v, mem_load, mem_end, wb_v, wb_end;
  logic [31:0] mem_pc, mem_value, wb_pc, wb_value, word, loaded;
  logic [4:0] mem_rd, wb_rd;
  logic [2:0] mem_f3;
  logic [1:0] mem_low;

  // fetch: imem_rdata is the instruction at id_pc
  logic id_v, stall, go, stop;
  logic [31:0] id_pc, target, i;
  assign i = imem_rdata;
  assign imem_addr = go ? target : !id_v ? 0 : stall ? id_pc : id_pc + 4;

  // decode
  logic [31:0] x[1:31], id_imm, id_a, id_b;
  logic [6:0] op;
  logic use1, use2;
  assign op = i[6:0];
  assign use1 = !(op inside {7'h37, 7'h17, 7'h6f, 7'h0f, 7'h73});
  assign use2 = op inside {7'h63, 7'h23, 7'h33};
  always_comb
    case (op)
      7'h23: id_imm = {{20{i[31]}}, i[31:25], i[11:7]};
      7'h63: id_imm = {{20{i[31]}}, i[7], i[30:25], i[11:8], 1'b0};
      7'h37, 7'h17: id_imm = {i[31:12], 12'b0};
      7'h6f: id_imm = {{12{i[31]}}, i[19:12], i[20], i[30:21], 1'b0};
      default: id_imm = {{20{i[31]}}, i[31:20]};
    endcase
  function automatic logic [31:0] read(input logic [4:0] r);
    if (r == 0) return 0;
    return wb_v && wb_rd == r ? wb_value : x[r];
  endfunction
  always_comb begin
    id_a = read(i[19:15]);
    id_b = read(i[24:20]);
  end
  assign stall = ex_v && ex_op == 7'h03 && ex_rd != 0 && id_v && !go
      && ((use1 && ex_rd == i[19:15]) || (use2 && ex_rd == i[24:20]));

  // execute
  assign ex_op = ex_i[6:0];
  assign f3 = ex_i[14:12];
  function automatic logic [31:0] newest(input logic [4:0] r, input logic [31:0] old);
    if (r == 0) return 0;
    if (mem_v && mem_rd == r) return mem_value;
    return wb_v && wb_rd == r ? wb_value : old;
  endfunction
  always_comb begin
    a = newest(ex_i[19:15], ex_a);
    b = newest(ex_i[24:20], ex_b);
    y = ex_op == 7'h33 ? b : ex_imm;
    alt = ex_i[30] && (ex_op == 7'h33 || f3 == 5);
    case (f3)
      0: taken = a == b;
      1: taken = a != b;
      4: taken = $signed(a) < $signed(b);
      5: taken = $signed(a) >= $signed(b);
      6: taken = a < b;
      default: taken = a >= b;
    endcase
    target = (ex_op == 7'h67 ? a + ex_imm : ex_pc + ex_imm) & ~32'd1;
    go = ex_v && (ex_op == 7'h6f || ex_op == 7'h67 || (ex_op == 7'h63 && taken));
    case (ex_op)
      7'h37: value = ex_imm;
      7'h17: value = ex_pc + ex_imm;
      7'h6f, 7'h67: value = ex_pc + 4;
      default:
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
    endcase
  end
  assign dmem_addr = a + ex_imm;
  assign dmem_wdata = b << {dmem_addr[1:0], 3'b0};
  assign dmem_we = ex_v && ex_op == 7'h23 && !rst
      ? (f3 == 0 ? 4'h1 : f3 == 1 ? 4'h3 : 4'hf) << dmem_addr[1:0] : 4'h0;

  // memory, then write back
  assign word = dmem_rdata >> {mem_low, 3'b0};
  always_comb
    case (mem_f3)
      0: loaded = {{24{word[7]}}, word[7:0]};
      1: loaded = {{16{word[15]}}, word[15:0]};
      4: loaded = {24'b0, word[7:0]};
      5: loaded = {16'b0, word[15:0]};
      default: loaded = word;
    endcase
  assign retire_valid = wb_v;
  assign retire_pc = wb_pc;
  assign retire_rd = wb_rd;
  assign retire_value = wb_value;

  always_ff @(posedge clk)
    if (rst) begin
      {id_v, ex_v, mem_v, wb_v, halted, stop, mem_end, wb_end} <= 0;
    end else begin
      id_pc <= imem_addr;
      id_v <= 1;
      if (ex_v && ex_op == 7'h73) stop <= 1;
      ex_v <= id_v && !go && !stall && !stop && !(ex_v && ex_op == 7'h73);
      ex_pc <= id_pc;
      ex_i <= i;
      ex_imm <= id_imm;
      ex_a <= id_a;
      ex_b <= id_b;
      ex_rd <= op inside {7'h63, 7'h23, 7'h0f, 7'h73} ? 5'd0 : i[11:7];
      mem_v <= ex_v;
      mem_load <= ex_op == 7'h03;
      mem_end <= ex_v && ex_op == 7'h73;
      mem_pc <= ex_pc;
      mem_rd <= ex_rd;
      mem_value <= value;
      mem_f3 <= f3;
      mem_low <= dmem_addr[1:0];
      wb_v <= mem_v;
      wb_end <= mem_end;
      wb_pc <= mem_pc;
      wb_rd <= mem_rd;
      wb_value <= mem_load ? loaded : mem_value;
      if (wb_end) halted <= 1;
      if (wb_v && wb_rd != 0) x[wb_rd] <= wb_value;
    end
endmodule
