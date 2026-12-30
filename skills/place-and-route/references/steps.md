# Steps and symptoms

From the documentation of OpenROAD-flow-scripts and general practice. Nothing here was run in this project
yet. Check the names of settings against the installed version.

| Step | Look at before you go on | If it is bad |
| --- | --- | --- |
| Floorplan | all pins placed, memories have space around them, power reaches every block | larger core, move memories to the edge with pins to the logic |
| Placement | density, overflow, slack | lower `CORE_UTILIZATION`, more space at crowded cells |
| Clock tree | skew, delay, hold violations | look at skew before you add hold buffers |
| Global route | where the overflow is: between memories, at pins, or everywhere | memories: floorplan. Pins: padding. Everywhere: utilization |
| Detailed route | number, layer and place of violations | local access or crowding; more iterations seldom help |
| Finish | slack with extracted wires, slew, load, antenna | compare wire length of the worst path with that after placement |

- Good timing after placement and bad after routing usually means detours around a crowded place.
- Thousands of hold buffers usually mean clock skew or a wrong constraint.
- An array is regular. If its cells are scattered, look at the wires before you look at the gates.
- A clean list from the router does not replace the layout check of gate G6.
