"""The use cases every library starts with. Data only: add more on the provider page, not here."""

from __future__ import annotations

import uuid
from typing import Any, Final

SPACE: Final = uuid.UUID("5a3f2a52-6d0e-4b0e-9a55-0c1f6f3b7d21")  # keeps the ids the same on every PC
EVERY_DAY: Final = [0, 1, 2, 3, 4, 5, 6]
NIGHT: Final = {"days": EVERY_DAY, "start": "22:00", "end": "06:00"}
MINUTE: Final = 60

FACTORY, GODOWN, RESTAURANT = "Factory", "Godown", "Restaurant"
SHOP, OFFICE, BANK, ROAD = "Shop", "Office and staff areas", "Bank", "Road and parking"

# What it means: (measure, compare, number, the client may change the number)
NOBODY = ("people_in_zone", "gt", 0, False)
SOMEBODY = ("people_in_zone", "lt", 1, False)
TOO_FEW = ("people_in_zone", "lt", 2, True)
ALONE = ("people_in_zone", "eq", 1, False)
CROWD = ("people_in_zone", "gt", 5, True)
STILL = ("people_still_in_zone", "gt", 0, False)
KIT = ("people_missing_ppe", "gt", 0, False)
VEHICLE = ("vehicles_in_zone", "gt", 0, False)
VEHICLES = ("vehicles_in_zone", "gt", 5, True)
NEAR = ("people_near_vehicle", "gt", 0, False)
ANIMAL = ("animals_in_zone", "gt", 0, False)

Line = tuple[str, str, tuple[str, str, int, bool], int, str, list[str], dict[str, Any]]
AT_NIGHT: Final[dict[str, Any]] = {"window": NIGHT}
NO_PERMIT: Final[dict[str, Any]] = {"permit": "without"}

LINES: Final[tuple[Line, ...]] = (
    (
        "Night entry",
        "Somebody is in the area at night.",
        NOBODY,
        1,
        "high",
        [FACTORY, GODOWN, RESTAURANT, SHOP, OFFICE, BANK],
        AT_NIGHT,
    ),
    (
        "No entry area",
        "Nobody is allowed here at any time.",
        NOBODY,
        1,
        "high",
        [FACTORY, GODOWN, RESTAURANT, SHOP, BANK],
        {},
    ),
    (
        "Entry without a permit",
        "Somebody is here while no permit to work is open.",
        NOBODY,
        1,
        "high",
        [FACTORY],
        NO_PERMIT,
    ),
    (
        "Inside the machine fence",
        "Somebody is inside the fence of a machine.",
        NOBODY,
        1,
        "high",
        [FACTORY],
        {},
    ),
    (
        "Crossing a conveyor",
        "Somebody is on or over the belt area.",
        NOBODY,
        1,
        "high",
        [FACTORY, GODOWN],
        {},
    ),
    (
        "Boundary wall at night",
        "Somebody is on or near the wall at night.",
        NOBODY,
        1,
        "high",
        [FACTORY, GODOWN, OFFICE],
        AT_NIGHT,
    ),
    (
        "Guard post empty",
        "Nobody is at the gate or guard post.",
        SOMEBODY,
        3 * MINUTE,
        "high",
        [FACTORY, GODOWN, OFFICE, BANK],
        {},
    ),
    ("Operator missing", "Nobody is at the machine.", SOMEBODY, 5 * MINUTE, "medium", [FACTORY], {}),
    ("Boiler unattended", "Nobody is in the boiler area.", SOMEBODY, 3 * MINUTE, "high", [FACTORY], {}),
    (
        "Too few people at work",
        "Fewer people than the job needs.",
        TOO_FEW,
        5 * MINUTE,
        "medium",
        [FACTORY, GODOWN, RESTAURANT, SHOP],
        {},
    ),
    (
        "Working alone",
        "One person is alone where two are needed.",
        ALONE,
        2 * MINUTE,
        "high",
        [FACTORY, GODOWN],
        {},
    ),
    (
        "Person not moving",
        "Somebody has not moved for a while.",
        STILL,
        MINUTE,
        "high",
        [FACTORY, GODOWN, OFFICE],
        {},
    ),
    (
        "Too many people in a room",
        "More people than the room allows.",
        CROWD,
        MINUTE,
        "medium",
        [FACTORY, RESTAURANT, SHOP, OFFICE, BANK],
        {},
    ),
    (
        "Helmet, vest or other kit missing",
        "Somebody is without the kit you tick.",
        KIT,
        30,
        "high",
        [FACTORY, GODOWN],
        {},
    ),
    (
        "Cap, apron or gloves missing",
        "Somebody in the kitchen is without the kit you tick.",
        KIT,
        30,
        "medium",
        [RESTAURANT],
        {},
    ),
    (
        "Person near a vehicle",
        "Somebody is on foot close to a vehicle.",
        NEAR,
        3,
        "high",
        [FACTORY, GODOWN, ROAD],
        {},
    ),
    (
        "Truck waiting too long",
        "A vehicle has stayed in the bay too long.",
        VEHICLE,
        45 * MINUTE,
        "medium",
        [FACTORY, GODOWN],
        {},
    ),
    (
        "Stray animal",
        "A dog, cat or cow is in the area.",
        ANIMAL,
        10,
        "medium",
        [FACTORY, GODOWN, RESTAURANT, ROAD],
        {},
    ),
    (
        "Counter empty",
        "Nobody is at the counter.",
        SOMEBODY,
        3 * MINUTE,
        "medium",
        [RESTAURANT, SHOP, BANK],
        {},
    ),
    (
        "Queue too long",
        "More people are waiting than you want.",
        CROWD,
        2 * MINUTE,
        "medium",
        [RESTAURANT, SHOP, BANK],
        {},
    ),
    (
        "Guest waiting to be seated",
        "Somebody is standing in the waiting area too long.",
        NOBODY,
        5 * MINUTE,
        "low",
        [RESTAURANT],
        {},
    ),
    (
        "Kitchen used after hours",
        "Somebody is in the kitchen after closing.",
        NOBODY,
        5,
        "high",
        [RESTAURANT],
        AT_NIGHT,
    ),
    (
        "Store room entry",
        "Somebody is in the store room.",
        NOBODY,
        5,
        "medium",
        [RESTAURANT, SHOP, OFFICE, GODOWN],
        {},
    ),
    (
        "Cash area entry",
        "Somebody is in the cash area.",
        NOBODY,
        1,
        "high",
        [RESTAURANT, SHOP, BANK],
        AT_NIGHT,
    ),
    (
        "Shop floor without staff",
        "Nobody is in the staff area of the shop.",
        SOMEBODY,
        5 * MINUTE,
        "medium",
        [SHOP],
        {},
    ),
    ("Reception empty", "Nobody is at the reception.", SOMEBODY, 5 * MINUTE, "medium", [OFFICE, BANK], {}),
    (
        "Work area empty in working hours",
        "Nobody is in the area while work should go on.",
        SOMEBODY,
        15 * MINUTE,
        "low",
        [OFFICE, FACTORY],
        {"window": {"days": [0, 1, 2, 3, 4, 5], "start": "10:00", "end": "18:00"}},
    ),
    ("Server room entry", "Somebody is in the server room.", NOBODY, 1, "high", [OFFICE, BANK], {}),
    (
        "Cash machine room crowded",
        "More people than allowed are in the cash machine room.",
        CROWD,
        30,
        "high",
        [BANK],
        {},
    ),
    (
        "Staying too long at the cash machine",
        "Somebody stays in the cash machine room too long.",
        NOBODY,
        5 * MINUTE,
        "medium",
        [BANK],
        {},
    ),
    (
        "No parking area",
        "A vehicle is standing where parking is not allowed.",
        VEHICLE,
        2 * MINUTE,
        "medium",
        [ROAD, SHOP, OFFICE],
        {},
    ),
    (
        "Emergency way blocked by a vehicle",
        "A vehicle stands on the way kept free for emergencies.",
        VEHICLE,
        MINUTE,
        "high",
        [ROAD, FACTORY, OFFICE],
        {},
    ),
    (
        "Vehicles pile up",
        "More vehicles than normal are standing in the area.",
        VEHICLES,
        2 * MINUTE,
        "medium",
        [ROAD, FACTORY],
        {},
    ),
    ("Person on the road", "Somebody is on foot where only vehicles belong.", NOBODY, 3, "high", [ROAD], {}),
    ("Animal on the road", "A cow, dog or other animal is on the road.", ANIMAL, 5, "high", [ROAD], {}),
)


def rows() -> list[dict[str, Any]]:
    return [
        {
            "id": uuid.uuid5(SPACE, name),
            "name": name,
            "help": text,
            "measure": means[0],
            "compare": means[1],
            "value": float(means[2]),
            "value_open": means[3],
            "for_seconds": seconds,
            "severity": severity,
            "packs": packs,
            "retired": False,
            "window": extra.get("window"),
            "permit": extra.get("permit", "any"),
        }
        for name, text, means, seconds, severity, packs, extra in LINES
    ]
