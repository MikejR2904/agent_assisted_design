# Planted faults for the tile unit

Plant one at a time in a copy, run the same command, and see the named test fail for the right reason.
Then run the unchanged design again. TEST-010 asks for the first six.

| Fault | Requirement | Test that must fail | A sign that it was found |
| --- | --- | --- | --- |
| Drop the read-after-write check | REQ-ARCH-011 | TEST-003, TEST-004 | product differs from the model |
| Drop the write-after-read check | REQ-ARCH-011 | TEST-003, TEST-004 | differs only with some bus delays |
| Drop the write-after-write check | REQ-ARCH-011 | TEST-003 | assertion fails; the product may stay right |
| Start work before the commit | REQ-IFACE-002 | TEST-003 | a killed operation leaves a trace |
| Leave out the wait for the write buffer | REQ-ARCH-015 | TEST-008 | the unit loads an old value |
| Leave out the cache step after a store | REQ-ARCH-016 | TEST-008 | the core reads an old value |
| Round with an addition of the width of the sum | REQ-FUNC-002 | TEST-002 | the largest sum gives the lowest result |
| Treat one factor as unsigned | REQ-FUNC-001 | TEST-002 | wrong for negative values only |
| Do not clear the rest of a partial tile | REQ-IFACE-005 | TEST-004 | wrong at the edges of a matrix |
| Read a configuration value at the start of work | REQ-FUNC-004 | TEST-004 | wrong after a change with work waiting |
| Store after a bus error | REQ-IFACE-007 | TEST-005 | memory changed before FENCE_TILE |
| One idle cycle between two tiles | REQ-ARCH-002 | TEST-007 | right result, too many cycles |

The last one shows why results alone are not enough: only a count of cycles notices it.

Faults you thought of are easier to catch than those you did not. When a tool that changes the netlist at
random is available, use it as well, and report caught / (all - harmless) with the number undecided.
Do not judge a test with the same faults you used to improve it.
