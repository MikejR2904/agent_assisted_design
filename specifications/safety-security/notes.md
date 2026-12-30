# Safety and security

Tensor-V is a research prototype on a simulator and one FPGA board. No safety standard applies, it
holds no secret and it runs one trusted program. If that changes, answer the questions `safety.*` of
`coverage.yaml` again. One thing to know: the DMA engine uses physical addresses without protection, so
a wrong program can overwrite any memory.
