"""Programs that show whether a CPU does RV32I: each instruction at its edges, and random ones."""

from __future__ import annotations

import random

from .rv32i import MASK, TABLE, WORDS, Op, signed

EDGES = [0, 1, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, 0x0000001F, 0x00000020, 0xA5A5C3F0]
SMALL = [0, 1, -1, 2047, -2048, 31, 1365]
ALU = [name for name, item in TABLE.items() if item[0] == "R"]
ALU_NOW = [name for name, item in TABLE.items() if item[0] in "IH" and item[1] == 0x13]
BRANCHES = [name for name, item in TABLE.items() if item[0] == "B"]
LOADS = {"lb": 1, "lh": 2, "lw": 4, "lbu": 1, "lhu": 2}
STORES = {"sb": 1, "sh": 2, "sw": 4}
END = Op("ecall")
Program = tuple[str, list[Op], list[int]]


def put(rd: int, value: int) -> list[Op]:
    """Load a 32-bit number into a register."""

    low = signed(value, 12)
    return [Op("lui", rd, imm=(value - low & MASK) >> 12), Op("addi", rd, rd, imm=low)]


def memory(seed: int) -> list[int]:
    made = random.Random(seed)
    return [made.getrandbits(32) for _ in range(WORDS)]


def all_programs(seed: int, how_many: int) -> list[Program]:
    return [*directed(), *(one_random(seed * 100_000 + n) for n in range(how_many))]


def directed() -> list[Program]:
    ready = [op for n, value in enumerate(EDGES) for op in put(n + 1, value)]
    found: list[Program] = []
    pairs = [(a, b) for a in range(1, 9) for b in range(1, 9)]
    for name in ALU:
        found.append((name, [*ready, *(Op(name, 10, a, b) for a, b in pairs), END], []))
    for name in ALU_NOW:
        by = range(32) if TABLE[name][0] == "H" else SMALL
        body = [Op(name, 10, a, imm=n) for a in range(1, 9) for n in by]
        found.append((name, [*ready, *body, END], []))
    for name in BRANCHES:
        body = [Op("addi", 11)]
        body += [op for a, b in pairs for op in (Op(name, 0, a, b, 8), Op("addi", 11, 11, imm=1))]
        found.append((name, [*ready, *body, END], []))
    # Backwards, and as far as a branch reaches.
    found.append(("bne", [*put(1, 5), Op("addi", 1, 1, imm=-1), Op("bne", 0, 1, 0, -4), END], []))
    far = [Op("beq", 0, 0, 0, 4092), END, *[Op("addi", 2, 2, imm=1)] * 1021]
    found.append(("beq", [*far, Op("beq", 0, 0, 0, -4088)], []))
    for name in ("lui", "auipc"):
        body = [Op(name, 10, imm=n) for n in (0, 1, 0x80000, 0xFFFFF, 0x7FFFF, 0x12345)]
        found.append((name, [*body, END], []))
    found.append(("jal", _jumps(), []))
    found.append(("jalr", _returns(), []))
    base = put(1, 0x1000)
    for name, size in LOADS.items():
        body = [Op(name, 10, 1, imm=n * size) for n in range(-16, 16)]
        found.append((name, [*base, *body, END], memory(size)))
    for name, size in STORES.items():
        body = [*base, *put(2, 0x8BADF0A5)]
        for n in range(-8, 8):
            body += [Op(name, 0, 1, 2, n * size), Op("lw", 10, 1, imm=n * size & ~3)]
        found.append((name, [*body, END], memory(9)))
    zero = [Op("addi", 0, 0, imm=5), Op("lui", 0, imm=9), Op("jal", 0, imm=4), Op("add", 3, 0, 0)]
    found.append(("x0", [*zero, Op("lw", 0, 0), Op("add", 4, 0, 0), END], memory(3)))
    found.append(("fence", [Op("fence", imm=0xFF), Op("addi", 1, 0, imm=3), END], []))
    found.append(("ebreak", [Op("addi", 1, 0, imm=3), Op("ebreak"), Op("addi", 1, 0, imm=4)], []))
    found.append(("ecall", [Op("addi", 1, 0, imm=3), END, Op("addi", 1, 0, imm=4)], []))
    return found


def _jumps() -> list[Op]:
    # 0 to 5, back to 2, on to 3000, back to the end at 1.
    program = [Op("addi", 9, 9, imm=1)] * 3002
    program[0] = Op("jal", 1, imm=5 * 4)
    program[1] = END
    program[5] = Op("jal", 2, imm=-3 * 4)
    program[2] = Op("jal", 3, imm=(3000 - 2) * 4)
    program[3000] = Op("jal", 0, imm=(1 - 3000) * 4)
    return program


def _returns() -> list[Op]:
    return [
        Op("auipc", 1),
        Op("jalr", 5, 1, imm=16),  # to 4
        END,
        Op("addi", 9, 9, imm=1),
        Op("jalr", 1, 1, imm=25),  # to 6: the last bit is dropped, and rd is rs1
        Op("addi", 9, 9, imm=1),
        Op("jalr", 0, 1, imm=-12),  # x1 is 20, so to 2
    ]


def one_random(seed: int) -> Program:
    """Few registers, so that a result is used right after it was made."""

    made = random.Random(seed)
    registers = made.sample(range(1, 30), made.choice((3, 6, 20)))
    some = lambda: made.choice([0, *registers])  # noqa: E731
    program = [op for r in registers for op in put(r, made.choice([*EDGES, made.getrandbits(32)]))]
    program += put(30, made.randrange(0x800, 0x3000, 4))
    for _ in range(made.randrange(80, 200)):
        kind = made.random()
        if kind < 0.35:
            program.append(Op(made.choice(ALU), some(), some(), some()))
        elif kind < 0.6:
            name = made.choice(ALU_NOW)
            imm = made.randrange(32) if TABLE[name][0] == "H" else made.randrange(-2048, 2048)
            program.append(Op(name, some(), some(), imm=imm))
        elif kind < 0.65:
            program.append(Op(made.choice(("lui", "auipc")), some(), imm=made.getrandbits(20)))
        elif kind < 0.75:
            name = made.choice(list(LOADS))
            program.append(Op(name, some(), 30, imm=_place(made, LOADS[name])))
        elif kind < 0.85:
            name = made.choice(list(STORES))
            program.append(Op(name, 0, 30, some(), _place(made, STORES[name])))
        else:
            program += _jump(made, some)
    return f"random {seed}", [*program, *[Op("addi", 0)] * 8, END], memory(seed)


def _place(made: random.Random, size: int) -> int:
    return made.randrange(-64, 64) // size * size


def _jump(made: random.Random, some) -> list[Op]:
    """Forwards, except a loop that counts down in x31. It lands behind its own instructions."""

    def between() -> list[Op]:
        return [Op(made.choice(ALU), some(), some(), some()) for _ in range(over - 1)]

    over = made.randrange(1, 6)
    kind = made.random()
    if kind < 0.6:
        return [Op(made.choice(BRANCHES), 0, some(), some(), 4 * over), *between()]
    if kind < 0.75:
        return [Op("jal", some(), imm=4 * over), *between()]
    if kind < 0.9:
        target = 4 + 4 * over + made.randrange(2)
        return [Op("auipc", 31), Op("jalr", some(), 31, imm=target), *between()]
    rd = some()
    body = [Op(made.choice(ALU), rd, some(), some()) for _ in range(over)]
    start = Op("addi", 31, 0, imm=made.randrange(1, 6))
    back = [Op("addi", 31, 31, imm=-1), Op("bne", 0, 31, 0, -4 * (over + 1))]
    return [start, *body, *back]
