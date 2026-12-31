"""Rules judge parts and specs. Nothing here touches a database."""

from dataclasses import replace

import pytest

from compatibility import (
    BiosSupport,
    BiosSupportLevel,
    Build,
    Case,
    Cooler,
    CoolerType,
    Cpu,
    FormFactor,
    Motherboard,
    Outcome,
    Reminder,
    evaluate,
    reminders,
)


def verdict_of(rule, **parts):
    evaluation = evaluate(Build(**parts))
    [verdict] = [verdict for verdict in evaluation.verdicts if verdict.rule == rule]
    return verdict


def test_matching_sockets_are_compatible():
    verdict = verdict_of("cpu_socket", cpu=Cpu(socket="AM5"), motherboard=Motherboard(socket="AM5"))

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "socket_match"
    assert verdict.values == {"cpu_socket": "AM5", "motherboard_socket": "AM5"}


def test_different_sockets_are_incompatible():
    verdict = verdict_of("cpu_socket", cpu=Cpu(socket="AM4"), motherboard=Motherboard(socket="AM5"))

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "socket_mismatch"
    assert verdict.values == {"cpu_socket": "AM4", "motherboard_socket": "AM5"}


@pytest.mark.parametrize(
    ("cpu_socket", "motherboard_socket"), [(None, "AM5"), ("AM5", None), (None, None)]
)
def test_a_missing_socket_is_unknown(cpu_socket, motherboard_socket):
    verdict = verdict_of(
        "cpu_socket",
        cpu=Cpu(socket=cpu_socket),
        motherboard=Motherboard(socket=motherboard_socket),
    )

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "socket_unknown"


def bios_verdict(generation, bios_support):
    return verdict_of(
        "bios_support",
        cpu=Cpu(generation=generation),
        motherboard=Motherboard(bios_support=bios_support),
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


def motherboard_size_verdict(form_factor, largest_motherboard):
    return verdict_of(
        "motherboard_size",
        motherboard=Motherboard(form_factor=form_factor),
        case=Case(largest_motherboard=largest_motherboard),
    )


@pytest.mark.parametrize("form_factor", [FormFactor.MICRO_ATX, FormFactor.MINI_ITX])
def test_a_motherboard_no_larger_than_the_case_holds_is_compatible(form_factor):
    verdict = motherboard_size_verdict(form_factor, FormFactor.MICRO_ATX)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "motherboard_fits"
    assert verdict.values == {"form_factor": form_factor, "largest_motherboard": "Micro-ATX"}


@pytest.mark.parametrize("form_factor", [FormFactor.ATX, FormFactor.E_ATX])
def test_a_motherboard_larger_than_the_case_holds_is_incompatible(form_factor):
    verdict = motherboard_size_verdict(form_factor, FormFactor.MICRO_ATX)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "motherboard_too_large"
    assert verdict.values == {"form_factor": form_factor, "largest_motherboard": "Micro-ATX"}


@pytest.mark.parametrize(
    ("form_factor", "largest_motherboard"),
    [(None, FormFactor.ATX), (FormFactor.ATX, None), (None, None)],
)
def test_a_missing_motherboard_or_case_size_is_unknown(form_factor, largest_motherboard):
    verdict = motherboard_size_verdict(form_factor, largest_motherboard)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "motherboard_size_unknown"


def cooler_socket_verdict(cpu_socket, sockets):
    return verdict_of("cooler_socket", cpu=Cpu(socket=cpu_socket), cooler=Cooler(sockets=sockets))


def test_a_cooler_that_supports_the_cpu_socket_is_compatible():
    verdict = cooler_socket_verdict("AM5", {"AM4", "AM5"})

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "cooler_supports_socket"
    assert verdict.values == {"cpu_socket": "AM5"}


def test_a_cooler_that_does_not_support_the_cpu_socket_is_incompatible():
    verdict = cooler_socket_verdict("AM5", {"AM4"})

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "cooler_does_not_support_socket"
    assert verdict.values == {"cpu_socket": "AM5"}


@pytest.mark.parametrize(("cpu_socket", "sockets"), [(None, {"AM5"}), ("AM5", None), (None, None)])
def test_a_missing_cpu_socket_or_cooler_support_is_unknown(cpu_socket, sockets):
    verdict = cooler_socket_verdict(cpu_socket, sockets)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "cooler_socket_unknown"


def air_cooler_verdict(height_mm, max_cooler_height_mm):
    return verdict_of(
        "cooler_size",
        cooler=Cooler(cooler_type=CoolerType.AIR, height_mm=height_mm),
        case=Case(max_cooler_height_mm=max_cooler_height_mm),
    )


@pytest.mark.parametrize("height_mm", [120, 160])
def test_an_air_cooler_no_taller_than_the_case_allows_is_compatible(height_mm):
    verdict = air_cooler_verdict(height_mm, 160)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "cooler_height_fits"
    assert verdict.values == {"height_mm": height_mm, "max_cooler_height_mm": 160}


def test_an_air_cooler_that_is_too_tall_is_incompatible():
    verdict = air_cooler_verdict(161, 160)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "cooler_too_tall"
    assert verdict.values == {"height_mm": 161, "max_cooler_height_mm": 160}


@pytest.mark.parametrize(("height_mm", "allowed"), [(None, 160), (160, None), (None, None)])
def test_a_missing_cooler_height_or_allowance_is_unknown(height_mm, allowed):
    verdict = air_cooler_verdict(height_mm, allowed)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "cooler_height_unknown"


def liquid_cooler_verdict(radiator_mm, **case):
    return verdict_of(
        "cooler_size",
        cooler=Cooler(cooler_type=CoolerType.LIQUID, radiator_mm=radiator_mm),
        case=Case(**case),
    )


# Radiators for 140 mm fans are wider, so a place for a 360 mm one does not hold a 280 mm one.
@pytest.mark.parametrize("radiator_mm", [120, 240, 360, 140, 280])
def test_a_radiator_the_case_has_a_place_for_is_compatible(radiator_mm):
    verdict = liquid_cooler_verdict(radiator_mm, max_radiator_120_mm=360, max_radiator_140_mm=280)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "radiator_fits"
    assert verdict.values["radiator_mm"] == radiator_mm


@pytest.mark.parametrize(("radiator_mm", "largest"), [(360, 240), (420, 280)])
def test_a_radiator_that_is_too_long_is_incompatible(radiator_mm, largest):
    verdict = liquid_cooler_verdict(radiator_mm, max_radiator_120_mm=240, max_radiator_140_mm=280)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "radiator_too_long"
    assert verdict.values == {"radiator_mm": radiator_mm, "max_radiator_mm": largest}


def test_a_radiator_of_a_width_the_case_never_holds_is_incompatible():
    verdict = liquid_cooler_verdict(280, max_radiator_120_mm=360, max_radiator_140_mm=0)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "no_place_for_radiator"
    assert verdict.values == {"radiator_mm": 280, "max_radiator_mm": 0}


@pytest.mark.parametrize(
    ("radiator_mm", "case"),
    [
        (None, {"max_radiator_120_mm": 360, "max_radiator_140_mm": 280}),
        (240, {"max_radiator_140_mm": 280}),
        (280, {"max_radiator_120_mm": 360}),
    ],
)
def test_a_missing_radiator_size_or_place_is_unknown(radiator_mm, case):
    verdict = liquid_cooler_verdict(radiator_mm, **case)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "radiator_size_unknown"


def test_a_cooler_that_may_be_air_or_liquid_is_unknown():
    verdict = verdict_of(
        "cooler_size", cooler=Cooler(height_mm=100), case=Case(max_cooler_height_mm=160)
    )

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "cooler_type_unknown"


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


def test_a_part_is_judged_only_by_the_rules_that_involve_it():
    build = Build(
        cpu=Cpu(socket="AM5"),
        motherboard=Motherboard(socket="AM4", form_factor=FormFactor.ATX),
        case=Case(largest_motherboard=FormFactor.ATX),
    )

    evaluation = evaluate(build, involving="case")

    assert evaluation.outcome == Outcome.COMPATIBLE
    assert [verdict.rule for verdict in evaluation.verdicts] == ["motherboard_size"]


def test_a_part_that_no_rule_involves_yet_has_no_outcome():
    build = Build(cpu=Cpu(socket="AM5"), motherboard=Motherboard(socket="AM5"), case=Case())

    assert evaluate(replace(build, motherboard=None), involving="case") is None


@pytest.mark.parametrize(
    ("cooler_included", "expected"),
    [
        (False, [Reminder.NO_COOLER]),
        (None, [Reminder.COOLER_MAY_BE_MISSING]),
        (True, []),
    ],
)
def test_a_cpu_without_a_cooler_gives_a_reminder(cooler_included, expected):
    assert reminders(Build(cpu=Cpu(cooler_included=cooler_included))) == expected


@pytest.mark.parametrize(
    "build", [Build(), Build(cpu=Cpu(cooler_included=False), cooler=Cooler()), Build(case=Case())]
)
def test_there_is_no_cooler_reminder_with_a_cooler_or_without_a_cpu(build):
    assert reminders(build) == []


def test_a_reminder_does_not_change_the_outcome():
    build = Build(
        cpu=Cpu(socket="AM5", generation="Ryzen 7000", cooler_included=False),
        motherboard=Motherboard(socket="AM5", bios_support={"Ryzen 7000": ANY_VERSION}),
    )

    assert reminders(build) == [Reminder.NO_COOLER]
    assert evaluate(build).outcome == Outcome.COMPATIBLE
