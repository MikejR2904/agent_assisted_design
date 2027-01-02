# Planted faults for the tile unit

`run_fault_check` plants each entry of `tb/faults.yaml` alone in a copy and runs the tests it names. TEST-010 asks for
the first six of the table.

    faults:
      - id: FAULT-001
        what: one factor is treated as unsigned
        file: array/pe.sv
        find: $signed(a) * $signed(b)
        put: a * $signed(b)
        tests: [TEST-002]

`file` is below `rtl/`, and `find` stands in it exactly once. Every simulated test needs a fault that it notices.
After the run read `reports/faults.log`: the test should fail for the right reason. Give `harmless` a reason only
when the behaviour is the same for every input, and say so to the person, who has to agree.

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

Faults you thought of are easier to catch than those you did not. `run_fault_check` therefore also makes up to 20
faults of its own. For each one let through, ask first which input would show the difference, and write the test for
it. Write the test for the requirement, not for this one line. Only when no input can show a difference, give the
reason under `automatic` in `tb/faults.yaml`, such as `AUTO-1a2b3c: the value is never read in this state`.
Report noticed / made, and how many were called harmless. After the tests improved because of these faults, the
number says less about them.
