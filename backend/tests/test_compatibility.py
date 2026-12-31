"""Rules judge parts and specs. Nothing here touches a database."""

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
    GraphicsCard,
    Limits,
    Memory,
    Motherboard,
    Outcome,
    PowerSupply,
    Reminder,
    Storage,
    StorageConnection,
    evaluate,
    missing_parts,
    reminders,
)

# Chosen by these tests, so that they hold whatever the starting values are.
LIMITS = Limits(tight_fit_mm=10, power_margin_percent=30)


def verdict_of(rule, **parts):
    evaluation = evaluate(Build(**parts), LIMITS)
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
    assert verdict.values == {"height_mm": str(height_mm), "max_cooler_height_mm": "160"}


def test_an_air_cooler_that_is_too_tall_is_incompatible():
    verdict = air_cooler_verdict(161, 160)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "cooler_too_tall"
    assert verdict.values == {"height_mm": "161", "max_cooler_height_mm": "160"}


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
    assert verdict.values["radiator_mm"] == str(radiator_mm)


@pytest.mark.parametrize(("radiator_mm", "largest"), [(360, 240), (420, 280)])
def test_a_radiator_that_is_too_long_is_incompatible(radiator_mm, largest):
    verdict = liquid_cooler_verdict(radiator_mm, max_radiator_120_mm=240, max_radiator_140_mm=280)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "radiator_too_long"
    assert verdict.values == {
        "radiator_mm": str(radiator_mm),
        "max_radiator_mm": str(largest),
    }


def test_a_radiator_of_a_width_the_case_never_holds_is_incompatible():
    verdict = liquid_cooler_verdict(280, max_radiator_120_mm=360, max_radiator_140_mm=0)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "no_place_for_radiator"
    assert verdict.values == {"radiator_mm": "280", "max_radiator_mm": "0"}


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


def graphics_card_verdict(length_mm, allowed):
    return verdict_of(
        "graphics_card_length",
        graphics_card=GraphicsCard(length_mm=length_mm),
        case=Case(max_graphics_card_mm=allowed),
    )


@pytest.mark.parametrize("length_mm", [240, 320])
def test_a_graphics_card_with_room_to_spare_is_compatible(length_mm):
    verdict = graphics_card_verdict(length_mm, 330)

    assert verdict.outcome == Outcome.COMPATIBLE
    assert verdict.reason == "graphics_card_fits"
    assert verdict.values == {"length_mm": str(length_mm), "max_graphics_card_mm": "330"}


@pytest.mark.parametrize("length_mm", [321, 330])
def test_a_graphics_card_that_barely_fits_is_a_warning(length_mm):
    verdict = graphics_card_verdict(length_mm, 330)

    assert verdict.outcome == Outcome.WARNING
    assert verdict.reason == "graphics_card_fits_tightly"
    assert verdict.values == {"length_mm": str(length_mm), "max_graphics_card_mm": "330"}


def test_a_graphics_card_that_is_too_long_is_incompatible():
    verdict = graphics_card_verdict(331, 330)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "graphics_card_too_long"
    assert verdict.values == {"length_mm": "331", "max_graphics_card_mm": "330"}


@pytest.mark.parametrize(("length_mm", "allowed"), [(None, 330), (300, None), (None, None)])
def test_a_missing_graphics_card_length_or_allowance_is_unknown(length_mm, allowed):
    verdict = graphics_card_verdict(length_mm, allowed)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "graphics_card_length_unknown"


def test_the_tight_fit_distance_can_be_changed():
    build = Build(graphics_card=GraphicsCard(length_mm=315), case=Case(max_graphics_card_mm=330))

    assert evaluate(build, Limits(tight_fit_mm=15)).outcome == Outcome.COMPATIBLE
    assert evaluate(build, Limits(tight_fit_mm=16)).outcome == Outcome.WARNING


def wattage_verdict(capacity_watts, tdp_watts=125, power_watts=300):
    return verdict_of(
        "power_supply_wattage",
        cpu=Cpu(tdp_watts=tdp_watts),
        graphics_card=GraphicsCard(power_watts=power_watts),
        power_supply=PowerSupply(capacity_watts=capacity_watts),
    )


# The CPU's 125 W, the card's 300 W and 75 W for the rest make 500 W. With 30% more, 650 W.
@pytest.mark.parametrize(
    ("capacity_watts", "outcome", "reason"),
    [
        (850, Outcome.COMPATIBLE, "enough_power"),
        (650, Outcome.COMPATIBLE, "enough_power"),
        (649, Outcome.WARNING, "little_power_to_spare"),
        (500, Outcome.WARNING, "little_power_to_spare"),
        (499, Outcome.INCOMPATIBLE, "not_enough_power"),
    ],
)
def test_a_power_supply_is_judged_by_the_estimated_need(capacity_watts, outcome, reason):
    verdict = wattage_verdict(capacity_watts)

    assert verdict.outcome == outcome
    assert verdict.reason == reason
    assert verdict.values == {
        "capacity_watts": str(capacity_watts),
        "estimated_watts": "500",
        "recommended_watts": "650",
    }


def test_the_recommended_wattage_is_rounded_up():
    verdict = wattage_verdict(651, tdp_watts=126)

    assert verdict.values["recommended_watts"] == "652"
    assert verdict.outcome == Outcome.WARNING


@pytest.mark.parametrize(
    ("capacity_watts", "tdp_watts", "power_watts"),
    [(None, 125, 300), (850, None, 300), (850, 125, None), (None, None, None)],
)
def test_a_missing_wattage_is_unknown(capacity_watts, tdp_watts, power_watts):
    verdict = wattage_verdict(capacity_watts, tdp_watts, power_watts)

    assert verdict.outcome == Outcome.UNKNOWN
    assert verdict.reason == "power_need_unknown"


@pytest.mark.parametrize(("tdp_watts", "power_watts"), [(None, 450), (450, None)])
def test_a_power_supply_too_weak_for_one_part_is_incompatible_whatever_the_other_needs(
    tdp_watts, power_watts
):
    verdict = wattage_verdict(500, tdp_watts, power_watts)

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.reason == "not_enough_power"
    assert verdict.values["estimated_watts"] == "525"


def test_the_power_margin_can_be_changed():
    build = Build(cpu=Cpu(tdp_watts=125), power_supply=PowerSupply(capacity_watts=240))

    assert evaluate(build, Limits(power_margin_percent=20)).outcome == Outcome.COMPATIBLE
    assert evaluate(build, Limits(power_margin_percent=21)).outcome == Outcome.WARNING


@pytest.mark.parametrize(
    "part", [{"cpu": Cpu(tdp_watts=125)}, {"graphics_card": GraphicsCard(power_watts=125)}]
)
def test_a_power_supply_is_judged_with_only_a_cpu_or_a_graphics_card(part):
    verdict = verdict_of(
        "power_supply_wattage", power_supply=PowerSupply(capacity_watts=199), **part
    )

    assert verdict.outcome == Outcome.INCOMPATIBLE
    assert verdict.values["estimated_watts"] == "200"


def test_a_part_is_not_blamed_when_the_others_already_need_too_much_power():
    build = Build(
        cpu=Cpu(tdp_watts=65),
        graphics_card=GraphicsCard(power_watts=575),
        power_supply=PowerSupply(capacity_watts=500),
    )

    assert evaluate(build, LIMITS, about="cpu") is None
    assert evaluate(build, LIMITS, about="graphics_card").outcome == Outcome.INCOMPATIBLE
    assert evaluate(build, LIMITS, about="power_supply").outcome == Outcome.INCOMPATIBLE


def test_a_part_that_needs_too_much_power_by_itself_is_blamed_even_if_another_does_too():
    build = Build(
        cpu=Cpu(tdp_watts=170),
        graphics_card=GraphicsCard(power_watts=300),
        power_supply=PowerSupply(capacity_watts=200),
    )

    assert evaluate(build, LIMITS, about="cpu").outcome == Outcome.INCOMPATIBLE
    assert evaluate(build, LIMITS, about="graphics_card").outcome == Outcome.INCOMPATIBLE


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
        Build(cpu=Cpu(), graphics_card=GraphicsCard()),
        Build(power_supply=PowerSupply(), case=Case()),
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


@pytest.mark.parametrize(
    ("cooler_included", "expected"),
    [
        (False, [Reminder.NO_COOLER]),
        (None, [Reminder.COOLER_MAY_BE_NEEDED]),
        (True, []),
    ],
)
def test_a_cpu_without_a_cooler_gives_a_reminder(cooler_included, expected):
    cpu = Cpu(cooler_included=cooler_included, integrated_graphics=True)

    assert reminders(Build(cpu=cpu)) == expected


@pytest.mark.parametrize(
    "build",
    [
        Build(),
        Build(case=Case()),
        Build(cpu=Cpu(), cooler=Cooler(), graphics_card=GraphicsCard()),
    ],
)
def test_there_are_no_reminders_with_the_parts_or_without_a_cpu(build):
    assert reminders(build) == []


@pytest.mark.parametrize(
    ("integrated_graphics", "expected"),
    [
        (False, [Reminder.NO_DISPLAY_OUTPUT]),
        (None, [Reminder.GRAPHICS_CARD_MAY_BE_NEEDED]),
        (True, []),
    ],
)
def test_nothing_to_produce_a_picture_gives_a_reminder(integrated_graphics, expected):
    cpu = Cpu(integrated_graphics=integrated_graphics)

    assert reminders(Build(cpu=cpu, cooler=Cooler())) == expected


ALL_PARTS = {
    "cpu": Cpu(),
    "motherboard": Motherboard(),
    "memory": Memory(),
    "graphics_card": GraphicsCard(),
    "storage": [Storage()],
    "power_supply": PowerSupply(),
    "case": Case(),
    "cooler": Cooler(),
}


def test_an_empty_build_misses_every_part():
    assert missing_parts(Build()) == list(ALL_PARTS)


def test_a_build_with_every_part_misses_none():
    assert missing_parts(Build(**ALL_PARTS)) == []


@pytest.mark.parametrize("part", ALL_PARTS)
def test_a_part_that_is_not_chosen_is_missing(part):
    others = {name: chosen for name, chosen in ALL_PARTS.items() if name != part}

    assert missing_parts(Build(**others)) == [part]


@pytest.mark.parametrize(
    ("part", "spec"), [("cooler", "cooler_included"), ("graphics_card", "integrated_graphics")]
)
@pytest.mark.parametrize(("known", "missing"), [(True, False), (False, True), (None, True)])
def test_what_the_cpu_brings_itself_is_not_missing(part, spec, known, missing):
    parts = ALL_PARTS | {"cpu": Cpu(**{spec: known}), part: None}

    assert missing_parts(Build(**parts)) == ([part] if missing else [])


def test_a_reminder_does_not_change_the_outcome():
    build = Build(
        cpu=Cpu(
            socket="AM5",
            generation="Ryzen 7000",
            cooler_included=False,
            integrated_graphics=False,
        ),
        motherboard=Motherboard(socket="AM5", bios_support={"Ryzen 7000": ANY_VERSION}),
    )

    assert reminders(build) == [Reminder.NO_COOLER, Reminder.NO_DISPLAY_OUTPUT]
    assert evaluate(build).outcome == Outcome.COMPATIBLE
