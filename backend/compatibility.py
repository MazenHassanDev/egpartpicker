"""Judges whether the Products in a Build work together.

Plain Python, so that it can be tested alone and reused outside the website. Verdicts carry
reason codes and values, never sentences: putting them into words is the website's job.
"""

from collections.abc import Mapping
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


@dataclass(frozen=True)
class BiosSupport:
    level: BiosSupportLevel
    minimum_version: str | None = None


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


@dataclass(frozen=True, kw_only=True)
class Build:
    cpu: Cpu | None = None
    motherboard: Motherboard | None = None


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


def evaluate(build: Build) -> Evaluation | None:
    """Every applicable Rule's verdict and the worst Outcome among them.

    None when no Rule applies yet, which is not the same as Compatible.
    """
    verdicts = []
    if build.cpu and build.motherboard:
        verdicts += [cpu_socket(build), bios_support(build)]
    if not verdicts:
        return None
    worst = max((verdict.outcome for verdict in verdicts), key=list(Outcome).index)
    return Evaluation(worst, verdicts)
