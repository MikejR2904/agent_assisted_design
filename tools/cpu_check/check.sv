// Runs each program on the CPU and compares every instruction it finishes and every store with
// what the model did. check.py writes the files and reads what this prints.
module check;
  localparam int WORDS = 4096, LONGEST = 20001, PATIENCE = 64;
  logic clk = 0, rst = 1;
  logic [31:0] imem_addr, imem_rdata, dmem_addr, dmem_wdata, dmem_rdata;
  logic [3:0] dmem_we;
  logic halted, retire_valid;
  logic [31:0] retire_pc, retire_value;
  logic [4:0] retire_rd;
  logic [31:0] imem[0:WORDS-1], dmem[0:WORDS-1];
  logic [71:0] steps[0:LONGEST-1], stores[0:LONGEST-1];
  int file, programs, step, store, quiet, cycles;
  logic over, clocked;
  logic [31:0] imem_last, dmem_last;

  cpu dut (.*);

  always #5 clk = ~clk;
  assign imem_rdata = clocked ? imem_last : imem[imem_addr[13:2]];
  assign dmem_rdata = clocked ? dmem_last : dmem[dmem_addr[13:2]];
  always @(posedge clk) begin
    imem_last <= imem[imem_addr[13:2]];
    dmem_last <= dmem[dmem_addr[13:2]];
  end

  function automatic logic [31:0] lanes(input logic [3:0] we, input logic [31:0] word);
    for (int i = 0; i < 4; i++) lanes[8*i+:8] = we[i] ? word[8*i+:8] : 8'h00;
  endfunction

  task automatic bad(input int n, input string what, input logic [71:0] got, wanted);
    if (!over) $display("bad %0d step %0d %s got %h wanted %h", n, step, what, got, wanted);
    over = 1;
  endtask

  task automatic read(input int n, output logic [71:0] value);
    if ($fscanf(file, "%h", value) != 1) $fatal(1, "program %0d is not whole", n);
  endtask

  task automatic one(input int n);
    int code, data, many, written;
    logic [71:0] got;
    read(n, code);
    read(n, data);
    read(n, many);
    read(n, written);
    for (int i = 0; i < WORDS; i++) begin
      imem[i] = 32'h00000073;
      dmem[i] = 0;
    end
    for (int i = 0; i < code; i++) read(n, imem[i]);
    for (int i = 0; i < data; i++) read(n, dmem[i]);
    for (int i = 0; i < many; i++) read(n, steps[i]);
    for (int i = 0; i < written; i++) read(n, stores[i]);
    step = 0; store = 0; quiet = 0; cycles = 0; over = 0;
    rst <= 1;
    repeat (3) @(posedge clk);
    #1 rst = 0;
    while (!over) begin
      @(posedge clk);
      cycles++;
      quiet++;
      if ((^dmem_we) === 1'bx) bad(n, "write", 72'(dmem_we), 72'h0);
      if (dmem_we !== 4'h0 && !over) begin
        got = {4'h0, 20'(dmem_addr[13:2]), 12'(dmem_we), 4'h0, lanes(dmem_we, dmem_wdata)};
        if (store >= written) bad(n, "extra-store", got, 72'h0);
        else if (got !== stores[store]) bad(n, "store", got, stores[store]);
        for (int i = 0; i < 4; i++)
          if (dmem_we[i]) dmem[dmem_addr[13:2]][8*i+:8] <= dmem_wdata[8*i+:8];
        store++;
      end
      if ((^retire_valid) === 1'bx) bad(n, "valid", 72'(retire_valid), 72'h0);
      if (retire_valid === 1'b1 && !over) begin
        quiet = 0;
        got = {retire_pc, 8'(retire_rd), retire_rd === 5'd0 ? 32'h0 : retire_value};
        if (step >= many) bad(n, "extra", got, 72'h0);
        else if (got !== steps[step]) bad(n, "result", got, steps[step]);
        step++;
      end
      if (step == many && halted === 1'b1 && !over) begin
        if (store != written) bad(n, "missing-store", 72'(store), 72'(written));
        else $display("good %0d steps %0d cycles %0d", n, step, cycles);
        over = 1;
      end
      if (halted !== 1'b0 && step < many && !over) bad(n, "halted", 72'(halted), 72'h0);
      if (quiet > PATIENCE) bad(n, "stuck", 72'(retire_pc), 72'h0);
    end
  endtask

  initial begin
    if (!$value$plusargs("programs=%d", programs)) $fatal(1, "how many programs?");
    clocked = $test$plusargs("clocked");
    file = $fopen("programs.txt", "r");
    if (file == 0) $fatal(1, "there is no programs.txt");
    for (int n = 0; n < programs; n++) one(n);
    $display("checked %0d", programs);
    $finish;
  end
endmodule
