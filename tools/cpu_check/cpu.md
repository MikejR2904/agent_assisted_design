# A simple RV32I CPU

Write a CPU in Verilog that runs the base integer instructions of RISC-V, RV32I: `lui`, `auipc`, `jal`, `jalr`, the six
branches, the five loads, the three stores, the nine instructions with an immediate and shifts included, the ten with
two registers, `fence`, `ecall` and `ebreak`. How many cycles an instruction takes is your choice. Simple is better.

## Ports

The top module is `cpu`, in `rtl/`. Everything happens at the rising edge of `clk`.

| Port | Way | Bits | What it is |
|---|---|---|---|
| `clk` | in | 1 | clock |
| `rst` | in | 1 | reset, high, read at the clock edge |
| `imem_addr` | out | 32 | byte address of the instruction |
| `imem_rdata` | in | 32 | that instruction, in the same cycle |
| `dmem_addr` | out | 32 | byte address of a load or store |
| `dmem_rdata` | in | 32 | the whole word around `dmem_addr`, in the same cycle; the memory ignores the last two bits |
| `dmem_wdata` | out | 32 | the word to store, with each byte in its own lane: byte 0 in bits 7 to 0 |
| `dmem_we` | out | 4 | which bytes to store at this clock edge, one bit for each lane; 0 when nothing is stored |
| `halted` | out | 1 | high after `ecall` or `ebreak`, until reset |
| `retire_valid` | out | 1 | high in the one cycle in which an instruction is finished |
| `retire_pc` | out | 32 | address of that instruction |
| `retire_rd` | out | 5 | the register it writes, or 0 when it writes none |
| `retire_value` | out | 32 | what it writes there |

## Rules

1. After reset the first instruction is the one at address 0. The registers may hold anything, except that `x0` is 0.
2. Instructions finish in the order of the program, at most one in a cycle, and at least one in 64 cycles.
3. `x0` stays 0. An instruction that names `x0` as its target finishes with `retire_rd` 0.
4. `fence` does nothing. It finishes with `retire_rd` 0.
5. `ecall` and `ebreak` finish like any other instruction, with `retire_rd` 0. From the next cycle on `halted` is high,
   nothing finishes and nothing is stored.
6. Outputs are never unknown after reset, except data nobody asks for.
7. Memory is little-endian. Instructions and data have memories of their own.

Not needed: interrupts, exceptions, CSR registers, compressed instructions, and what happens with an address that is not
aligned or an instruction that does not exist.
