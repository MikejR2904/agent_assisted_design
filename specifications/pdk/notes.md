# Technology

There are two targets from the same Verilog.

- **FPGA board:** for tests and measurements. It is not chosen yet (DEC-005). When it is, add its part number,
  block memory sizes and the memory delay to `values.yaml`, and run the check to see what rests on them.
- **Chip layout:** for the steps from synthesis to sign-off (DEC-009). An FPGA infers block memory
  and a chip flow does not, so each memory needs a wrapper with a version for each target.

The memories of SKY130 have one port for reading and writing and one for reading only. The scratchpad needs up to
five accesses in a cycle (REQ-ARCH-006). Decide how it is split into banks before the Verilog is written.

Never compare the clock or area of the two targets with each other.
