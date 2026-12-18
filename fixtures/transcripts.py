"""Independent synthetic audit witnesses. Never derive these from compiled catalog rules."""

from packages.planner.audit_types import AuditRequest
from packages.planner.records import Attempt

# Statistical course, communication, fourth ordered elective, minimum for programming II.
CASES = {
    "2016-2017": ("MATH 3332", "COM 1100", "CS 4472", "C"),
    "2017-2018": ("MATH 3332", "COM 1100", "CS 4242", "C"),
    "2018-2019": ("MATH 3332", "COM 1100", "CS 4365", "B"),
    "2019-2020": ("MATH 3332", "COM 1100", "CS 4265", "B"),
    "2020-2021": ("MATH 2332", "COM 1100", "CS 4265", "B"),
    "2021-2022": ("STAT 2332", "COM 1100", "CS 4265", "B"),
    "2022-2023": ("STAT 2332", "COMM 1100", "CS 4265", "B"),
    "2023-2024": ("STAT 2332", "COMM 1100", "CS 4265", "B"),
    "2024-2025": ("STAT 2332", "COMM 1100", "CS 4265", "B"),
    "2025-2026": ("STAT 2332", "COMM 1100", "CS 4265", "B"),
    "2026-2027": ("STAT 2332", "COMM 1100", "CS 4265", "C"),
}
PATHS = {
    "ai": ["CS 3642", "CS 4267", "CS 4732", "CS 4742", "CS 4277"],
    "data": ["CS 4265", "CS 4412", "CS 4422", "CS 4522", "CS 4524"],
    "cyber": ["CS 3626", "CS 4612", "CS 4622", "CS 4626", "IT 4823"],
}


def passing_record(year: str, branch: str = "general") -> AuditRequest:
    """A ledger fixture, not a claim of historic offerings or enrollment permission."""
    start = int(year[:4])
    statistics, communication, fourth, _ = CASES[year]
    early = start <= 2017
    classic = start <= 2019
    programming1 = ["CS 1301"] if early else ["CSE 1321", "CSE 1321L"]
    programming2 = ["CS 1302"] if early else ["CSE 1322", "CSE 1322L"]
    core_cs = (
        ["CS 3304", "CS 3501"]
        if early
        else ["CS 3305", "CS 3503"] + (["CS 3305L", "CS 3503L"] if classic else [])
    )
    electives = ["CS 4412", "SWE 3633", "SWE 3643", fourth]
    if not classic:
        electives.append("CS 4422")
    if branch != "general":
        electives = PATHS[branch]
        if year == "2026-2027" and branch == "ai":
            electives = [c.replace("CS ", "AI ") for c in electives]
    blocks = [
        ["ENGL 1101", "MATH 1113", *programming1, "POLS 1101", "ECON 1000"],
        ["ENGL 1102", "MATH 1190", *programming2, "HIST 2111"],
        ["MATH 2345", communication],
        ["MATH 2202", *core_cs, "BIOL 1107", "BIOL 1107L"],
        [
            "BIOL 1108",
            "BIOL 1108L",
            "CS 3502",
            "CS 4305" if early else "SWE 3313",
            "CS 3410",
            "TCOM 2010",
        ],
        ["HIST 1111", "ART 1107"],
        [
            "CS 4306",
            *(["CHEM 1211", "CHEM 1211L"] if classic else ["CS 3622"]),
            statistics,
            "MATH 3260",
            "CSE 3801",
        ],
        ["CS 4504", "CS 4308", "ENGL 2110", "GEOG 1101"],
        ["PSYC 1101", "ARCH 1000"],
        electives[:3],
        ["CS 4850", *electives[3:]],
    ]
    fours = {"CS 1301", "CS 1302", "CS 3304", "CS 3501", "MATH 1190", "MATH 2202"}
    twos = {"ECON 1000", "CSE 3801", "ARCH 1000"}
    rows = []
    for i, block in enumerate(blocks):
        term = ("Fall", "Spring", "Summer")[i % 3] + " " + str(start + (i + 2) // 3)
        for code in block:
            credits = 4 if code in fours else 2 if code in twos else 1 if code.endswith("L") else 3
            row = Attempt(
                id=code.replace(" ", ""), course=code, credits=credits, term=term, grade="B"
            )
            if code == "ARCH 1000" and term == "Summer 2026":
                row.credit_confirmed = True
                row.evidence = "Synthetic confirmation of two posted ARCH 1000 hours"
            rows.append(row)
    return AuditRequest(year=year, branch=branch, as_of=f"Spring {start + 4}", attempts=rows)
