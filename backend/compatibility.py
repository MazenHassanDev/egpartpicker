"""Judges whether the Products in a Build work together.

Plain Python, so that it can be tested alone and reused outside the website. Verdicts carry
reason codes and values, never sentences: putting them into words is the website's job.
"""

from collections.abc import Callable, Mapping, Sequence, Set
from dataclasses import dataclass, field, fields, replace
from enum import StrEnum
from functools import partial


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


class FormFactor(StrEnum):
    """Listed from smallest to largest. A case that holds one also holds the smaller ones."""

    MINI_ITX = "Mini-ITX"
    MICRO_ATX = "Micro-ATX"
    ATX = "ATX"
    E_ATX = "E-ATX"


class CoolerType(StrEnum):
    AIR = "air"
    LIQUID = "liquid"


class Reminder(StrEnum):
    """Something a Build seems to lack. It never changes the Build's Outcome."""

    NO_COOLER = "no_cooler"
    COOLER_MAY_BE_NEEDED = "cooler_may_be_needed"
    NO_DISPLAY_OUTPUT = "no_display_output"
    GRAPHICS_CARD_MAY_BE_NEEDED = "graphics_card_may_be_needed"


@dataclass(frozen=True, kw_only=True)
class Limits:
    """Where a Warning starts, for Rules that leave it to judgement."""

    # A graphics card with less room to spare than this fits tightly.
    tight_fit_mm: int = 10
    # How much more than the estimated need a power supply should give.
    power_margin_percent: int = 30


# What the motherboard, memory, drives and fans are taken to need together.
OTHER_PARTS_WATTS = 75


# A spec that is None is not known.


@dataclass(frozen=True, kw_only=True)
class Cpu:
    socket: str | None = None
    generation: str | None = None
    tdp_watts: int | None = None
    integrated_graphics: bool | None = None
    cooler_included: bool | None = None


@dataclass(frozen=True, kw_only=True)
class Motherboard:
    socket: str | None = None
    form_factor: FormFactor | None = None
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
class GraphicsCard:
    length_mm: int | None = None
    # Of the whole card, not only its chip.
    power_watts: int | None = None


@dataclass(frozen=True, kw_only=True)
class Storage:
    """One storage drive."""

    connection: StorageConnection | None = None


@dataclass(frozen=True, kw_only=True)
class PowerSupply:
    capacity_watts: int | None = None


@dataclass(frozen=True, kw_only=True)
class Case:
    largest_motherboard: FormFactor | None = None
    max_graphics_card_mm: int | None = None
    max_cooler_height_mm: int | None = None
    # The largest radiator for 120 mm fans and for 140 mm fans, which are wider: a place for a
    # 360 mm radiator does not hold a 280 mm one. Zero when there is no place at all.
    max_radiator_120_mm: int | None = None
    max_radiator_140_mm: int | None = None


@dataclass(frozen=True, kw_only=True)
class Cooler:
    # Every CPU socket it supports. One that is absent is not supported.
    sockets: Set[str] | None = None
    cooler_type: CoolerType | None = None
    # Of an air cooler.
    height_mm: int | None = None
    # Of a liquid cooler.
    radiator_mm: int | None = None


@dataclass(frozen=True, kw_only=True)
class Build:
    cpu: Cpu | None = None
    motherboard: Motherboard | None = None
    memory: Memory | None = None
    graphics_card: GraphicsCard | None = None
    storage: Sequence[Storage] = ()
    power_supply: PowerSupply | None = None
    case: Case | None = None
    cooler: Cooler | None = None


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


def motherboard_size(build: Build) -> Verdict:
    size, largest = build.motherboard.form_factor, build.case.largest_motherboard
    values = {"form_factor": size, "largest_motherboard": largest}
    if None in values.values():
        return Verdict("motherboard_size", Outcome.UNKNOWN, "motherboard_size_unknown", values)
    sizes = list(FormFactor)
    if sizes.index(size) > sizes.index(largest):
        return Verdict("motherboard_size", Outcome.INCOMPATIBLE, "motherboard_too_large", values)
    return Verdict("motherboard_size", Outcome.COMPATIBLE, "motherboard_fits", values)


def cooler_socket(build: Build) -> Verdict:
    socket, supported = build.cpu.socket, build.cooler.sockets
    values = {"cpu_socket": socket}
    if socket is None or supported is None:
        return Verdict("cooler_socket", Outcome.UNKNOWN, "cooler_socket_unknown", values)
    if socket not in supported:
        return Verdict(
            "cooler_socket", Outcome.INCOMPATIBLE, "cooler_does_not_support_socket", values
        )
    return Verdict("cooler_socket", Outcome.COMPATIBLE, "cooler_supports_socket", values)


def cooler_size(build: Build) -> Verdict:
    if build.cooler.cooler_type is None:
        return Verdict("cooler_size", Outcome.UNKNOWN, "cooler_type_unknown", {})
    if build.cooler.cooler_type == CoolerType.LIQUID:
        return _radiator_size(build.cooler, build.case)
    return _cooler_height(build.cooler, build.case)


def _cooler_height(cooler: Cooler, case: Case) -> Verdict:
    height, allowed = cooler.height_mm, case.max_cooler_height_mm
    values = {"height_mm": _text(height), "max_cooler_height_mm": _text(allowed)}
    if None in values.values():
        return Verdict("cooler_size", Outcome.UNKNOWN, "cooler_height_unknown", values)
    if height > allowed:
        return Verdict("cooler_size", Outcome.INCOMPATIBLE, "cooler_too_tall", values)
    return Verdict("cooler_size", Outcome.COMPATIBLE, "cooler_height_fits", values)


def _radiator_size(cooler: Cooler, case: Case) -> Verdict:
    size = cooler.radiator_mm
    if size is None:
        largest = None
    else:
        # A radiator's length is a multiple of its fans' size.
        largest = case.max_radiator_140_mm if size % 140 == 0 else case.max_radiator_120_mm
    values = {"radiator_mm": _text(size), "max_radiator_mm": _text(largest)}
    if None in values.values():
        return Verdict("cooler_size", Outcome.UNKNOWN, "radiator_size_unknown", values)
    if largest == 0:
        return Verdict("cooler_size", Outcome.INCOMPATIBLE, "no_place_for_radiator", values)
    if size > largest:
        return Verdict("cooler_size", Outcome.INCOMPATIBLE, "radiator_too_long", values)
    return Verdict("cooler_size", Outcome.COMPATIBLE, "radiator_fits", values)


def graphics_card_length(build: Build, tight_fit_mm: int) -> Verdict:
    length, allowed = build.graphics_card.length_mm, build.case.max_graphics_card_mm
    values = {"length_mm": _text(length), "max_graphics_card_mm": _text(allowed)}
    if None in values.values():
        outcome, reason = Outcome.UNKNOWN, "graphics_card_length_unknown"
    elif length > allowed:
        outcome, reason = Outcome.INCOMPATIBLE, "graphics_card_too_long"
    elif allowed - length < tight_fit_mm:
        outcome, reason = Outcome.WARNING, "graphics_card_fits_tightly"
    else:
        outcome, reason = Outcome.COMPATIBLE, "graphics_card_fits"
    return Verdict("graphics_card_length", outcome, reason, values)


def power_supply_wattage(build: Build, margin_percent: int) -> Verdict:
    """Judges by the parts chosen so far: a CPU, a graphics card or both."""
    needs = []
    if build.cpu:
        needs.append(build.cpu.tdp_watts)
    if build.graphics_card:
        needs.append(build.graphics_card.power_watts)
    capacity = build.power_supply.capacity_watts
    # At least this much, when the need of a part is not known.
    estimated = OTHER_PARTS_WATTS + sum(need for need in needs if need is not None)
    # Whole numbers, rounded up.
    recommended = -(-estimated * (100 + margin_percent) // 100)
    values = {
        "capacity_watts": _text(capacity),
        "estimated_watts": _text(estimated),
        "recommended_watts": _text(recommended),
    }
    if capacity is not None and capacity < estimated:
        outcome, reason = Outcome.INCOMPATIBLE, "not_enough_power"
    elif capacity is None or None in needs:
        outcome, reason = Outcome.UNKNOWN, "power_need_unknown"
    elif capacity < recommended:
        outcome, reason = Outcome.WARNING, "little_power_to_spare"
    else:
        outcome, reason = Outcome.COMPATIBLE, "enough_power"
    return Verdict("power_supply_wattage", outcome, reason, values)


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


@dataclass(frozen=True)
class Rule:
    judge: Callable[[Build], Verdict]
    # It applies only when all of these are present, and one of `any_of` if there are any.
    compared: Set[str]
    any_of: Set[str] = frozenset()

    def applies_to(self, build: Build) -> bool:
        return all(getattr(build, part) for part in self.compared) and (
            not self.any_of or any(getattr(build, part) for part in self.any_of)
        )

    def concerns(self, build: Build, part: str) -> bool:
        """Whether its verdict has to do with the part, rather than only with the others.

        If the others are Incompatible without it, it is only to blame when it would be without
        them too.
        """
        if part not in self.compared | self.any_of:
            return False
        without_it = replace(build, **{part: None})
        without_others = replace(build, **{other: None for other in self.any_of - {part}})
        return not self._rules_out(without_it) or self._rules_out(without_others)

    def _rules_out(self, build: Build) -> bool:
        return self.applies_to(build) and self.judge(build).outcome == Outcome.INCOMPATIBLE


def rules(limits: Limits) -> list[Rule]:
    return [
        Rule(cpu_socket, {"cpu", "motherboard"}),
        Rule(bios_support, {"cpu", "motherboard"}),
        Rule(memory_type, {"memory", "motherboard"}),
        Rule(memory_fit, {"memory", "motherboard"}),
        Rule(storage_slots, {"storage", "motherboard"}),
        Rule(motherboard_size, {"motherboard", "case"}),
        Rule(
            partial(graphics_card_length, tight_fit_mm=limits.tight_fit_mm),
            {"graphics_card", "case"},
        ),
        Rule(cooler_socket, {"cpu", "cooler"}),
        Rule(cooler_size, {"cooler", "case"}),
        Rule(
            partial(power_supply_wattage, margin_percent=limits.power_margin_percent),
            {"power_supply"},
            any_of={"cpu", "graphics_card"},
        ),
    ]


def evaluate(
    build: Build, limits: Limits = Limits(), about: str | None = None
) -> Evaluation | None:
    """Every applicable Rule's verdict and the worst Outcome among them.

    `about` names one part, to leave out problems that only concern the others. None when no Rule
    applies yet, which is not the same as Compatible.
    """
    verdicts = [
        rule.judge(build)
        for rule in rules(limits)
        if rule.applies_to(build) and (about is None or rule.concerns(build, about))
    ]
    if not verdicts:
        return None
    worst = max((verdict.outcome for verdict in verdicts), key=list(Outcome).index)
    return Evaluation(worst, verdicts)


def reminders(build: Build) -> list[Reminder]:
    if not build.cpu:
        return []
    found = []
    if not build.cooler and not build.cpu.cooler_included:
        unknown = build.cpu.cooler_included is None
        found.append(Reminder.COOLER_MAY_BE_NEEDED if unknown else Reminder.NO_COOLER)
    if not build.graphics_card and not build.cpu.integrated_graphics:
        unknown = build.cpu.integrated_graphics is None
        found.append(
            Reminder.GRAPHICS_CARD_MAY_BE_NEEDED if unknown else Reminder.NO_DISPLAY_OUTPUT
        )
    return found


def missing_parts(build: Build) -> list[str]:
    """The parts still to choose, without a cooler or graphics card that the CPU makes optional."""
    optional = set()
    if build.cpu and build.cpu.cooler_included:
        optional.add("cooler")
    if build.cpu and build.cpu.integrated_graphics:
        optional.add("graphics_card")
    return [
        part.name
        for part in fields(Build)
        if not getattr(build, part.name) and part.name not in optional
    ]
