"""Judges whether the Products in a Build work together.

Plain Python, so that it can be tested alone and reused outside the website. Verdicts carry
reason codes and values, never sentences: putting them into words is the website's job.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum


class Outcome(StrEnum):
    """Listed from best to worst."""

    COMPATIBLE = "compatible"
    WARNING = "warning"
    UNKNOWN = "unknown"
    INCOMPATIBLE = "incompatible"


class BiosSupportLevel(StrEnum):
    ANY_VERSION = "any_version"
    NEWER_VERSION = "newer_version"
    NEVER = "never"


@dataclass(frozen=True)
class BiosSupport:
    level: BiosSupportLevel
    minimum_version: str | None = None


class StorageConnection(StrEnum):
    """What a storage drive takes up on the motherboard."""

    M2 = "M.2"
    # An M.2 drive that uses SATA. Many M.2 slots do not support one.
    M2_SATA = "M.2 SATA"
    SATA = "SATA"


# A spec that is None is not known.


@dataclass(frozen=True, kw_only=True)
class Cpu:
    socket: str | None = None
    generation: str | None = None


@dataclass(frozen=True, kw_only=True)
class Motherboard:
    socket: str | None = None
    # By CPU generation. A generation that is absent is not known to be supported or unsupported.
    bios_support: Mapping[str, BiosSupport] = field(default_factory=dict)
    memory_type: str | None = None
    memory_slots: int | None = None
    max_memory_gb: int | None = None
    m2_slots: int | None = None
    sata_ports: int | None = None


@dataclass(frozen=True, kw_only=True)
class Memory:
    """A memory kit."""

    memory_type: str | None = None
    modules: int | None = None
    # Of the whole kit.
    capacity_gb: int | None = None


@dataclass(frozen=True, kw_only=True)
class Storage:
    """One storage drive."""

    connection: StorageConnection | None = None


@dataclass(frozen=True, kw_only=True)
class Build:
    cpu: Cpu | None = None
    motherboard: Motherboard | None = None
    memory: Memory | None = None
    storage: Sequence[Storage] = ()


@dataclass(frozen=True)
class Verdict:
    rule: str
    outcome: Outcome
    reason: str
    values: Mapping[str, str | None]


@dataclass(frozen=True)
class Evaluation:
    outcome: Outcome
    verdicts: list[Verdict]


def cpu_socket(build: Build) -> Verdict:
    values = {"cpu_socket": build.cpu.socket, "motherboard_socket": build.motherboard.socket}
    if None in values.values():
        return Verdict("cpu_socket", Outcome.UNKNOWN, "socket_unknown", values)
    if build.cpu.socket != build.motherboard.socket:
        return Verdict("cpu_socket", Outcome.INCOMPATIBLE, "socket_mismatch", values)
    return Verdict("cpu_socket", Outcome.COMPATIBLE, "socket_match", values)


def bios_support(build: Build) -> Verdict:
    support = build.motherboard.bios_support.get(build.cpu.generation)
    if support is None:
        return Verdict("bios_support", Outcome.UNKNOWN, "bios_support_unknown", {})
    if support.level == BiosSupportLevel.NEVER:
        return Verdict("bios_support", Outcome.INCOMPATIBLE, "bios_never_supports_cpu", {})
    if support.level == BiosSupportLevel.ANY_VERSION:
        return Verdict("bios_support", Outcome.COMPATIBLE, "bios_any_version", {})
    if support.minimum_version is None:
        return Verdict("bios_support", Outcome.WARNING, "bios_update_may_be_needed", {})
    values = {"minimum_version": support.minimum_version}
    return Verdict("bios_support", Outcome.WARNING, "bios_version_needed", values)


def memory_type(build: Build) -> Verdict:
    values = {
        "memory_type": build.memory.memory_type,
        "motherboard_memory_type": build.motherboard.memory_type,
    }
    if None in values.values():
        return Verdict("memory_type", Outcome.UNKNOWN, "memory_type_unknown", values)
    if build.memory.memory_type != build.motherboard.memory_type:
        return Verdict("memory_type", Outcome.INCOMPATIBLE, "memory_type_mismatch", values)
    return Verdict("memory_type", Outcome.COMPATIBLE, "memory_type_match", values)


def memory_fit(build: Build) -> Verdict:
    memory, motherboard = build.memory, build.motherboard
    values = {
        "modules": _text(memory.modules),
        "memory_slots": _text(motherboard.memory_slots),
        "capacity_gb": _text(memory.capacity_gb),
        "max_memory_gb": _text(motherboard.max_memory_gb),
    }
    match (
        _exceeds(memory.modules, motherboard.memory_slots),
        _exceeds(memory.capacity_gb, motherboard.max_memory_gb),
    ):
        case True, True:
            outcome, reason = Outcome.INCOMPATIBLE, "too_many_modules_and_too_much_memory"
        case True, _:
            outcome, reason = Outcome.INCOMPATIBLE, "too_many_modules"
        case _, True:
            outcome, reason = Outcome.INCOMPATIBLE, "too_much_memory"
        case False, False:
            outcome, reason = Outcome.COMPATIBLE, "memory_fits"
        case _:
            outcome, reason = Outcome.UNKNOWN, "memory_fit_unknown"
    return Verdict("memory_fit", outcome, reason, values)


def storage_slots(build: Build) -> Verdict:
    connections = [drive.connection for drive in build.storage]
    m2_sata_drives = connections.count(StorageConnection.M2_SATA)
    m2_drives = connections.count(StorageConnection.M2) + m2_sata_drives
    sata_drives = connections.count(StorageConnection.SATA)
    m2_slots, sata_ports = build.motherboard.m2_slots, build.motherboard.sata_ports
    values = {
        "m2_drives": _text(m2_drives),
        "m2_slots": _text(m2_slots),
        "sata_drives": _text(sata_drives),
        "sata_ports": _text(sata_ports),
    }
    match _exceeds(m2_drives, m2_slots), _exceeds(sata_drives, sata_ports):
        case True, True:
            outcome, reason = Outcome.INCOMPATIBLE, "not_enough_m2_slots_or_sata_ports"
        case True, _:
            outcome, reason = Outcome.INCOMPATIBLE, "not_enough_m2_slots"
        case _, True:
            outcome, reason = Outcome.INCOMPATIBLE, "not_enough_sata_ports"
        case False, False if m2_sata_drives and None not in connections:
            # Nobody records which M.2 slots support SATA.
            outcome, reason = Outcome.UNKNOWN, "m2_sata_support_unknown"
        case False, False if None not in connections:
            outcome, reason = Outcome.COMPATIBLE, "storage_fits"
        case _:
            outcome, reason = Outcome.UNKNOWN, "storage_slots_unknown"
    return Verdict("storage_slots", outcome, reason, values)


def with_another_drive(build: Build, drive: Storage) -> Build:
    """The Build as it concerns one more drive: without drives that cannot compete for its slot."""
    m2 = {StorageConnection.M2, StorageConnection.M2_SATA}
    competing = m2 if drive.connection in m2 else {drive.connection}
    others = [other for other in build.storage if other.connection in competing | {None}]
    return replace(build, storage=[*others, drive])


def _exceeds(needed: int | None, limit: int | None) -> bool | None:
    """None when that is not known. Needing nothing never exceeds a limit."""
    if needed == 0:
        return False
    if needed is None or limit is None:
        return None
    return needed > limit


def _text(number: int | None) -> str | None:
    return None if number is None else str(number)


# Each Rule with the parts it compares. It applies only when all of them are present.
RULES: list[tuple[Callable[[Build], Verdict], set[str]]] = [
    (cpu_socket, {"cpu", "motherboard"}),
    (bios_support, {"cpu", "motherboard"}),
    (memory_type, {"memory", "motherboard"}),
    (memory_fit, {"memory", "motherboard"}),
    (storage_slots, {"storage", "motherboard"}),
]


def evaluate(build: Build, about: str | None = None) -> Evaluation | None:
    """Every applicable Rule's verdict and the worst Outcome among them.

    `about` names one part, to leave out Rules that only compare the others. None when no Rule
    applies yet, which is not the same as Compatible.
    """
    verdicts = [
        rule(build)
        for rule, compared in RULES
        if all(getattr(build, part) for part in compared) and (about is None or about in compared)
    ]
    if not verdicts:
        return None
    worst = max((verdict.outcome for verdict in verdicts), key=list(Outcome).index)
    return Evaluation(worst, verdicts)
