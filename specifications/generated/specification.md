# Tensor-V 0.1.0

Not locked: 19 gaps are open. See gap-report.yaml.

## Functional

### Purpose and scope


Tensor-V tests one question: do compile-time scheduling and a hardware scoreboard over a scratchpad
beat cache-based execution for matrix products on an in-order RISC-V core?

**Included:** a matrix unit attached to CVA6 with its scratchpad, DMA engine and scoreboard; the
TensorC path that generates code for it; a version of the unit fed from the data cache; the
measurements that compare them; and a chip layout of the unit (DEC-009).

**Not included:** a new RISC-V standard, compatibility with the unfinished Attached Matrix Extension,
floating point in hardware, training, several cores, an operating system, the making of a chip, and any
comparison with TVM or MLIR.

##### Who does what

| Part | Responsible for |
| --- | --- |
| TensorC | Tiles, slots, order of operations, address overlap, data the core and the unit share |
| Core | Issues instructions, runs loops, handles interrupts |
| Unit | Order between operations that share a slot, movement of tiles, exact sums |

The unit of work that software hands over is one tile operation: a load, a compute or a store.

##### Terms

- **Tile:** 8 x 8 values. An input tile is INT8, a sum tile INT32.
- **Slot:** a place in the scratchpad that holds one tile.
- **K:** the inner dimension of the product.
- **Block of r x c:** r x c sum tiles computed together.

##### Position against earlier work

Gemmini (https://github.com/ucb-bar/gemmini) already has a weight-stationary array, a scratchpad,
separate load, execute and store control, and hardware that finds dependencies between them. A
scoreboard over a scratchpad is not new by itself. What this project can add is a measurement of what
each part contributes.

### Requirements

- **REQ-FUNC-001** The unit must multiply INT8 matrices and add the products in INT32, exactly, for a K of at most 131,071. *Shown by TEST-002, TEST-004.*
- **REQ-FUNC-002** An INT8 result must be (sum + 2^(shift - 1)) >> shift, limited to -128 to 127, without overflow in the addition. A shift of 0 adds nothing. *Shown by TEST-002. Rests on DEC-003.*
- **REQ-FUNC-003** Each instruction must act as interface/instructions.csv says. *Shown by TEST-001, TEST-004.*
- **REQ-FUNC-004** A configuration value must apply to later operations only, also while earlier ones wait. *Shown by TEST-004. Rests on REQ-FUNC-003.*
- **REQ-FUNC-005** A tile operation is complete when its result can be seen by every later tile operation. FENCE_TILE must return only when all earlier ones are complete. *Shown by TEST-003, TEST-004. Rests on REQ-FUNC-003.*
- **REQ-FUNC-006** TensorC must accept INT8 inputs with INT32 sums and refuse every other type for this target with a message that names the type. *Shown by TEST-006.*
- **REQ-FUNC-007** TensorC must split every M x K x N product with sizes of at most 512 into tiles, including edges that do not fill a tile. *Shown by TEST-006.*
- **REQ-FUNC-008** TensorC must never plan more than 96 input slots and 8 sum slots in a buffer. *Shown by TEST-006. Rests on REQ-ARCH-005.*
- **REQ-FUNC-009** TensorC must emit exactly the instructions of interface/instructions.csv. *Shown by TEST-006. Rests on REQ-FUNC-003.*
- **REQ-FUNC-010** TensorC must offer two orders. One loads, computes and stores block by block. The other loads the next block while the array works on this one. *Shown by TEST-006.*
- **REQ-FUNC-011** When the hazard checks are off, TensorC must insert FENCE_TILE wherever a hazard could occur. *Shown by TEST-006. Rests on REQ-ARCH-013, REQ-FUNC-005.*
- **REQ-FUNC-012** TensorC must insert FENCE_TILE between a load and a store whose addresses overlap. *Shown by TEST-006. Rests on REQ-ARCH-009.*
- **REQ-FUNC-013** The same source and settings must give the same program each time. *Shown by TEST-006.*
- **REQ-FUNC-014** After reset every slot must be free, the queues empty, the error status 0 and the hazard checks on. The contents of the slots are undefined. *Shown by TEST-003.*

### Values

| Value | Number | Unit | Source |
| --- | --- | --- | --- |
| array.side | 8 | cells | proposal 4.1 |
| array.peak | 64 | MAC per cycle | one MAC per cell; the proposal says 128, which counts multiply and add |
| array.compute_cycles | 8 | cycles | one input row per cycle |
| array.max_k | 131,071 | products | largest sum of INT8 products that INT32 holds |
| result.least | -128 | none | INT8 |
| result.most | 127 | none | INT8 |
| result.int32_bytes | 4 | bytes | INT32 |
| tile.input_bytes | 64 | bytes | INT8 |
| tile.sum_bytes | 256 | bytes | INT32 |
| spm.bytes | 16,384 | bytes | proposal 4.1 |
| spm.buffers | 2 | buffers | proposal 4.1 |
| spm.buffer_bytes | 8,192 | bytes | proposal 4.1 |
| spm.input_slots | 96 | slots per buffer | proposal 4.1 |
| spm.sum_slots | 8 | slots per buffer | proposal 4.1 |
| spm.last_input_slot | 95 | slot number | slots count from 0 |
| spm.last_sum_slot | 7 | slot number | slots count from 0 |
| scoreboard.slots | 208 | slots | all slots of both buffers |
| isa.input_slot_bits | 7 | bits | proposed |
| isa.sum_slot_bits | 3 | bits | proposed |
| queue.depth | 8 | operations | proposed |
| bus.bits | 64 | bits | AxiDataWidth of cv64a6_imafdc_sv39 |
| bus.tile_cycles | 8 | cycles | one transfer per cycle |
| block.rows | 2 | tiles | proposed |
| block.columns | 4 | tiles | proposed |
| block.k | 64 | products | proposal 4.1 |
| block.k_tiles | 8 | tiles | tiles along K |
| block.max_k | 128 | products | input slots of one buffer |
| block.array_cycles | 512 | cycles | one compute for each pair of tiles |
| block.bus_cycles | 448 | cycles | every tile loaded once, INT8 results |
| shape.max | 512 | elements | proposal 6 |
| core.cache_bytes | 16,384 | bytes | proposal 5 |
| core.cache_ways | 4 | ways | proposal 5 |
| core.cache_line_bytes | 64 | bytes | proposal 5; the CVA6 default is 16 |
| baseline.cache_bytes_large | 32,768 | bytes | core cache plus scratchpad |
| baseline.input_slots | 16 | slots | proposed |
| jitter.runs | 1,000 | runs | proposed |
| jitter.percentile | 99 | percent | proposal 6 |
| jitter.runs_above | 10 | runs | proposed |
| h1.points | 10 | percentage points | proposed |
| h2.ratio | 0.5 | ratio | proposed |
| h2.interval | 95 | percent | proposed |
| h3.percent | 5 | percent | proposed |
| verification.programs | 100,000 | programs | proposed |
| verification.cache_rounds | 1,000 | rounds | proposed |

## Architectural

### Block diagram

```mermaid
flowchart TD
    TensorC[TensorC] -->|custom-0 program| Core[CVA6 core]
    Core -->|CV-X-IF| Queues[Issue queues]
    Queues --> Scoreboard[Scoreboard]
    Scoreboard --> DMA[DMA engine]
    Scoreboard --> Array[8 x 8 array]
    Core --> Cache[Data cache]
    Cache --> Bus[Memory bus]
    DMA --> Bus
    DMA <--> Scratchpad[Scratchpad, two buffers]
    Array <--> Scratchpad
```

### Capacity and bandwidth for each block shape

| rows | columns | largest K in one buffer | bus time / array time with INT8 results | bus time / array time with INT32 results |
| --- | --- | --- | --- | --- |
| 1 | 1 | 384 | 2.125 | 2.5 |
| 1 | 2 | 256 | 1.625 | 2.0 |
| 2 | 2 | 192 | 1.125 | 1.5 |
| 2 | 4 | 128 | 0.875 | 1.25 |
| 1 | 8 | 80 | 1.25 | 1.625 |

### Why the architecture is as it is


- **Hazards.** A small model of the unit computed a product of 2 x 4 tiles with K = 64. With only
  read-after-write checked the product was wrong; with write-after-read as well it was right.
  Write-after-write never mattered, because one engine loads in order. It is kept to protect changes.
- **Bandwidth.** `capacity.csv` assumes K = 64, a 64-bit bus and every tile loaded anew for each
  block. Above 1 the bus limits the unit. Of these shapes only 2 x 4 keeps the array busy, and only
  with INT8 results.
- **Roofline.** Sum slots limit how often a loaded tile is used. A larger matrix does not change that
  by itself, so the curve may look nearly flat from 64 to 512. Vary block shape and bus width too.
- **Depth.** The proposal says a K above 64 forces buffer swapping. By capacity it depends on the block:
  see the third column of `capacity.csv`.

### Requirements

- **REQ-ARCH-001** The array must have 8 x 8 cells and do 64 multiply-accumulates per cycle when full. *Shown by TEST-002, TEST-007.*
- **REQ-ARCH-002** One COMPUTE_TILE must occupy the array for 8 cycles. The next must follow without a gap when its tiles are ready. *Shown by TEST-007. Rests on REQ-ARCH-001.*
- **REQ-ARCH-003** The next weights must be loadable while the current ones are in use, so that changing weights costs no array cycle. *Shown by TEST-007. Rests on REQ-ARCH-002.*
- **REQ-ARCH-004** The base core must be CVA6 as RV64GC, the same in every configuration. *Shown by TEST-009.*
- **REQ-ARCH-005** The scratchpad must hold 16,384 bytes in 2 buffers, each with 96 input slots and 8 sum slots. *Shown by TEST-002.*
- **REQ-ARCH-006** In one cycle the scratchpad must serve one input row, one weight row, one row of sums read, one row of sums written, and one DMA transfer to the other buffer. *Shown by TEST-007. Rests on REQ-ARCH-002, REQ-ARCH-005.*
- **REQ-ARCH-007** Input and sum buffers must be chosen separately, so that partial sums stay in place when the input buffer changes. *Shown by TEST-004. Rests on REQ-ARCH-005.*
- **REQ-ARCH-008** The DMA engine must have its own port to the memory bus and use physical addresses. *Shown by TEST-003. Rests on DEC-006, ASM-001.*
- **REQ-ARCH-009** Loads must run in program order among themselves, and stores too. A load and a store may overtake each other. *Shown by TEST-004. Rests on REQ-ARCH-008.*
- **REQ-ARCH-010** For each of the 208 slots the scoreboard must record whether a write waits and how many reads wait. *Shown by TEST-003.*
- **REQ-ARCH-011** An operation must start only when every earlier write to a slot it reads is done, and every earlier read and write of a slot it writes is done. *Shown by TEST-003, TEST-004, TEST-010. Rests on REQ-ARCH-010.*
- **REQ-ARCH-012** An operation must wait only for earlier ones. Two operations without a shared slot that use different units must be able to overlap. *Shown by TEST-003, TEST-007. Rests on REQ-ARCH-010.*
- **REQ-ARCH-013** A switch must turn the hazard checks off. *Shown by TEST-004. Rests on REQ-ARCH-011.*
- **REQ-ARCH-014** A waiting operation must not stop the core. The core must wait only when a queue of 8 operations is full or at FENCE_TILE. *Shown by TEST-007.*
- **REQ-ARCH-015** Before a load, all earlier writes of the core to that memory must have left its write buffer. *Shown by TEST-008. Rests on DEC-004.*
- **REQ-ARCH-016** After a store and a FENCE_TILE, the core must not read an old value from its data cache. *Shown by TEST-008, TEST-010. Rests on DEC-004, ASM-002.*
- **REQ-ARCH-017** The unit must use the clock and the reset of the core. *Shown by TEST-009.*
- **REQ-ARCH-018** The unit must count cycles in which the array works, in which an operation waits for a slot, in which the bus moves tiles, and in which the core waits for a queue. *Shown by TEST-007.*

## Interface

### Instructions

| instruction | opcode | funct3 | funct7 | rs1 | rs2 | rd | effect |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CONFIG_TILE | 0001011 | 0 | 1 | value | 0 load stride, 1 store stride, 2 shift, 3 hazard checks on or off | x0 | Sets a value for later operations |
| LOAD_TILE | 0001011 | 0 | 2 | memory address | input slot [6:0], buffer [7], rows [11:8], columns [15:12] | x0 | Memory to input slot |
| COMPUTE_TILE | 0001011 | 0 | 3 | input slot [6:0], buffer [7] | weight slot [6:0], buffer [7], sum slot [10:8], sum buffer [11], add [12] | x0 | sum = input x weight, plus the old sum if add is 1 |
| STORE_TILE | 0001011 | 0 | 4 | memory address | sum slot [2:0], buffer [3], INT32 [4], rows [11:8], columns [15:12] | x0 | Sum slot to memory, as INT8 or INT32 |
| FENCE_TILE | 0001011 | 0 | 5 | none | none | status | Waits for all earlier tile operations, then returns 0 or an error code and clears it |

### Error codes

| code | meaning | raised by |
| --- | --- | --- |
| 0 | No error |  |
| 1 | Slot number out of range | LOAD_TILE, COMPUTE_TILE |
| 2 | Rows or columns out of range | LOAD_TILE, STORE_TILE |
| 3 | Address not aligned | STORE_TILE with INT32 |
| 4 | Bus error on a load | LOAD_TILE |
| 5 | Bus error on a store | STORE_TILE |

### Requirements

- **REQ-IFACE-001** The unit must connect through CV-X-IF and use only its issue, commit and result parts. *Shown by TEST-003. Rests on ASM-001.*
- **REQ-IFACE-002** No tile operation may start before the core commits it. A killed one must leave no trace. *Shown by TEST-003, TEST-005, TEST-010. Rests on REQ-IFACE-001.*
- **REQ-IFACE-003** Every accepted and committed instruction must return exactly one result. For all but FENCE_TILE this must happen when it enters its queue. *Shown by TEST-003. Rests on REQ-IFACE-001, ASM-003.*
- **REQ-IFACE-004** An instruction with an unknown funct7 must be refused, so that the core raises an illegal instruction. *Shown by TEST-005. Rests on REQ-IFACE-001.*
- **REQ-IFACE-005** Rows and columns must lie between 1 and 8. Values outside them must not be read from or written to memory. The rest of a loaded tile must become 0. *Shown by TEST-004.*
- **REQ-IFACE-006** An input slot above 95, a size outside its limits, or an INT32 store to an address that is no multiple of 4 must set the error status and change no memory. *Shown by TEST-005. Rests on REQ-IFACE-005.*
- **REQ-IFACE-007** A bus error must set the error status. No later store may change memory until FENCE_TILE has returned the status. *Shown by TEST-005. Rests on REQ-FUNC-005.*
- **REQ-IFACE-008** The port to memory must be an AXI4 master of 64 bits and move one transfer per cycle when memory is ready. *Shown by TEST-007. Rests on REQ-ARCH-008.*

## Ppa

### Configurations to compare

| name | array | memory path | hazard checks | order of operations | purpose |
| --- | --- | --- | --- | --- | --- |
| S | none | data cache | none | tiled software | Context: the baseline of the proposal |
| C | 8 x 8 | data cache | on | optimised | The fair baseline |
| T00 | 8 x 8 | scratchpad and DMA | off | simple | Scratchpad alone |
| T10 | 8 x 8 | scratchpad and DMA | on | simple | Adds the scoreboard |
| T01 | 8 x 8 | scratchpad and DMA | off | optimised | Adds the compile-time order |
| T11 | 8 x 8 | scratchpad and DMA | on | optimised | Tensor-V |

### Metrics

| metric | definition |
| --- | --- |
| array occupancy | cycles in which at least one cell does a useful MAC / all cycles |
| cell use | useful MACs / (64 x all cycles) |
| throughput | useful MACs / cycles |
| latency | cycles from the first instruction of the layer until the core can read the last result |
| jitter | 99th percentile / median - 1 |
| data movement | bytes on the bus / useful MACs |

### Workloads

| group | M | K | N | why |
| --- | --- | --- | --- | --- |
| square | 64 | 64 | 64 | proposal 6 |
| square | 128 | 128 | 128 | proposal 6 |
| square | 256 | 256 | 256 | proposal 6 |
| square | 512 | 512 | 512 | proposal 6, needs the FPGA |
| layer | 128 | 128 | 128 | inside a MobileBERT block |
| layer | 128 | 128 | 512 | MobileBERT to its intermediate size |
| layer | 128 | 512 | 128 | MobileBERT back from it |
| layer | 128 | 256 | 256 | general case, not a MobileBERT size |
| uneven | 65 | 65 | 65 | does not fill tiles |
| uneven | 71 | 71 | 71 | does not fill tiles |
| uneven | 127 | 127 | 127 | does not fill tiles |
| depth | 16 | 32 | 32 | K alone changes |
| depth | 16 | 64 | 32 | K alone changes |
| depth | 16 | 128 | 32 | K alone changes |
| depth | 16 | 256 | 32 | K alone changes |
| depth | 16 | 512 | 32 | K alone changes |

### Requirements

- **REQ-PPA-001** Every configuration of ppa/configurations.csv must be measured on the workloads of ppa/workloads.csv. *Shown by TEST-009. Rests on DEC-001.*
- **REQ-PPA-002** All configurations must share core, bus width, memory delay and clock. All but S must share the array. *Shown by TEST-009. Rests on REQ-ARCH-001, REQ-ARCH-004, REQ-IFACE-008, DEC-001.*
- **REQ-PPA-003** Configuration C must load tiles through the data cache and keep only 16 input slots and the sum slots of the unit. *Shown by TEST-004, TEST-009. Rests on REQ-PPA-001.*
- **REQ-PPA-004** Configuration C must be measured with a data cache of 16,384 bytes and with one of 32,768 bytes. Ways and line size must be stated with each result. *Shown by TEST-009. Rests on REQ-PPA-003, ASM-004.*
- **REQ-PPA-005** The core cache of configurations S and T must have 16,384 bytes, 4 ways and lines of 64 bytes. *Shown by TEST-009. Rests on ASM-004.*
- **REQ-PPA-006** Every measured product must equal the reference before its time counts. *Shown by TEST-011. Rests on REQ-FUNC-001.*
- **REQ-PPA-007** The metrics must be computed as ppa/metrics.csv defines them, from the counters of the unit. *Shown by TEST-011. Rests on REQ-ARCH-018.*
- **REQ-PPA-008** Each configuration must run 1,000 times with the same list of seeds. A seed sets start addresses, cache contents, bus traffic of 0, a quarter or half of the bandwidth, and the arrival of timer interrupts. *Shown by TEST-011.*
- **REQ-PPA-009** Occupancy: T11 must exceed C by 10 percentage points of array occupancy on average over the square and the layer workloads, with either cache size. Otherwise the hypothesis is rejected. *Shown by TEST-011. Rests on REQ-PPA-001, REQ-PPA-004, REQ-PPA-007.*
- **REQ-PPA-010** Jitter: the jitter of T11 must be at most 0.5 times that of C, with either cache size, and the 95 percent interval over the seeds must lie below it. Otherwise the hypothesis is rejected. *Shown by TEST-011. Rests on REQ-PPA-004, REQ-PPA-007, REQ-PPA-008.*
- **REQ-PPA-011** Both parts: T11 must exceed both T10 and T01 by 5% of throughput. Otherwise the claim that both parts are needed is rejected. *Shown by TEST-011. Rests on REQ-PPA-001, REQ-PPA-007, REQ-ARCH-013, REQ-FUNC-010.*
- **REQ-PPA-012** The report must list every workload in which C beats T11, with its bus time, waiting time and instruction overhead. *Shown by TEST-011. Rests on REQ-PPA-007.*
- **REQ-PPA-013** The report must give logic, registers, memory blocks and the highest clock frequency of every configuration on the same FPGA. *Shown by TEST-011. Rests on DEC-005, DEC-007.*
- **REQ-PPA-014** For blocks of 2 x 4 tiles with K = 64, moving the tiles (448 cycles) must take no longer than computing them (512 cycles). *Shown by TEST-007. Rests on REQ-IFACE-008, REQ-ARCH-002.*

## Pdk

### Technology


There are two targets from the same Verilog.

- **FPGA board:** for tests and measurements. It is not chosen yet (DEC-005). When it is, add its part number,
  block memory sizes and the memory delay to `values.yaml`, and run the check to see what rests on them.
- **Chip layout:** for the steps from synthesis to sign-off (DEC-009). An FPGA infers block memory
  and a chip flow does not, so each memory needs a wrapper with a version for each target.

The memories of SKY130 have one port for reading and writing and one for reading only. The scratchpad needs up to
five accesses in a cycle (REQ-ARCH-006). Decide how it is split into banks before the Verilog is written.

Never compare the clock or area of the two targets with each other.

### Requirements

- **REQ-PDK-001** The design must run in Verilator and on one FPGA board. That is where it is tested and measured. *Shown by TEST-011. Rests on DEC-005.*
- **REQ-PDK-002** The memories of the scratchpad must be inferred as block memory with one read and one write port each. *Shown by TEST-011. Rests on REQ-ARCH-006, DEC-005.*
- **REQ-PDK-003** The matrix unit must also go through synthesis, layout and layout checks in a chip process, from the same Verilog. Only the memories may be exchanged. *Shown by TEST-012. Rests on REQ-PDK-001, DEC-009.*

## Verification

### How an early mistake shows later

| early mistake | rests on | where it shows | what it looks like | earliest test |
| --- | --- | --- | --- | --- |
| 128 instead of 64 MACs per cycle | array.peak | roofline plot | the design seems to reach half its peak | TEST-007 |
| Write-after-read not checked | REQ-ARCH-011 | large products with some bus delays | rare wrong results that move when timing changes | TEST-004 |
| Old data in the cache of the core | REQ-ARCH-016 | final result check | right in the unit and wrong in the program | TEST-008 |
| Work started before commit | REQ-IFACE-002 | after an exception or a mispredicted branch | a tile changes without a reason | TEST-003 |
| Partial sums lost at a buffer change | REQ-ARCH-007 | K beyond one buffer | wrong only for deep products | TEST-004 |
| Baseline without the array | REQ-PPA-002 | final report | a very large speed-up that proves little | TEST-009 |
| No disturbance in the jitter test | REQ-PPA-008 | final report | no variation at all | TEST-011 |

### Order of work

| stage | result | go on only when |
| --- | --- | --- |
| M0 Trials | CVA6 with a trivial unit attached; the cache step; simulation speed | An instruction returns a result; TEST-008 passes in its simplest form; DEC-005 is settled |
| M1 Reference | Reference model and random program generator | TEST-001 passes |
| M2 Array | Array and scratchpad | TEST-002 passes |
| M3 Movement | DMA engine and scoreboard | TEST-003 and TEST-004 and TEST-007 pass; TEST-010 passes for these parts |
| M4 System | Everything attached to CVA6 | TEST-005 and TEST-008 pass; the rest of TEST-010 passes |
| M5 Compiler | TensorC output for this target; can start after M1 | TEST-006 passes |
| M6 Baseline | Configuration C | TEST-004 passes for C; TEST-009 passes |
| M7 Measurement | All results | DEC-008 was approved before this stage began; TEST-011 passes |

### Requirements

- **REQ-VERIF-001** A reference model of the instructions in plain Python must exist before any hardware is tested. *Shown by TEST-001. Rests on REQ-FUNC-003.*
- **REQ-VERIF-002** Every check must be shown to fail when the fault it looks for is planted. *Shown by TEST-010.*
- **REQ-VERIF-003** At least 100,000 random programs that use slots again and meet random bus delays must agree with the reference. *Shown by TEST-004. Rests on REQ-VERIF-001.*
- **REQ-VERIF-004** The hazard, commit and result rules must hold as assertions, and each assertion must have been reached. *Shown by TEST-003. Rests on REQ-ARCH-011, REQ-IFACE-002, REQ-IFACE-003.*
- **REQ-VERIF-005** The core must write, the unit compute and the core read the same addresses 1,000 times without one old value. *Shown by TEST-008. Rests on REQ-ARCH-015, REQ-ARCH-016.*

### Tests

| Test | What | Passes when | Stage |
| --- | --- | --- | --- |
| TEST-001 | Reference model against examples worked by hand. | Every example agrees. | M1 |
| TEST-002 | Array and scratchpad alone, with random and extreme values. | Every result equals the reference. | M2 |
| TEST-003 | Assertions on scoreboard, queues and core interface, proven for four slots. | No assertion fails and each was reached. | M3 |
| TEST-004 | Random programs with slot reuse and random bus delays. | Memory equals the reference after each. | M3 |
| TEST-005 | Wrong instructions, bus errors and killed instructions. | The status is right and memory is unchanged. | M4 |
| TEST-006 | TensorC output on the reference model for shapes at and next to tile edges. | Results equal a plain product, slot limits hold and two builds are identical. | M5 |
| TEST-007 | Timing with ready data and an idle bus. | Cycle counts and overlap equal the requirement. | M3 |
| TEST-008 | Core writes, unit computes, core reads, again and again on the same addresses. | No old value is read. | M0 and M4 |
| TEST-009 | A script compares the settings of all configurations. | They differ only where ppa/configurations.csv says so. | M6 |
| TEST-010 | Planted faults: remove each hazard check, the commit check and the cache step, one at a time. | TEST-003, TEST-004 or TEST-008 fails for each, or the fault is shown to be harmless. | M3 and M4 |
| TEST-011 | The measurement script, first run on made-up counters with a known answer. | It returns the known metrics and verdicts, and refuses a run with a wrong product. | M7 |
| TEST-012 | Netlist against Verilog, timing in all corners, layout rules, and layout against netlist. | Nothing differs, no rule is broken and every limit is kept. | after M4 |

## Safety-security

### Safety and security


Tensor-V is a research prototype on a simulator and one FPGA board. No safety standard applies, it
holds no secret and it runs one trusted program. If that changes, answer the questions `safety.*` of
`coverage.yaml` again. One thing to know: the DMA engine uses physical addresses without protection, so
a wrong program can overwrite any memory.

## Assumptions

### What the proposal says that cannot stand

| number | the proposal says | the problem | settled by |
| --- | --- | --- | --- |
| 1 | Peak of 128 MACs per cycle | 8 x 8 cells give 64 | array.peak |
| 2 | Both sides share the same compute resources | The baseline does not mention the array | DEC-001 |
| 3 | The baseline runs on RV64I | It has no multiply instruction and CVA6 is RV64GC | REQ-ARCH-004 |
| 4 | Stall only on read-after-write | A new load can overwrite a tile that was not read yet | REQ-ARCH-011 |
| 5 | 16 tile names | One buffer holds 104 tiles | DEC-002 |
| 6 | LOAD_TILE, COMPUTE_TILE and FENCE | Nothing brings results back to memory and FENCE is a base instruction | interface/instructions.csv |
| 7 | K above 64 forces buffer swapping | It depends on the block shape | architectural/capacity.csv |
| 8 | Jitter over about 100 runs | A simulated design does not vary by itself and only one run lies above the percentile | REQ-PPA-008 |
| 9 | MobileBERT with a dimension of 128 or 256 | Its configuration has 128 and 512 | ppa/workloads.csv |
| 10 | The hypothesis is strictly falsifiable | No threshold is given | DEC-008 |
| 11 | Better memory efficiency and hardware simplicity | No metric covers them | ppa/metrics.csv, REQ-PPA-013 |

### Decisions

- **DEC-001, open.** What is the baseline? The same 8 x 8 array, fed through the data cache. Software on the core is kept for context only. Why: Then only the memory path and the scheduling differ. Otherwise: A speed-up cannot be credited to the scratchpad or the scoreboard.
- **DEC-002, open.** What does the scoreboard track? Every slot of both buffers, named directly by the instruction. Why: It keeps the claim of tracking single tiles. The 16 names of the proposal cannot reach all slots. Otherwise: 16 names for groups of tiles need less hardware and fewer instructions, but track groups.
- **DEC-003, open.** Who converts INT32 sums to INT8? STORE_TILE, by a rounding shift and a limit, with INT32 as an option. Why: INT32 results take four times the bus time. Otherwise: The bus limits the unit even for the best block shape.
- **DEC-004, open.** How do the core and the DMA engine see the same data? Software keeps them in step. The hardware does not. Why: It matches the non-coherent scratchpad of the proposal. Otherwise: Hardware coherence is a project of its own.
- **DEC-005, open.** Where does it run? Verilator for correctness and sizes up to 128, an FPGA board for larger sizes and jitter. Why: A 512 x 512 x 512 product takes at least 2.1 million cycles on the array and far more in software. Otherwise: Without a board, limit the sizes to 256 and drop the area numbers.
- **DEC-006, open.** Which addresses and which software? Physical addresses, bare metal, one program. Why: It avoids address translation in the DMA engine. Otherwise: Linux needs translation, page faults and saving of tile state.
- **DEC-007, open.** Is an area or energy benefit claimed? Area and clock speed on the FPGA are reported. No energy claim is made. Why: The hypothesis names hardware simplicity. Otherwise: Without area numbers, drop that claim.
- **DEC-008, open.** Are the thresholds right? The values h1.points, h2.ratio and h3.percent of values.yaml. Why: They have to be fixed before the first measurement. Otherwise: A threshold chosen after the results proves little.
- **DEC-009, approved.** Which part becomes a chip layout, and in which process? The matrix unit without the core, in the open 130 nm process SKY130, up to a checked layout. No chip is ordered. Why: The process can be made, its files are public and it has memories of 4 KB with one read/write and one read port. Otherwise: ASAP7 is nearer to a modern process but cannot be made. A commercial process needs licences, and its files may not go to a model.

### Assumed

- **ASM-001, active, medium confidence.** CVA6 offers the issue, commit and result parts of CV-X-IF, and not the memory part. If false: The interface needs an adapter, or another way to attach the unit.
- **ASM-002, active, low confidence.** A setting of CVA6 can make a fence remove old lines from the write-through data cache. If false: Read results through uncached memory.
- **ASM-003, active, unknown confidence.** CVA6 accepts results of the unit out of order. If false: The unit returns results in order.
- **ASM-004, active, low confidence.** The CVA6 data cache can be built with 64-byte lines and with both sizes. If false: Use the nearest setting that works in every configuration and state it.
