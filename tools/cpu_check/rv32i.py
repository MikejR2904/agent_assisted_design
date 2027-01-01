"""RV32I as a program: how each instruction is written as a number, and what it does.

The numbers are those of https://github.com/riscv/riscv-opcodes (extensions/rv_i and rv32_i). A CPU
is compared with this model instruction by instruction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

WORDS = 4096  # Of the memory for instructions and of the one for data.
MASK = 0xFFFFFFFF


def _row(form: str, opcode: int, **names: int) -> dict[str, tuple[str, int, int, int]]:
    return {name.strip("_"): (form, opcode, f3, 0) for name, f3 in names.items()}


# name: (form, bits 6 to 0, bits 14 to 12, bits 31 to 25)
TABLE: dict[str, tuple[str, int, int, int]] = {
    "lui": ("U", 0x37, 0, 0),
    "auipc": ("U", 0x17, 0, 0),
    "jal": ("J", 0x6F, 0, 0),
    "jalr": ("I", 0x67, 0, 0),
    **_row("B", 0x63, beq=0, bne=1, blt=4, bge=5, bltu=6, bgeu=7),
    **_row("I", 0x03, lb=0, lh=1, lw=2, lbu=4, lhu=5),
    **_row("S", 0x23, sb=0, sh=1, sw=2),
    **_row("I", 0x13, addi=0, slti=2, sltiu=3, xori=4, ori=6, andi=7),
    "slli": ("H", 0x13, 1, 0),
    "srli": ("H", 0x13, 5, 0),
    "srai": ("H", 0x13, 5, 32),
    **_row("R", 0x33, add=0, sll=1, slt=2, sltu=3, xor=4, srl=5, or_=6, and_=7),
    "sub": ("R", 0x33, 0, 32),
    "sra": ("R", 0x33, 5, 32),
    "fence": ("I", 0x0F, 0, 0),
    "ecall": ("I", 0x73, 0, 0),
    "ebreak": ("I", 0x73, 0, 0),
}


@dataclass(frozen=True)
class Op:
    name: str
    rd: int = 0
    rs1: int = 0
    rs2: int = 0
    imm: int = 0

    def __str__(self) -> str:
        return f"{self.name} rd=x{self.rd} rs1=x{self.rs1} rs2=x{self.rs2} imm={self.imm}"


def encode(op: Op) -> int:
    form, opcode, f3, f7 = TABLE[op.name]
    imm = {"ecall": 0, "ebreak": 1}.get(op.name, op.imm)
    base = opcode | f3 << 12
    rd, rs1, rs2 = op.rd << 7, op.rs1 << 15, op.rs2 << 20
    if form == "R":
        return base | rd | rs1 | rs2 | f7 << 25
    if form == "H":
        assert 0 <= imm < 32
        return base | rd | rs1 | imm << 20 | f7 << 25
    if form == "U":
        assert 0 <= imm < 1 << 20
        return base | rd | imm << 12
    if form == "I":
        assert -2048 <= imm < 2048
        return base | rd | rs1 | (imm & 0xFFF) << 20
    if form == "S":
        assert -2048 <= imm < 2048
        return base | rs1 | rs2 | (imm & 0x1F) << 7 | (imm >> 5 & 0x7F) << 25
    if form == "B":
        assert -4096 <= imm < 4096 and imm % 2 == 0
        low = (imm >> 1 & 0xF) << 8 | (imm >> 11 & 1) << 7
        return base | rs1 | rs2 | low | (imm >> 5 & 0x3F) << 25 | (imm >> 12 & 1) << 31
    assert form == "J" and -(1 << 20) <= imm < 1 << 20 and imm % 2 == 0
    high = (imm >> 1 & 0x3FF) << 21 | (imm >> 11 & 1) << 20 | (imm >> 20 & 1) << 31
    return base | rd | high | (imm >> 12 & 0xFF) << 12


def signed(value: int, bits: int = 32) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


@dataclass
class Trace:
    """What a CPU has to do for one program."""

    steps: list[tuple[int, int, int]] = field(default_factory=list)  # pc, rd, value
    stores: list[tuple[int, int, int]] = field(default_factory=list)  # address, bytes, word
    ran: list[Op] = field(default_factory=list)
    jumps: int = 0  # With the taken branches, also those to the next instruction.


def run(program: list[Op], data: list[int], most: int = 20_000) -> Trace:
    """Run until ecall or ebreak. ``data`` is the memory for data, word by word, and is changed."""

    x, pc, told = [0] * 32, 0, Trace()
    for _ in range(most):
        op = program[pc // 4]
        value, target = _do(op, x, pc, data, told)
        rd = op.rd if value is not None else 0
        told.steps.append((pc, rd, (value or 0) & MASK if rd else 0))
        told.ran.append(op)
        if rd:
            x[rd] = value & MASK
        if op.name in {"ecall", "ebreak"}:
            return told
        assert target % 4 == 0, f"{op} jumps to {target:#x}"
        pc = target
    raise ValueError(f"the program did not end after {most} instructions")


def _do(op: Op, x: list[int], pc: int, data: list[int], told: Trace) -> tuple[int | None, int]:
    a, b, imm, after = x[op.rs1], x[op.rs2], op.imm, pc + 4
    form, name = TABLE[op.name][0], op.name
    if form == "B":
        jumps = {
            "beq": a == b,
            "bne": a != b,
            "blt": signed(a) < signed(b),
            "bge": signed(a) >= signed(b),
            "bltu": a < b,
            "bgeu": a >= b,
        }[name]
        told.jumps += jumps
        return None, pc + imm if jumps else after
    if form == "S":
        _store(name, (a + imm) & MASK, b, data, told)
        return None, after
    if name in {"fence", "ecall", "ebreak"}:
        return None, after
    if name == "lui":
        return imm << 12, after
    if name == "auipc":
        return pc + (imm << 12), after
    told.jumps += name in {"jal", "jalr"}
    if name == "jal":
        return after, (pc + imm) & MASK
    if name == "jalr":
        return after, (a + imm) & MASK & ~1
    if name in {"lb", "lh", "lw", "lbu", "lhu"}:
        return _load(name, (a + imm) & MASK, data), after
    other = b if form == "R" else imm & MASK
    return _count(name if form == "R" else name.replace("i", "", 1), a, other), after


def _count(name: str, a: int, b: int) -> int:
    by = b & 31
    if name in {"slt", "sltu"}:
        return int(a < b) if name == "sltu" else int(signed(a) < signed(b))
    return {
        "add": a + b,
        "sub": a - b,
        "xor": a ^ b,
        "or": a | b,
        "and": a & b,
        "sll": a << by,
        "srl": a >> by,
        "sra": signed(a) >> by,
    }[name]


def _load(name: str, address: int, data: list[int]) -> int:
    size = {"b": 1, "h": 2, "w": 4}[name[1]]
    assert address % size == 0, f"{name} at {address:#x}"
    value = data[address // 4 % WORDS] >> 8 * (address % 4) & (1 << 8 * size) - 1
    return value if name.endswith("u") else signed(value, 8 * size)


def _store(name: str, address: int, value: int, data: list[int], told: Trace) -> None:
    size = {"sb": 1, "sh": 2, "sw": 4}[name]
    assert address % size == 0, f"{name} at {address:#x}"
    lanes = ((1 << size) - 1) << address % 4
    mask = sum(0xFF << 8 * n for n in range(4) if lanes >> n & 1)
    word, place = value << 8 * (address % 4) & mask, address // 4 % WORDS
    data[place] = data[place] & ~mask | word
    told.stores.append((address // 4 % WORDS, lanes, word))
