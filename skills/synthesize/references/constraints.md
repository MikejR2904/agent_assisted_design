# Checklist for the constraints

1. **Clock.** `create_clock` names a port that exists in the top module. A name that does not exist gives no
   clock and often only a warning. The period comes from the specification, in the unit of the library.
2. **Derived clocks.** Each divided or gated clock is defined at its source. The unit itself uses the clock
   and reset of the core (REQ-ARCH-017), so a second clock is a question for the person.
3. **Uncertainty.** Setup and hold each have a value and a reason. Before the clock tree exists it covers
   skew and jitter, afterwards only jitter and margin.
4. **Ports.** Every input and output has a delay against a clock, and inputs have a driving cell and outputs
   a load. For each port without one, write down why.
5. **Exceptions.** One line each: objects by name, no wildcard, and what in the design makes it true. A setup
   multicycle of N usually needs a hold multicycle of N - 1.
6. **Proof that it bites.** In a copy, cut the period to a tenth. Violations must appear. If none do, the
   constraints do not reach the paths.

| What you see | What it usually means |
| --- | --- |
| Slack is infinite or missing | no clock reached the registers |
| No violation and many unconstrained paths | most of the design was not checked |
| Far fewer registers than expected | logic was removed: an output is open, or reset or enable is constant |
| Far more registers than expected | a memory became registers |
