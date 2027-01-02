# Proofs

Put a small module in `formal/` that holds the block and the assertions, and list it in `formal/proofs.yaml` with
`id` (PROOF-001), `what`, `top`, `files`, and `depth` when 20 cycles are not enough.

    module commit_checks (input logic clk, rst, ...);
      commit dut (.*);
      logic started = 0;
      always @(posedge clk) begin
        started <= 1;
        if (!started) assume (rst);
        if (started && !rst && valid) assert (!twice);
      end
    endmodule

- The free yosys reads `assert`, `assume` and `cover` inside `always` blocks, and `$past`, `$stable`, `$rose` and
  `$fell`. It does not read `|->`, `##1` or `property`. Write `a |-> b` as `if (a) assert (b);`, and use `$past` for
  what was true a cycle before.
- Before the reset nothing is known. Assume the reset in the first cycle, and check only after it.
- Assume only what the specification promises about the inputs, and name the requirement in a comment. Never assume
  something about the design itself to get a proof: assert it. The person reads every assumption.

When the report says
- **there is a run in which an assertion is wrong**: read `reports/waves/PROOF-001.vcd`. Decide whether the design,
  the assertion or a missing assumption about the inputs is wrong, and show the requirement that decides it.
- **no wrong run was found, but a longer one is not ruled out**: the induction began in a state the design can never
  reach. Assert what makes that state impossible, such as a counter that never exceeds the number of slots. More
  depth helps only sometimes.
- **never reached**: the condition never happens. An assumption may be too strong, or the condition is wrong.
- **not part of what was proven**: the module with this assertion is not below `top`.
- **no end**: prove a smaller size or a smaller block, and report the size.

Never weaken an assertion, or remove it, to get a report without gaps.
