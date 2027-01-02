# What we measure

    python -m tools.flow_metrics [--all] [--json]

Names follow METRICS2.1: stage, two underscores, what is measured. **A number nobody measured is "not measured",
never 0.** "Now" means the tool computes it from today's records. "Later" needs a chip tool or the platform.

## Result
| Metric | Definition | When |
| --- | --- | --- |
| Gates open | gates that are open at this moment | now |
| First pass | first runs inside all limits / evidence that was run at least once | now |
| Runs to pass | runs of a tool until its report was inside all limits | now |
| Broken again | times a good report was followed by a bad one | now |
| Blocks solved | blocks whose hidden tests pass at the first attempt, over at least five attempts each | later |
| Agreement with the netlist | points compared and equal / all points, from `reports/equivalence.rpt` | now, by hand |

## Evidence
| Metric | Definition | When |
| --- | --- | --- |
| Faults caught | automatic faults noticed, of up to 20, at gate 3; `reports/faults.rpt` gives how many were made and called harmless. Use the first run, before the tests were improved with them | now |
| Requirements shown | requirements whose tests all ran and passed / all requirements | later |
| Passed but wrong | designs that passed our tests and fail hidden ones / designs that passed | later |
| Assertions reached | assertions that were reached and proven / all, from `reports/formal.rpt` | now, by hand |

## Speed, power and area
| Metric | Definition | When |
| --- | --- | --- |
| Each limit of the flow | last valid number, by gate | now, once a tool reports it |
| Drift | last number - first number of the same measure at the same gate | now, once a tool reports it |
| Error of the estimate | slack after routing - slack after synthesis, same clock and corner | later |
| Spread | range over at least three seeds; a smaller difference is no improvement | later |

Never compare numbers of two stages as if they were one series. For Tensor-V itself, `specifications/ppa/metrics.csv`
defines occupancy, throughput, latency, jitter and data movement.

## People
| Metric | Definition | When |
| --- | --- | --- |
| Correction rate | gates sent back / gates decided | now |
| Waivers | limits a person excused | now |
| Working time of a person | minutes spent on review and repair | later, has to be noted by hand |

A low correction rate can mean good work or careless approval. Read it together with "passed but wrong".

## Agent
| Metric | Definition | When |
| --- | --- | --- |
| Refused calls | calls a gate stopped | now |
| Finished | runs that ended with an answer / runs | now, with `note_run` |
| Steps, tokens, cost | sum over runs; unknown if one run did not report it | now, with `note_run` |
| Cost for each open gate | cost / open gates | now, with `note_run` |
| Right cause | failures whose first cause was named correctly / failures with a known cause | later |

## Skills
| Metric | Definition | When |
| --- | --- | --- |
| Gain | passed with the skill - passed without it, average over tasks, 95% interval over tasks | now, needs a paid model |
| Tasks that got worse | named one by one | now, needs a paid model |
| Extra cost | cost with the skill - cost without it | now, needs a paid model |

## The numbers of the web platform
| Platform | Here | Difference |
| --- | --- | --- |
| Human correction rate | correction rate | the platform counts tool calls that were changed or denied, here gates are counted |
| First-pass acceptance | first pass | the platform counts every turn of the model as an attempt, so a task that used even one tool is never a first pass |
| PPA drift | drift | the platform subtracts neighbouring numbers of any stage and tool, and a missing one counts as 0 |

Do not put the two side by side in one table.
