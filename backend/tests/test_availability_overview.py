"""Pregled dostupnosti nastavnika u semestru i provera izvodljivosti."""

from app.constraints.feasibility import ERROR, WARNING, findings
from tests.test_schedule_weeks import winter  # noqa: F401

DAYS = [0, 1, 2, 3, 4]
ALL = {(day, slot) for day in DAYS for slot in range(12)}


def levels(unavailable=frozenset(), prefer=frozenset(), durations=(2, 2, 2)) -> list[str]:
    return [finding.level for finding in findings(DAYS, 12, set(unavailable), set(prefer), list(durations))]


def free_only(*cells) -> set:
    """Sve ćelije su „ne može” osim navedenih."""
    return ALL - set(cells)


def test_teacher_without_restrictions_has_no_findings():
    assert levels() == []


def test_teacher_without_classes_has_no_findings():
    assert levels(unavailable=ALL, durations=()) == []


def test_fewer_free_slots_than_teaching_slots_is_an_error():
    found = findings(DAYS, 12, free_only((0, 0), (0, 1), (0, 2), (0, 3), (0, 4)), set(), [2, 2, 2])

    assert [(f.level, f.message) for f in found] == [
        (ERROR, "Nema dovoljno mesta: nastave je 6 č, a slobodnih termina 5.")
    ]


def test_class_longer_than_any_free_run_is_an_error():
    # Deset slobodnih slotova, ali nikad tri zaredom u istom danu.
    scattered = free_only(*[(day, slot) for day in DAYS for slot in (0, 11)])

    found = findings(DAYS, 12, scattered, set(), [3, 1])

    assert [f.level for f in found] == [ERROR]
    assert found[0].message == "Čas ne može da stane: najduži čas traje 3 č, a najduži slobodan niz u danu 1 č."


def test_free_run_does_not_continue_into_the_next_day():
    # Poslednji slot ponedeljka i prva dva utorka nisu niz od tri.
    assert levels(unavailable=free_only((0, 11), (1, 0), (1, 1), (3, 5), (3, 6)), durations=(3,)) == [ERROR]


def test_little_room_is_a_warning():
    # Šest slotova nastave: osam slobodnih je tesno, a devet nije.
    eight = [(0, slot) for slot in range(8)]

    assert levels(unavailable=free_only(*eight)) == [WARNING]
    assert levels(unavailable=free_only(*eight, (1, 0))) == []


def test_exactly_enough_room_is_tight_and_not_an_error():
    assert levels(unavailable=free_only(*[(0, slot) for slot in range(6)])) == [WARNING]


def test_fewer_preferred_slots_than_teaching_slots_is_a_warning():
    assert levels(prefer={(0, 0), (0, 1)}) == [WARNING]
    assert levels(prefer={(0, slot) for slot in range(6)}) == []


def test_errors_come_before_warnings():
    assert levels(unavailable=free_only((0, 0), (0, 1)), prefer={(0, 0)}) == [ERROR, WARNING]


def overview(client, semester) -> dict:
    response = client.get(f"/api/semesters/{semester.id}/availability")
    assert response.status_code == 200
    return response.json()


def names(data: dict) -> list[str]:
    return [row["teacher"]["last_name"] for row in data["teachers"]]


def test_overview_has_the_grid_and_teachers_with_classes(client, winter):
    data = overview(client, winter)

    assert (data["days"], data["first_slot_start"], data["slots_per_day"], data["slot_minutes"]) == (
        [0, 1, 2, 3, 4],
        "09:15:00",
        12,
        60,
    )
    assert names(data) == sorted(names(data))
    for row in data["teachers"]:
        assert row["classes"]
        assert row["load_slots"] == sum(c["duration_slots"] for c in row["classes"])
        assert row["availability"]["entered"] is False
        assert row["findings"] == []


def test_teacher_without_classes_is_not_in_the_overview(client, winter):
    client.post("/api/teachers", json={"first_name": "Nikola", "last_name": "Aaa", "title": "teacher"})

    assert "Aaa" not in names(overview(client, winter))


def test_overview_shows_the_entry_and_puts_problems_first(client, winter):
    before = overview(client, winter)
    last, middle = before["teachers"][-1], before["teachers"][-2]
    everything = [[day, slot] for day in range(5) for slot in range(12)]
    client.put(
        f"/api/semesters/{winter.id}/teachers/{last['teacher']['id']}/availability",
        json={"unavailable": everything, "note": "Ne može nikad."},
    )
    client.put(
        f"/api/semesters/{winter.id}/teachers/{middle['teacher']['id']}/availability", json={"prefer": [[0, 0]]}
    )

    rows = overview(client, winter)["teachers"]

    assert [row["teacher"]["id"] for row in rows[:2]] == [last["teacher"]["id"], middle["teacher"]["id"]]
    assert rows[0]["availability"]["note"] == "Ne može nikad."
    assert len(rows[0]["availability"]["unavailable"]) == 60
    assert [finding["level"] for finding in rows[0]["findings"]] == ["error", "error"]
    assert [finding["level"] for finding in rows[1]["findings"]] == ["warning"]
    assert names({"teachers": rows[2:]}) == sorted(names({"teachers": rows[2:]}))


def test_overview_of_unknown_semester_is_not_found(client):
    assert client.get("/api/semesters/0/availability").status_code == 404
