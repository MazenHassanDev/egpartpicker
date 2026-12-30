"""Rules judge parts and specs. Nothing here touches a database."""

import pytest

from compatibility import (
    BiosSupport,
    BiosSupportLevel,
    Build,
    Cpu,
    Motherboard,
    Outcome,
    evaluate,
)


def verdict_of(rule, cpu, motherboard):
    evaluation = evaluate(Build(cpu=cpu, motherboard=motherboard))
    [verdict] = [verdict for verdict in evaluation.verdicts if verdict.rule == rule]
    return verdict


def test_matching_sockets_are_compatible():
    verdict = verdict_of("cpu_socket", Cpu(socket="AM5"), Motherboard(socket="AM5"))

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "socket_match"
    assert verdict.values == {"cpu_socket": "AM5", "motherboard_socket": "AM5"}


def test_different_sockets_are_incompatible():
    verdict = verdict_of("cpu_socket", Cpu(socket="AM4"), Motherboard(socket="AM5"))

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "socket_mismatch"
    assert verdict.values == {"cpu_socket": "AM4", "motherboard_socket": "AM5"}


@pytest.mark.parametrize(
    ("cpu_socket", "motherboard_socket"), [(None, "AM5"), ("AM5", None), (None, None)]
)
def test_a_missing_socket_is_unknown(cpu_socket, motherboard_socket):
    verdict = verdict_of(
        "cpu_socket", Cpu(socket=cpu_socket), Motherboard(socket=motherboard_socket)
    )

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "socket_unknown"


def bios_verdict(generation, bios_support):
    return verdict_of(
        "bios_support", Cpu(generation=generation), Motherboard(bios_support=bios_support)
    )


def test_a_cpu_supported_by_every_bios_version_is_compatible():
    verdict = bios_verdict("Ryzen 7000", {"Ryzen 7000": BiosSupport(BiosSupportLevel.ANY_VERSION)})

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "bios_any_version"


def test_a_cpu_that_needs_a_known_bios_version_is_a_warning():
    support = BiosSupport(BiosSupportLevel.NEWER_VERSION, minimum_version="7D77v1D")

    verdict = bios_verdict("Ryzen 9000", {"Ryzen 9000": support})

    assert verdict.outcome == Outcome.WARNING
    assert verdict.reason == "bios_version_needed"
    assert verdict.values == {"minimum_version": "7D77v1D"}


def test_a_cpu_that_needs_an_unspecified_bios_update_is_a_warning():
    support = BiosSupport(BiosSupportLevel.NEWER_VERSION)

    verdict = bios_verdict("Ryzen 9000", {"Ryzen 9000": support})

    assert verdict.outcome == Outcome.WARNING
    assert verdict.reason == "bios_update_may_be_needed"


def test_a_cpu_no_bios_version_supports_is_incompatible():
    verdict = bios_verdict("Ryzen 1000", {"Ryzen 1000": BiosSupport(BiosSupportLevel.NEVER)})

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "bios_never_supports_cpu"


@pytest.mark.parametrize("generation", [None, "Ryzen 9000"])
def test_bios_support_nobody_recorded_is_unknown(generation):
    recorded = {"Ryzen 7000": BiosSupport(BiosSupportLevel.ANY_VERSION)}

    verdict = bios_verdict(generation, recorded)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "bios_support_unknown"


ANY_VERSION = BiosSupport(BiosSupportLevel.ANY_VERSION)
NEWER_VERSION = BiosSupport(BiosSupportLevel.NEWER_VERSION)
NEVER = BiosSupport(BiosSupportLevel.NEVER)


@pytest.mark.parametrize(
    ("motherboard_socket", "support", "worst"),
    [
        ("AM5", ANY_VERSION, Outcome.COMPATIBLE),
        ("AM5", NEWER_VERSION, Outcome.WARNING),
        (None, NEWER_VERSION, Outcome.UNKNOWN),
        (None, NEVER, Outcome.INCOMPATIBLE),
        ("AM4", ANY_VERSION, Outcome.INCOMPATIBLE),
        ("AM4", NEWER_VERSION, Outcome.INCOMPATIBLE),
    ],
)
def test_a_build_takes_its_worst_outcome(motherboard_socket, support, worst):
    build = Build(
        cpu=Cpu(socket="AM5", generation="Ryzen 9000"),
        motherboard=Motherboard(socket=motherboard_socket, bios_support={"Ryzen 9000": support}),
    )

    assert evaluate(build).outcome == worst


@pytest.mark.parametrize(
    "build", [Build(), Build(cpu=Cpu(socket="AM5")), Build(motherboard=Motherboard(socket="AM5"))]
)
def test_a_build_no_rule_applies_to_has_no_outcome(build):
    assert evaluate(build) is None
