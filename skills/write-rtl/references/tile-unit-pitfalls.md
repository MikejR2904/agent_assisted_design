# Pitfalls of the tile unit

Read the part for the block you write. The ids point to the requirement that decides.

## Contents
Array and sums · Rounding on a store · Scoreboard · Core interface · Scratchpad · DMA engine

## Array and sums
- All factors are signed. One unsigned operand makes the whole expression unsigned (REQ-FUNC-001).
- A sum has {result.int32_bytes} bytes and is exact up to a K of {array.max_k}. Extend a product with its
  sign before you add it.
- New weights load while the old ones are in use, so there are two sets of weight registers. Switch
  between them at the tile boundary of each cell, which is not the same cycle for every cell if inputs
  are skewed (REQ-ARCH-003).
- The next COMPUTE_TILE follows without a gap (REQ-ARCH-002). A state machine that returns to idle
  between two tiles breaks this and still gives right results.

## Rounding on a store
- The addition of the rounding term needs one bit more than the sum (REQ-FUNC-002). For a sum near the
  top of its range a narrower addition wraps and the result is the opposite limit.
- The widened value must stay signed: a concatenation is unsigned, a size cast such as `33'(sum)` is not.
- A shift of 0 adds nothing. Treat it as its own case, not as a shift by minus one.

## Scoreboard
An operation waits only for earlier ones (REQ-ARCH-011, REQ-ARCH-012).

| Hazard | Wait when | If you forget it |
| --- | --- | --- |
| Read after write | a slot I read has an earlier write waiting | wrong product, seen soon |
| Write after read | a slot I write has an earlier read waiting | rare wrong products that move with bus timing |
| Write after write | a slot I write has an earlier write waiting | hidden while one engine loads in order |

- Reads need a count for each slot, not one bit: several operations may wait to read the same tile
  (REQ-ARCH-010).
- An operation that reads and writes the same slot must not wait for itself.
- An entry that is set and cleared in the same cycle needs a stated result. Test that case.
- With the checks off the counts must still be right, or FENCE_TILE returns too early (REQ-ARCH-013).

## Core interface
- Nothing starts before the commit. A killed operation frees what it reserved (REQ-IFACE-002).
- Each accepted and committed instruction returns one result, FENCE_TILE too (REQ-IFACE-003).
- The core waits only for a full queue or FENCE_TILE (REQ-ARCH-014).
- A configuration value travels with the operation. Reading the register when the operation starts
  gives it a later value (REQ-FUNC-004).

## Scratchpad
- In one cycle it serves five accesses (REQ-ARCH-006), and each memory has one read and one write port
  (REQ-PDK-002). Draw which bank serves which access before you write code. If two reads can meet in one
  bank, that is a question for the person.
- A memory gives its data a cycle after the address. Plan that stage at the start.
- Contents after reset are undefined. Do not rely on zeros (REQ-FUNC-014).

## DMA engine
- A part of a tile that is not loaded becomes 0. Values outside it are neither read nor written
  (REQ-IFACE-005).
- After a bus error no later store may change memory until FENCE_TILE has returned the status, also a
  store that waits in the queue already (REQ-IFACE-007).
- On AXI, address and data of a write can be accepted in either order, and all fields stay unchanged
  while `valid` is high and `ready` is low, `last` too.
- A burst may not cross a 4 KB boundary.
