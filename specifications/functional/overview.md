# Purpose and scope

Tensor-V tests one question: do compile-time scheduling and a hardware scoreboard over a scratchpad
beat cache-based execution for matrix products on an in-order RISC-V core?

**Included:** a matrix unit attached to CVA6 with its scratchpad, DMA engine and scoreboard; the
TensorC path that generates code for it; a version of the unit fed from the data cache; the
measurements that compare them; and a chip layout of the unit (DEC-009).

**Not included:** a new RISC-V standard, compatibility with the unfinished Attached Matrix Extension,
floating point in hardware, training, several cores, an operating system, the making of a chip, and any
comparison with TVM or MLIR.

## Who does what

| Part | Responsible for |
| --- | --- |
| TensorC | Tiles, slots, order of operations, address overlap, data the core and the unit share |
| Core | Issues instructions, runs loops, handles interrupts |
| Unit | Order between operations that share a slot, movement of tiles, exact sums |

The unit of work that software hands over is one tile operation: a load, a compute or a store.

## Terms

- **Tile:** 8 x 8 values. An input tile is INT8, a sum tile INT32.
- **Slot:** a place in the scratchpad that holds one tile.
- **K:** the inner dimension of the product.
- **Block of r x c:** r x c sum tiles computed together.

## Position against earlier work

Gemmini (https://github.com/ucb-bar/gemmini) already has a weight-stationary array, a scratchpad,
separate load, execute and store control, and hardware that finds dependencies between them. A
scoreboard over a scratchpad is not new by itself. What this project can add is a measurement of what
each part contributes.
