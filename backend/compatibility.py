"""Judges whether the Products in a Build work together.

Plain Python, so that it can be tested alone and reused outside the website. Verdicts carry
reason codes and values, never sentences: putting them into words is the website's job.
"""

from collections.abc import Mapping, Set
from dataclasses import dataclass, field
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
    COOLER_MAY_BE_MISSING = "cooler_may_be_missing"


@dataclass(frozen=True)
class BiosSupport:
    level: BiosSupportLevel
    minimum_version: str | None = None


# A spec that is None is not known.


@dataclass(frozen=True, kw_only=True)
class Cpu:
    socket: str | None = None
    generation: str | None = None
    cooler_included: bool | None = None


@dataclass(frozen=True, kw_only=True)
class Motherboard:
    socket: str | None = None
    form_factor: FormFactor | None = None
    # By CPU generation. A generation that is absent is not known to be supported or unsupported.
    bios_support: Mapping[str, BiosSupport] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Case:
    largest_motherboard: FormFactor | None = None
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
    case: Case | None = None
    cooler: Cooler | None = None


@dataclass(frozen=True)
class Verdict:
    rule: str
    outcome: Outcome
    reason: str
    values: Mapping[str, str | int | None]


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
    values = {"height_mm": height, "max_cooler_height_mm": allowed}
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
    values = {"radiator_mm": size, "max_radiator_mm": largest}
    if None in values.values():
        return Verdict("cooler_size", Outcome.UNKNOWN, "radiator_size_unknown", values)
    if largest == 0:
        return Verdict("cooler_size", Outcome.INCOMPATIBLE, "no_place_for_radiator", values)
    if size > largest:
        return Verdict("cooler_size", Outcome.INCOMPATIBLE, "radiator_too_long", values)
    return Verdict("cooler_size", Outcome.COMPATIBLE, "radiator_fits", values)


# Each Rule with the parts it compares. It applies only when a Build has them all.
RULES = [
    (cpu_socket, {"cpu", "motherboard"}),
    (bios_support, {"cpu", "motherboard"}),
    (motherboard_size, {"motherboard", "case"}),
    (cooler_socket, {"cpu", "cooler"}),
    (cooler_size, {"cooler", "case"}),
]


def evaluate(build: Build, involving: str | None = None) -> Evaluation | None:
    """Every applicable Rule's verdict and the worst Outcome among them.

    Given the name of a part, only the Rules that compare it: problems between the other parts
    say nothing about it. None when no Rule applies yet, which is not the same as Compatible.
    """
    verdicts = [
        rule(build)
        for rule, parts in RULES
        if all(getattr(build, part) for part in parts) and (involving is None or involving in parts)
    ]
    if not verdicts:
        return None
    worst = max((verdict.outcome for verdict in verdicts), key=list(Outcome).index)
    return Evaluation(worst, verdicts)


def reminders(build: Build) -> list[Reminder]:
    if not build.cpu or build.cooler or build.cpu.cooler_included:
        return []
    if build.cpu.cooler_included is None:
        return [Reminder.COOLER_MAY_BE_MISSING]
    return [Reminder.NO_COOLER]
