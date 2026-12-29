"""Pravi fajl sa rasporedom iz CSV izvoza rasporeda koji je trenutno u upotrebi.

    python -m app.importing.convert data/trenutni_raspored.csv data/raspodela.json data/raspored.json

CSV nosi ono čega u raspodeli nema: učionice, grupe i termine. Raspodela nosi
identifikatore, zvanja i podatke o predmetima. Nastavnici i predmeti se uparuju
po nazivu. Šta ne može da se upari ostaje bez identifikatora, a podaci koji se
ne mogu izvesti iz CSV fajla ostaju prazni.

Ovo je privremeno rešenje dok fakultet ne dostavi potpune podatke.
"""

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path

from app.importing.data import COMPUTER_ROOM, LECTURE_HALL

DAYS = {"PON": 0, "UTO": 1, "SRE": 2, "ČET": 3, "PET": 4}
FIRST_HOUR = 9

# Tip nastave u CSV fajlu. Model poznaje samo predavanja i vežbe.
CLASS_TYPES = {
    "predavanja": "predavanja",
    "predavanje": "predavanja",
    "predavanja i vežbe": "predavanja",
    "vežbe": "vezbe",
    "demonstracije": "vezbe",
}

# Drugi znak oznake grupe određuje studijski program: 312 je SI, 3s2 je S.
PROGRAM_BY_MARK = {"0": "RN", "1": "SI", "2": "RI", "s": "S", "d": "MD", "sm": "MS"}
# Oznake grupa za koje program nije poznat.
GROUPS_WITHOUT_PROGRAM = re.compile(r"^13\d$")

ROOM_TYPES = {"u": COMPUTER_ROOM, "a": LECTURE_HALL, "MD": "MD", "online": "online"}
# Učionice bez oznake tipa u zagradi. Sale na Kolarcu primaju više grupa, kao amfiteatri.
ROOM_TYPES_BY_NAME = {re.compile(r"^Kolarac\b"): LECTURE_HALL}

EXCLUDED_SUBJECT = re.compile(r"^MCF\b")


def normalize(text: str) -> str:
    """Naziv bez dijakritika, velikih slova i viška razmaka, za poređenje."""
    text = text.replace("đ", "dj").replace("Đ", "Dj")
    plain = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", plain).strip().lower()


def split_subject(value: str) -> tuple[str, str, str]:
    """ "Uvod u programiranje - Vežbe 4" daje naziv, tip nastave i oznaku termina."""
    name, _, kind = value.rpartition(" - ")
    label = kind.strip()
    kind_name = re.sub(r"\s*\d+$", "", label).lower()
    if not name or kind_name not in CLASS_TYPES:
        raise ValueError(f"nepoznat oblik predmeta „{value}”")
    return name.strip(), CLASS_TYPES[kind_name], label


def split_groups(value: str) -> list[str]:
    """Deli po zarezima van zagrada: "LA - ponovci (RI, SI)" je jedna grupa."""
    return [part.strip() for part in re.split(r",\s*(?![^()]*\))", value) if part.strip()]


def parse_time(value: str) -> tuple[int, int, int]:
    """ "PON 09:15–11" daje dan, početni slot i trajanje u slotovima."""
    match = re.fullmatch(r"(\S+) (\d{2}):15[–-](\d{2})", value.strip())
    if not match or match.group(1) not in DAYS:
        raise ValueError(f"nepoznat oblik termina „{value}”")
    start, end = int(match.group(2)), int(match.group(3))
    return DAYS[match.group(1)], start - FIRST_HOUR, end - start


def parse_room(value: str) -> tuple[str, str | None]:
    """ "Raf 3 (u)" daje naziv i tip učionice.

    Učionica bez oznake dobija tip po nazivu ili, ako ga nema, svoj naziv kao tip.
    Takva učionica je jedina svog tipa, pa časovi koji je traže ostaju u njoj.
    """
    match = re.fullmatch(r"(.*?)\s*\((.+)\)", value.strip())
    if match:
        return match.group(1), ROOM_TYPES.get(match.group(2), match.group(2))
    name = value.strip()
    return name, next((kind for pattern, kind in ROOM_TYPES_BY_NAME.items() if pattern.search(name)), name)


def parse_group(name: str) -> dict:
    """Program i godina iz oznake grupe. Ponovci nemaju ni jedno ni drugo."""
    match = re.fullmatch(r"(\d)(sm|[0-9a-z])\w*", name)
    if not match or GROUPS_WITHOUT_PROGRAM.match(name):
        year = int(name[0]) if GROUPS_WITHOUT_PROGRAM.match(name) else None
        return {"name": name, "studyProgram": None, "studyYear": year}
    program = PROGRAM_BY_MARK.get(match.group(2))
    # Master grupe nisu na osnovnim studijama, pa nemaju godinu od 1 do 4.
    year = None if program == "MS" or program is None else int(match.group(1))
    return {"name": name, "studyProgram": program, "studyYear": year}


class Matcher:
    """Uparuje nazive iz CSV fajla sa nastavnicima i predmetima iz raspodele."""

    def __init__(self, records: list[dict], aliases: dict[str, int]):
        self.teachers = {}
        self.subjects_by_name = defaultdict(list)
        self.subjects_by_id = {}
        self.allocation_ids = {}
        for record in records:
            teacher, subject = record["teacher"], record["subject"]
            self.teachers.setdefault(normalize(f"{teacher['firstName']} {teacher['lastName']}"), teacher)
            if subject["id"] not in self.subjects_by_id:
                self.subjects_by_id[subject["id"]] = subject
                self.subjects_by_name[normalize(subject["name"])].append(subject)
            self.allocation_ids.setdefault((teacher["id"], subject["id"], record["classType"]), record["id"])
        self.aliases = aliases
        self.used_subject_ids: set[int] = set()

    def teacher(self, name: str) -> dict | None:
        return self.teachers.get(normalize(name))

    def subject(self, name: str, programs: set[str]) -> dict | None:
        """Traži po celom nazivu, pa po nazivu bez zagrade, pa po nazivu u zagradi."""
        if name in self.aliases:
            return self._take([self.subjects_by_id[self.aliases[name]]], programs)
        names = [name]
        with_alias = re.fullmatch(r"(.*?)\s*\((.+)\)", name)
        if with_alias:
            names += [with_alias.group(1), with_alias.group(2)]
        for candidate in names:
            found = self._take(self.subjects_by_name.get(normalize(candidate), []), programs)
            if found:
                return found
        return None

    def _take(self, candidates: list[dict], programs: set[str]) -> dict | None:
        """Bira predmet zimskog semestra koji još nije uparen, najbolje sa istim programom."""
        free = [c for c in candidates if c["id"] not in self.used_subject_ids and c["semester"] % 2 == 1]
        if not free:
            return None
        free.sort(key=lambda c: not programs & set(c["studyProgram"].split()))
        self.used_subject_ids.add(free[0]["id"])
        return free[0]


def convert(rows: list[dict], records: list[dict], aliases: dict[str, int] | None = None) -> tuple[dict, list[str]]:
    """Vraća sadržaj novog fajla i spisak napomena o onome što nije upareno."""
    matcher = Matcher(records, aliases or {})
    notes: list[str] = []

    sessions = []
    for number, row in enumerate(rows, start=2):
        if EXCLUDED_SUBJECT.match(row["Predmet"]):
            continue
        try:
            subject, class_type, label = split_subject(row["Predmet"])
            day, start_slot, duration = parse_time(row["Termin"])
        except ValueError as error:
            notes.append(f"Red {number} je preskočen: {error}.")
            continue
        room, room_type = parse_room(row["Učionica"])
        sessions.append(
            {
                "subject": subject,
                "teacher": row["Profesor"].strip(),
                "classType": class_type,
                "label": label,
                "groups": split_groups(row["Grupe"]),
                "room": room,
                "roomType": room_type,
                "day": day,
                "startSlot": start_slot,
                "durationSlots": duration,
                "time": row["Termin"].strip(),
                "eLearning": row.get("eLearning", "").strip() or None,
            }
        )

    groups = {name: parse_group(name) for s in sessions for name in s["groups"]}
    rooms = {s["room"]: {"name": s["room"], "type": s["roomType"]} for s in sessions}

    by_subject = defaultdict(list)
    by_teacher = defaultdict(list)
    for s in sessions:
        by_subject[s["subject"]].append(s)
        by_teacher[s["teacher"]].append(s)

    teachers = {name: _teacher(name, taught, matcher.teacher(name), notes) for name, taught in by_teacher.items()}
    subjects = {name: _subject(name, held, groups, matcher, notes) for name, held in by_subject.items()}

    by_allocation = defaultdict(list)
    for s in sessions:
        by_allocation[(s["subject"], s["classType"], s["teacher"])].append(s)

    allocations = []
    for (subject, class_type, teacher), held in by_allocation.items():
        held.sort(key=lambda s: (_label_number(s["label"]), s["day"], s["startSlot"]))
        allocations.append(
            {
                "id": matcher.allocation_ids.get((teachers[teacher]["id"], subjects[subject]["id"], class_type)),
                "teacher": teachers[teacher],
                "subject": subjects[subject],
                "classType": class_type,
                "sessionCount": len(held),
                "sessions": [
                    {key: s[key] for key in ("label", "groups", "room", "day", "startSlot", "durationSlots", "time")}
                    for s in held
                ],
            }
        )

    content = {
        "term": "zimski",
        "scheduleName": "Trenutni raspored",
        "rooms": sorted(rooms.values(), key=lambda r: _natural(r["name"])),
        "groups": sorted(groups.values(), key=lambda g: _natural(g["name"])),
        "allocations": allocations,
    }
    return content, notes


def _teacher(name: str, taught: list[dict], match: dict | None, notes: list[str]) -> dict:
    first_name, _, last_name = name.rpartition(" ")
    if match is None:
        notes.append(f"Nastavnik „{name}” nije u raspodeli.")
        # Ko drži predavanja vodi se kao nastavnik, ostali kao saradnici.
        lectures = any(s["classType"] == "predavanja" for s in taught)
        return {
            "id": None,
            "email": None,
            "firstName": first_name,
            "lastName": last_name,
            "title": "nastavnik" if lectures else "saradnik",
        }
    return {
        "id": match["id"],
        "email": match.get("email"),
        "firstName": first_name,
        "lastName": last_name,
        "title": match["title"],
    }


def _subject(name: str, held: list[dict], groups: dict[str, dict], matcher: Matcher, notes: list[str]) -> dict:
    attending = [groups[g] for s in held for g in s["groups"]]
    programs = {g["studyProgram"] for g in attending if g["studyProgram"]}
    counts = Counter(s["classType"] for s in held)
    links = [s["eLearning"] for s in held if s["eLearning"]]
    subject = {
        "lectureSessions": counts["predavanja"],
        "exerciseSessions": counts["vezbe"],
        "eLearning": links[0] if links else None,
    }

    match = matcher.subject(name, programs)
    if match is not None:
        return {
            "id": match["id"],
            "name": name,
            "studyProgram": match["studyProgram"],
            "semester": match["semester"],
            "lectureHours": match["lectureHours"],
            "exerciseHours": match["exerciseHours"],
            "practicumHours": match["practicumHours"],
            "mandatory": match["mandatory"],
            **subject,
        }

    notes.append(f"Predmet „{name}” nije u raspodeli.")
    years = [g["studyYear"] for g in attending if g["studyYear"]]
    if years:
        semester = 2 * min(years) - 1
    else:
        # Master grupe slušaju predmete sedmog semestra. Ostalo je bez podatka.
        semester = 7 if "MS" in programs else 1
    return {
        "id": None,
        "name": name,
        "studyProgram": " ".join(sorted(programs)),
        "semester": semester,
        "lectureHours": _usual_duration(held, "predavanja"),
        "exerciseHours": _usual_duration(held, "vezbe"),
        "practicumHours": None,
        "mandatory": None,
        **subject,
    }


def _usual_duration(held: list[dict], class_type: str) -> int:
    durations = Counter(s["durationSlots"] for s in held if s["classType"] == class_type)
    return durations.most_common(1)[0][0] if durations else 0


def _label_number(label: str) -> int:
    match = re.search(r"(\d+)$", label)
    return int(match.group(1)) if match else 0


def _natural(text: str) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.importing.convert", description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="CSV izvoz rasporeda")
    parser.add_argument("allocation", type=Path, help="JSON fajl sa raspodelom")
    parser.add_argument("output", type=Path, help="novi JSON fajl")
    parser.add_argument("--aliases", type=Path, help="JSON: naziv predmeta u CSV fajlu → id predmeta u raspodeli")
    arguments = parser.parse_args(argv)

    with arguments.csv.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    records = json.loads(arguments.allocation.read_text(encoding="utf-8-sig"))
    aliases = json.loads(arguments.aliases.read_text(encoding="utf-8")) if arguments.aliases else {}

    content, notes = convert(rows, records, aliases)
    arguments.output.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sessions = sum(a["sessionCount"] for a in content["allocations"])
    print(f"Upisano: {len(content['allocations'])} raspodela, {sessions} časova, "
          f"{len(content['rooms'])} učionica, {len(content['groups'])} grupa.")
    if notes:
        print(f"Napomene ({len(notes)}):")
        for note in notes:
            print(f"  {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
