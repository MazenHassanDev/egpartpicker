"""Rules judge parts and specs. Nothing here touches a database."""

import pytest

from compatibility import (
    BiosSupport,
    BiosSupportLevel,
    Build,
    Cpu,
    Memory,
    Motherboard,
    Outcome,
    Storage,
    StorageConnection,
    evaluate,
)


def verdict_of(rule, cpu=None, motherboard=None, **others):
    evaluation = evaluate(Build(cpu=cpu, motherboard=motherboard, **others))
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


def memory_type_verdict(memory_type, motherboard_type):
    return verdict_of(
        "memory_type",
        memory=Memory(memory_type=memory_type),
        motherboard=Motherboard(memory_type=motherboard_type),
    )


def test_memory_of_the_motherboards_type_is_compatible():
    verdict = memory_type_verdict("DDR5", "DDR5")

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "memory_type_match"
    assert verdict.values == {"memory_type": "DDR5", "motherboard_memory_type": "DDR5"}


def test_memory_of_another_type_is_incompatible():
    verdict = memory_type_verdict("DDR4", "DDR5")

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "memory_type_mismatch"
    assert verdict.values == {"memory_type": "DDR4", "motherboard_memory_type": "DDR5"}


@pytest.mark.parametrize(
    ("memory_type", "motherboard_type"), [(None, "DDR5"), ("DDR5", None), (None, None)]
)
def test_a_missing_memory_type_is_unknown(memory_type, motherboard_type):
    verdict = memory_type_verdict(memory_type, motherboard_type)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "memory_type_unknown"


def memory_fit_verdict(modules, capacity_gb, memory_slots, max_memory_gb):
    return verdict_of(
        "memory_fit",
        memory=Memory(modules=modules, capacity_gb=capacity_gb),
        motherboard=Motherboard(memory_slots=memory_slots, max_memory_gb=max_memory_gb),
    )


@pytest.mark.parametrize("kit", [(2, 32), (4, 128)], ids=["with room left", "exactly"])
def test_a_memory_kit_within_the_motherboards_limits_is_compatible(kit):
    verdict = memory_fit_verdict(*kit, memory_slots=4, max_memory_gb=128)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "memory_fits"


@pytest.mark.parametrize(
    ("kit", "limits", "reason"),
    [
        ((4, 64), (2, 128), "too_many_modules"),
        ((2, 96), (4, 64), "too_much_memory"),
        ((4, 192), (2, 128), "too_many_modules_and_too_much_memory"),
        # What is known is enough to rule the kit out.
        ((4, None), (2, 128), "too_many_modules"),
        ((4, 64), (2, None), "too_many_modules"),
        ((None, 96), (4, 64), "too_much_memory"),
        ((2, 96), (None, 64), "too_much_memory"),
    ],
)
def test_a_memory_kit_beyond_the_motherboards_limits_is_incompatible(kit, limits, reason):
    verdict = memory_fit_verdict(*kit, *limits)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == reason


def test_a_memory_verdict_carries_the_numbers_it_compared():
    assert memory_fit_verdict(4, 192, 2, None).values == {
        "modules": "4",
        "memory_slots": "2",
        "capacity_gb": "192",
        "max_memory_gb": None,
    }


@pytest.mark.parametrize(
    ("kit", "limits"),
    [
        ((None, 32), (4, 128)),
        ((2, None), (4, 128)),
        ((2, 32), (None, 128)),
        ((2, 32), (4, None)),
    ],
)
def test_a_memory_kit_that_may_not_fit_is_unknown(kit, limits):
    verdict = memory_fit_verdict(*kit, *limits)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "memory_fit_unknown"


def storage_verdict(connections, m2_slots, sata_ports):
    return verdict_of(
        "storage_slots",
        storage=[Storage(connection=connection) for connection in connections],
        motherboard=Motherboard(m2_slots=m2_slots, sata_ports=sata_ports),
    )


M2, SATA = StorageConnection.M2, StorageConnection.SATA
M2_SATA = StorageConnection.M2_SATA


@pytest.mark.parametrize(
    ("connections", "m2_slots", "sata_ports"),
    [
        ([M2], 2, 4),
        ([M2, M2, SATA], 2, 1),
        # Nothing needs the slots that are not known.
        ([M2], 1, None),
        ([SATA], None, 1),
    ],
)
def test_a_slot_for_every_drive_is_compatible(connections, m2_slots, sata_ports):
    verdict = storage_verdict(connections, m2_slots, sata_ports)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "storage_fits"


@pytest.mark.parametrize(
    ("connections", "m2_slots", "sata_ports", "reason"),
    [
        ([M2], 0, 4, "not_enough_m2_slots"),
        ([M2, M2, M2], 2, 4, "not_enough_m2_slots"),
        ([SATA], 2, 0, "not_enough_sata_ports"),
        ([M2, SATA, SATA], 2, 1, "not_enough_sata_ports"),
        ([M2, M2, SATA], 1, 0, "not_enough_m2_slots_or_sata_ports"),
        # What is known is enough to rule the drives out.
        ([M2, M2, None], 1, None, "not_enough_m2_slots"),
        ([M2, SATA], None, 0, "not_enough_sata_ports"),
        ([M2, M2_SATA], 1, 4, "not_enough_m2_slots"),
    ],
)
def test_a_drive_without_a_slot_is_incompatible(connections, m2_slots, sata_ports, reason):
    verdict = storage_verdict(connections, m2_slots, sata_ports)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == reason


def test_a_storage_verdict_counts_every_drive():
    assert storage_verdict([M2, SATA, M2], 1, None).values == {
        "m2_drives": "2",
        "m2_slots": "1",
        "sata_drives": "1",
        "sata_ports": None,
    }


@pytest.mark.parametrize(
    ("connections", "m2_slots", "sata_ports"),
    [([M2], None, 4), ([SATA], 2, None), ([None], 2, 4), ([M2, None], 2, 4)],
)
def test_a_drive_that_may_have_no_slot_is_unknown(connections, m2_slots, sata_ports):
    verdict = storage_verdict(connections, m2_slots, sata_ports)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "storage_slots_unknown"


def test_an_m2_drive_that_uses_sata_is_unknown_even_with_a_free_slot():
    verdict = storage_verdict([M2_SATA], 2, 4)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "m2_sata_support_unknown"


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
    "build",
    [
        Build(),
        Build(cpu=Cpu(socket="AM5")),
        Build(motherboard=Motherboard(socket="AM5")),
        Build(cpu=Cpu(), memory=Memory(), storage=[Storage()]),
    ],
)
def test_a_build_no_rule_applies_to_has_no_outcome(build):
    assert evaluate(build) is None


def test_only_rules_about_the_parts_present_are_judged():
    build = Build(motherboard=Motherboard(), memory=Memory())

    assert [verdict.rule for verdict in evaluate(build).verdicts] == ["memory_type", "memory_fit"]


def test_one_part_can_be_judged_without_problems_between_the_others():
    build = Build(
        cpu=Cpu(socket="AM4"),
        motherboard=Motherboard(
            socket="AM5", memory_type="DDR5", memory_slots=4, max_memory_gb=128
        ),
        memory=Memory(memory_type="DDR5", modules=2, capacity_gb=32),
    )

    assert evaluate(build).outcome == Outcome.INCOMPATIBLE
    assert evaluate(build, about="memory").outcome == Outcome.COMPATIBLE
    assert evaluate(build, about="storage") is None
