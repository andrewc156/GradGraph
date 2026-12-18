"""Owl Express supplies semester controls, separate from permission and the degree edition."""

import hashlib
import json

import pytest

from packages.planner.enrollment import enrollment_check, rulebook
from packages.planner.records import Approval, Attempt
from packages.planner.semester import locator, term_for
from scripts.owl_evidence import (
    cases,
    inspect,
    missing_cases,
    reference_cases,
    reference_source,
    verify,
)


def html(course, formula, term="Spring Semester 2027"):
    return f"""
    <div class="staticheaders">{term}<br>Dec 18, 2026</div>
    <table>
    <tr><td class="nttitle">{course} - Example</td></tr>
    <tr><td>3.000 Credit hours<br>Levels: Undergraduate Semester
    <span>Prerequisites:</span>{formula}</td></tr></table>""".encode()


def mark(course, grade="C"):
    return f"Undergraduate Semester level <a>{course}</a> Minimum Grade of {grade}"


def cs3305():
    return f"""EXXX Y or (({mark("MATH 2345")} or {mark("CSE 2300")}) and
        (({mark("CSE 1322")} and {mark("CSE 1322L")}) or
        {mark("MTRE 2710", "B")} or {mark("CPE 3000", "B")}))"""


def test_all_six_graded_routes_are_visible_apart_from_the_unclassified_flag():
    entry = rulebook().courses["CS 3305"]
    assert verify(html(entry.code, cs3305()), entry, "Spring 2027") == (6, True)
    assert verify(html(entry.code, cs3305().removeprefix("EXXX Y or ")), entry, "Spring 2027") == (
        6,
        False,
    )


@pytest.mark.parametrize(
    "original,changed",
    [
        (b"Spring Semester", b"Fall Semester"),
        (b"Undergraduate Semester", b"Graduate Semester"),
        (b"3.000 Credit", b"4.000 Credit"),
        (b"3.000 Credit", b"1.000 TO 3.000 Credit"),
        (b"3.000 Credit", b"1.000 OR 3.000 Credit"),
        (b"3.000 Credit", b"-3.000 Credit"),
        (b"3.000 Credit", b"1.000 Credit hours<br>3.000 Credit"),
        (b"CS 3305 -", b"CS 3410 -"),
        (b"Prerequisites:", b"Restrictions: contact the department. Prerequisites:"),
        (b"EXXX Y", b"OTHER Y"),
        (b"and", b"or"),
        (b"CPE 3000", b"CPE 3001"),
        (b"Grade of B", b"Grade of C"),
        (b"Grade of C", b"Grade of B"),
        (b"CSE 1322L", b"CSE 1322"),
    ],
)
def test_changed_semester_grade_or_group_fails_closed(original, changed):
    raw = html("CS 3305", cs3305())
    assert original in raw
    with pytest.raises(ValueError):
        verify(raw.replace(original, changed, 1), rulebook().courses["CS 3305"], "Spring 2027")


@pytest.mark.parametrize(
    "term,grade",
    [
        ("Spring Semester 2026", "B"),
        ("Summer Semester 2026", "B"),
        ("Fall Semester 2026", "C"),
    ],
)
def test_boundary_uses_the_semester_named_on_the_page(term, grade):
    entry = rulebook().courses["CS 3503"]

    def page(floor):
        return html(entry.code, mark("CSE 1322", floor) + " and " + mark("CSE 1322L", floor), term)

    display = term.replace(" Semester ", " ")
    assert verify(page(grade), entry, display) == (1, False)
    with pytest.raises(ValueError, match="grade"):
        verify(page("B" if grade == "C" else "C"), entry, display)


def test_replay_requires_the_same_bytes_and_exact_source(tmp_path):
    entry = rulebook().courses["CS 3305"]
    file = tmp_path / "owl-202701-CS3305.html"
    file.write_bytes(html(entry.code, cs3305()))
    key, url = locator("202701", entry.code)
    details = {
        "retrieved_at": "2026-12-18T07:00:00+00:00",
        "url": url,
        "content_hash": hashlib.sha256(file.read_bytes()).hexdigest(),
    }

    def review(data):
        file.with_suffix(".meta").write_text(json.dumps(data))
        return inspect(tmp_path, "202701", entry)

    source, n = review(details)
    assert n == 6 and source.source_id == key and source.review_state == "partial"
    for fields in [
        {"url": url.replace("202701", "202601")},
        {"content_hash": "0" * 64},
        {"retrieved_at": "2026-12-18"},
    ]:
        with pytest.raises(ValueError):
            review(details | fields)


def test_each_control_has_an_individual_dated_source():
    book = rulebook()
    assert len(set(cases())) == 642
    for code, course in cases():
        key, url = locator(code, course)
        src = book.sources[key]
        assert src.url == url and src.effective_from == src.effective_until == term_for(code)
        assert src.retrieved_at and src.content_hash
        if course == "SWE 3313":
            assert src.review_state == "conflict" and "IT 1323L" in src.finding
        if course == "MATH 2345":
            assert src.review_state == "conflict" and "MATH 1112" in src.finding


@pytest.mark.parametrize(
    "term,semester",
    [
        ("Fall 2026", "202608"),
        ("Spring 2027", "202701"),
        ("Summer 2027", "202705"),
        ("Fall 2027", None),
        ("Spring 2026", None),
    ],
)
def test_course_drawer_cites_only_a_matching_semester(term, semester):
    proof = enrollment_check("CS 4504", term, [], [])
    sources = [s for s in proof.supplemental if s.source_id.startswith("owl.")]
    assert [s.source_id for s in sources] == ([locator(semester, "CS 4504")[0]] if semester else [])
    assert not proof.qualified
    if semester:
        assert (
            "(CS 3502 (C or better) before this course or enroll in both together)"
            in proof.condition
        )


def prior(code, grade="C", origin="KSU"):
    return Attempt(
        id=code.replace(" ", ""),
        course=code,
        term="Fall 2026",
        credits=1
        if code.endswith("L")
        else 4
        if code in {"MATH 1179", "MATH 1190", "MATH 1501", "MATH 2202"}
        else 3,
        grade=grade,
        origin=origin,
        accepted=True,
        credit_confirmed=True,
        evidence="Synthetic course posting",
    )


@pytest.mark.parametrize("route", [["IT 1324"], ["CSE 1302"], ["IT 1323", "IT 1323L"]])
def test_wider_software_engineering_routes_require_an_individual_ruling(route):
    attempts = [prior(c) for c in route]
    proof = enrollment_check("SWE 3313", "Spring 2027", attempts, [])
    assert not proof.qualified and any(
        "Owl Express" in note and "IT 1323L" in note for note in proof.notes
    )
    approval = Approval(
        kind="prerequisite",
        courses=route,
        substitutes_for=["CSE 1322", "CSE 1322L"],
        rule="SWE 3313",
        status="documented",
        evidence="Synthetic ruling for both components",
    )
    accepted = enrollment_check("SWE 3313", "Spring 2027", attempts, [approval])
    assert accepted.qualified and set(accepted.used) == set(route)
    assert not enrollment_check("CS 3410", "Spring 2027", attempts, [approval]).qualified


def test_one_half_of_an_unconfirmed_route_does_not_supply_the_rest():
    for rows in [[prior("IT 1323")], [prior("CSE 1302", "D")]]:
        evidence = enrollment_check("SWE 3313", "Spring 2027", rows, [])
        assert not evidence.qualified
        assert not any("IT 1323L" in note for note in evidence.notes)


def test_a_transfer_substitution_can_still_need_a_registration_bypass():
    code = "CS 3503"
    decision = Approval(
        kind="prerequisite",
        courses=["CSE 1302"],
        substitutes_for=["CSE 1322", "CSE 1322L"],
        rule=code,
        status="documented",
        evidence="Synthetic ruling",
    )
    for origin in ("KSU", "transfer"):
        proof = enrollment_check(code, "Fall 2028", [prior("CSE 1302", origin=origin)], [decision])
        assert proof.qualified
        assert any("transfer substitution" in note for note in proof.notes) == (
            origin == "transfer"
        )
        assert any(src.source_id == "ccse.bypass" for src in proof.supplemental) == (
            origin == "transfer"
        )
    regular = enrollment_check(
        code, "Fall 2028", [prior(r, origin="transfer") for r in ["CSE 1322", "CSE 1322L"]], []
    )
    assert regular.qualified and not any("bypass" in note for note in regular.notes)


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027", "Fall 2027"])
def test_discrete_math_keeps_a_conflicting_semester_route_scoped_to_registration(term):
    trig = prior("MATH 1112").model_copy(update={"term": "Spring 2026"})
    proof = enrollment_check("MATH 2345", term, [trig], [])
    assert not proof.qualified and any(
        "Owl Express" in note and "MATH 1112" in note for note in proof.notes
    )
    semester = [s for s in proof.supplemental if s.source_id.startswith("owl.")]
    assert len(semester) == int(term != "Fall 2027")
    clearance = Approval(
        kind="prerequisite",
        courses=["MATH 1112"],
        substitutes_for=["MATH 1113"],
        rule="MATH 2345",
        status="documented",
        evidence="Synthetic department confirmation for discrete math",
    )
    approved = enrollment_check("MATH 2345", term, [trig], [clearance])
    assert approved.qualified and approved.used == [trig.course]
    assert not any("Owl Express" in note for note in approved.notes)
    programming = [
        prior(code).model_copy(update={"term": "Spring 2026"}) for code in ("CSE 1321", "CSE 1321L")
    ]
    lab = prior("CSE 1322L").model_copy(update={"term": term})
    remaining = enrollment_check("CSE 1322", term, [trig, *programming, lab], [clearance])
    assert not remaining.qualified and any("MATH 1113" in reason for reason in remaining.unmet)


def test_only_a_qualifying_additional_route_needs_a_discrete_math_ruling():
    from packages.planner.enrollment import registration_questions

    trig = prior("MATH 1112")

    def questions(*rows):
        return registration_questions(list(rows), [], ["Spring 2027"], targets={"MATH 2345"})

    assert questions(trig)
    assert not questions(prior("MATH 1112", "D"))
    for code in ("MATH 1113", "MATH 1179", "MATH 1190", "MATH 2345"):
        assert not questions(trig, prior(code))
    assert questions(trig, prior("MATH 2202"))
    partial = prior("MATH 1179").model_copy(update={"credits": 3})
    assert questions(trig, partial)
    assert not enrollment_check("MATH 2345", "Spring 2027", [partial], []).qualified
    proof = enrollment_check("MATH 2345", "Spring 2027", [trig, prior("MATH 1113")], [])
    assert proof.qualified and not any("MATH 1112" in note for note in proof.notes)


def test_old_trigonometry_credit_is_a_lead_for_review_only():
    lecture = [prior(c) for c in ("CSE 1321", "CSE 1321L", "CSE 1322L", "MATH 1112")]
    current = enrollment_check("CSE 1322", "Spring 2027", lecture, [])
    assert not current.qualified
    assert any("MATH 1112" in note for note in current.notes)
    assert any(src.source_id == "ccse.bypass" for src in current.supplemental)
    met = enrollment_check("CSE 1322", "Spring 2027", lecture + [prior("MATH 1113")], [])
    assert met.qualified and not any("bypass" in note for note in met.notes)


def test_the_degree_audit_can_alert_a_student_even_when_there_is_no_plan():
    from packages.planner.audit import AuditRequest, audit

    rows = [prior("IT 1324"), prior("MATH 1112")]
    record = AuditRequest(year="2026-2027", attempts=rows, as_of="Fall 2026")
    posted = audit(record).posted
    assert any("Owl Express" in note for note in posted.review)
    assert any("MATH 1112" in note for note in posted.review)
    assert all(p.state != "met" for p in posted.progress if p.rule.courses == ["SWE 3313"])


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("4.000", [4]),
        ("1.000 TO 3.000", [1, 2, 3]),
        ("1.000 OR 3.000", [1, 3]),
        ("0.000 OR 3.000 OR 6.000", [0, 3, 6]),
        ("1.000 TO 3.000 OR 6.000", [1, 2, 3, 6]),
    ],
)
def test_credit_choices_use_the_complete_field_even_across_inline_elements(label, expected):
    from scripts.owl_evidence import course_detail

    raw = html("CS 4400", "").replace(
        b"3.000 Credit", label.replace(" ", "<b> </b>").encode() + b" Credit"
    )
    assert course_detail(raw, "CS 4400", "Spring 2027")[:2] == ("Example", expected)


@pytest.mark.parametrize(
    "label",
    [
        "1.500",
        "-2.000",
        "1.000 TO 2.000 TO 3.000",
        "4.000 TO 1.000",
        "1.000 OR 1.000",
        "1.000 TO 3.000 OR 3.000",
        "3",
        "3.00",
        "120.000",
        "1.000 / 3.000",
        "1.000 TO <em>3.000</em> extra",
        "Lecture attendance 3.000",
    ],
)
def test_ambiguous_credit_lines_do_not_corroborate_an_award(label):
    from scripts.owl_evidence import course_detail

    raw = html("CS 4400", "").replace(b"3.000 Credit", label.encode() + b" Credit")
    with pytest.raises(ValueError):
        course_detail(raw, "CS 4400", "Spring 2027")


def test_a_confirmed_route_removes_only_the_resolved_question_in_its_terms():
    from packages.planner.audit import AuditRequest, audit
    from packages.planner.enrollment import registration_questions

    trig = prior("MATH 1112")
    clearance = Approval(
        kind="prerequisite",
        courses=[trig.course],
        substitutes_for=["MATH 1113"],
        rule="MATH 2345",
        status="documented",
        evidence="Synthetic department approval",
        start="Spring 2027",
        until="Spring 2027",
    )
    req = AuditRequest(year="2026-2027", attempts=[trig], approvals=[clearance], as_of="Fall 2026")
    questions = audit(req).posted.review
    assert not any("MATH 2345" in q for q in questions)
    assert any("CSE 1322" in q for q in questions)
    both_terms = registration_questions([trig], [clearance], ["Spring 2027", "Summer 2027"])
    assert any("MATH 2345" in q for q in both_terms)
    programming = clearance.model_copy(update={"rule": "CSE 1322"})
    assert not registration_questions([trig], [programming, clearance], ["Spring 2027"])
    evidence = enrollment_check("CSE 1322", "Spring 2027", [trig], [programming])
    assert not evidence.qualified and not any("MATH 1112" in note for note in evidence.notes)
    lab = enrollment_check("CSE 1322L", "Spring 2027", [trig], [])
    assert not any("MATH 1112" in note for note in lab.notes)
    req.approvals[0].status = "pending"
    assert any("MATH 2345" in q for q in audit(req).posted.review)


def test_cryptography_control_refuses_a_missing_or_changed_campus_restriction():
    entry = rulebook().courses["CS 3626"]
    formula = f"({mark('CSE 2300')} or {mark('MATH 2345')}) and {mark('CS 3305')}"
    missing = html(entry.code, formula)
    restriction = (
        b"Restrictions: May not be enrolled in one of the following Campuses: Online Learner "
    )
    source = missing.replace(b"<span>Prerequisites:", restriction + b"<span>Prerequisites:")
    assert verify(source, entry, "Spring 2027") == (2, False)
    for damaged in [
        missing,
        source.replace(b"May not", b"Must"),
        source.replace(b"Online Learner", b"Marietta"),
        source.replace(b"Restrictions:", restriction + b"Restrictions:"),
    ]:
        with pytest.raises(ValueError):
            verify(damaged, entry, "Spring 2027")


@pytest.mark.parametrize("target", ["AI 4267", "AI 4732", "AI 4742"])
@pytest.mark.parametrize("term", ["Spring 2027", "Summer 2027", "Fall 2031"])
def test_an_owl_express_alternative_for_ai_is_not_an_automatic_prefix_change(target, term):
    rows = [prior("CS 3642")]
    review = enrollment_check(target, term, rows, [])
    assert not review.qualified
    assert any("CS 3642" in n and target in n and "degree" in n for n in review.notes)
    if term != "Fall 2031":
        assert any(
            s.review_state == "conflict" and "CS 3642" in s.finding for s in review.supplemental
        )
    decision = Approval(
        kind="prerequisite",
        rule=target,
        courses=["CS 3642"],
        substitutes_for=["AI 3642"],
        status="documented",
        evidence="Synthetic registration ruling",
    )
    admitted = enrollment_check(target, term, rows, [decision])
    assert admitted.qualified and admitted.used == ["CS 3642"]
    assert not any("Owl Express" in note for note in admitted.notes)
    other = "AI 4267" if target != "AI 4267" else "AI 4732"
    assert not enrollment_check(other, term, rows, [decision]).qualified
    assert not any(
        "Owl Express" in note
        for note in enrollment_check(target, term, [prior("CS 3642", "D")], []).notes
    )


def test_ai_concentration_separates_three_registration_questions_from_the_degree():
    from packages.planner.audit import AuditRequest, audit

    req = AuditRequest(attempts=[prior("CS 3642")], branch="ai", as_of="Fall 2026")
    view = audit(req).posted

    def questions(a):
        return {
            key
            for key in ["AI 4267", "AI 4732", "AI 4742", "AI 4277"]
            if any(key in q and "Owl Express" in q for q in a.review)
        }

    assert questions(view) == {"AI 4267", "AI 4732", "AI 4742"}
    req.approvals = [
        Approval(
            kind="prerequisite",
            rule="AI 4267",
            courses=["CS 3642"],
            substitutes_for=["AI 3642"],
            status="documented",
            evidence="Synthetic registration ruling",
        )
    ]
    updated = audit(req).posted
    assert questions(updated) == {"AI 4732", "AI 4742"}
    ai = next(p for p in updated.progress if p.rule.courses == ["AI 3642"])
    assert ai.state == "review" and ai.applied == 0
    req.branch = "general"
    assert not questions(audit(req).posted)


def test_deep_learning_has_two_whole_pairs_with_no_unconfirmed_cross_product():
    entry = rulebook().courses["AI 4277"]
    left = mark("CS 3642") + " and " + mark("CS 4267")
    right = mark("AI 3642") + " and " + mark("AI 4267")
    term = "Spring 2027"
    assert verify(html(entry.code, f"({left}) or ({right})"), entry, term) == (2, False)
    mixed = f"({mark('CS 3642')} or {mark('AI 3642')}) and ({mark('CS 4267')} or {mark('AI 4267')})"
    with pytest.raises(ValueError, match="group"):
        verify(html(entry.code, mixed), entry, term)
    for a, b, warn in [
        ("CS 3642", "CS 4267", True),
        ("CS 3642", "AI 4267", False),
        ("AI 3642", "CS 4267", False),
    ]:
        result = enrollment_check(entry.code, term, [prior(a), prior(b)], [])
        assert not result.qualified
        assert any("Owl Express" in q for q in result.notes) == warn
    assert enrollment_check(
        entry.code, term, [prior("AI 3642"), prior("AI 4267").model_copy(update={"term": term})], []
    ).qualified


def test_research_still_requires_clearance_and_distinguishes_old_cs_from_new_ai():
    decision = Approval(
        kind="permission",
        courses=["CS 4492"],
        status="documented",
        evidence="Synthetic research permission",
    )
    term = "Spring 2027"

    def check(c, approvals):
        return enrollment_check("CS 4492", term, [prior(c)], approvals)

    for course in ("AI 4267", "AI 4732"):
        assert not check(course, []).qualified
        result = check(course, [decision])
        assert result.qualified and any("Owl Express" in n and "CS 4242" in n for n in result.notes)
    for course in ("CS 4267", "CS 4732", "CS 4242"):
        result = check(course, [decision])
        assert not result.qualified and any(
            "Owl Express" in n and course in n for n in result.notes
        )
    common = check("CS 4412", [decision])
    assert common.qualified and not any("Owl Express" in n for n in common.notes)
    alternative = Approval(
        kind="prerequisite",
        rule="CS 4492",
        courses=["CS 4267"],
        substitutes_for=["AI 4267"],
        status="documented",
        evidence="Synthetic research prerequisite decision",
    )
    pending = check("CS 4267", [alternative])
    assert not pending.qualified and pending.used == ["CS 4267"]
    assert "permission" in " ".join(pending.unmet).lower()
    accepted = check("CS 4267", [alternative, decision])
    assert accepted.qualified and accepted.clearances == [2]
    for proof in (pending, accepted):
        assert not any("Owl Express" in note for note in proof.notes)


def test_topic_course_cannot_be_entered_with_the_old_semester_codes_alone():
    entry = rulebook().courses["CS 4491"]
    result = enrollment_check(entry.code, "Spring 2027", [prior("CS 2301")], [], topic="Synthetic")
    assert not result.qualified
    assert any("Owl Express" in n and "topic" in n for n in result.notes)


def test_registration_conflicts_need_distinct_nonempty_groups_and_a_review_question():
    from packages.planner.enrollment import SemesterRoutes

    for alternatives, omitted in [
        ([[]], []),
        ([["CS 4267", "CS 4267"]], []),
        ([["CS 3642", "CS 4267"], ["CS 4267", "CS 3642"]], []),
        ([["CS 4267"]], [["CS 4267"]]),
    ]:
        with pytest.raises(ValueError):
            SemesterRoutes(additional=alternatives, omitted=omitted, question="Review this route.")


@pytest.mark.parametrize(
    ("course", "label"),
    [
        ("CS 2290", "1.000 TO 3.000"),
        ("CS 4400", "1.000 TO 3.000"),
        ("CS 4493", "1.000"),
    ],
)
def test_no_grade_list_keeps_permission_and_exact_credit_choices(course, label):
    entry = rulebook().courses[course]
    raw = html(course, "").replace(b"3.000 Credit", label.encode() + b" Credit")
    assert verify(raw, entry, "Spring 2027") == (0, False)
    assert verify(raw.replace(b"Prerequisites:", b""), entry, "Spring 2027") == (0, False)
    assert not enrollment_check(course, "Spring 2027", [], []).qualified
    for damaged in (
        raw.replace(label.encode(), b"2.000 OR 3.000"),
        raw.replace(b"Prerequisites:", b"Prerequisites: contact instructor"),
        raw.replace(b"Prerequisites:", b"Restrictions: campus"),
    ):
        with pytest.raises(ValueError):
            verify(damaged, entry, "Spring 2027")


def test_an_internship_still_needs_senior_classification_and_ccse_permission():
    entry = rulebook().courses["CSE 4983"]
    raw = html(entry.code, "").replace(
        b"Prerequisites:",
        b"Restrictions: Must be enrolled in one of the following Classifications: Senior Prerequisites:",
    )
    assert verify(raw, entry, "Spring 2027") == (0, False)
    for changed in (b"Junior", b"", b"Senior or Junior"):
        with pytest.raises(ValueError, match="senior"):
            verify(raw.replace(b"Senior", changed), entry, "Spring 2027")
    with pytest.raises(ValueError, match="senior"):
        verify(html(entry.code, ""), entry, "Spring 2027")


def test_engineering_standing_cannot_be_dropped_or_added_as_an_alternative():
    entry = rulebook().courses["CPE 3000"]
    formula = " and ".join(
        [mark(code) for code in ("MATH 1190", "CPE 2200", "CSE 1321", "CSE 1321L")]
        + ["Engineering Standing Y"]
    )
    raw = html(entry.code, formula).replace(b"3.000 Credit", b"4.000 Credit")
    assert verify(raw, entry, "Spring 2027") == (1, False)
    for changed in (b"", b" or Engineering Standing Y", b" and Engineering Standing N"):
        with pytest.raises(ValueError):
            verify(raw.replace(b" and Engineering Standing Y", changed), entry, "Spring 2027")


def test_mechatronics_placement_alternative_preserves_course_groups_and_thresholds():
    entry = rulebook().courses["MTRE 2710"]
    options = [mark(c) for c in ("MATH 1111", "MATH 1113", "MATH 1190", "MATH 2202")]
    options.append(
        "( High School GPA 2.8 and ( ACT Math 23 or MATH SECTION SCORE 570) or Math ALEKS Score for MathPrq 61)"
    )
    formula = f"{mark('CSE 1321')} and {mark('CSE 1321L')} and ({' or '.join(options)})"
    raw = html(entry.code, formula).replace(b"3.000 Credit", b"2.000 Credit")
    assert verify(raw, entry, "Spring 2027") == (5, False)
    for original, changed in ((b"2.8", b"2.5"), (b"570", b"600"), (b"61", b"65"), (b"and", b"or")):
        with pytest.raises(ValueError):
            verify(raw.replace(original, changed, 1), entry, "Spring 2027")


def test_topic_credit_value_conflict_remains_visible_on_a_permitted_request():
    decision = Approval(
        kind="permission",
        status="documented",
        courses=["CS 2290"],
        topic="Synthetic topic",
        evidence="Synthetic permission",
    )
    result = enrollment_check("CS 2290", "Spring 2027", [], [decision], topic=decision.topic)
    assert result.qualified
    semester = next(s for s in result.supplemental if s.source_id == "owl.202701.CS2290")
    assert semester.review_state == "conflict"
    assert semester.finding in result.notes and "1–3" in semester.finding
    entry = rulebook().courses["CS 2290"]
    assert entry.credits == 3 and not entry.variable


def test_discrete_structures_mixed_and_or_preserves_the_exact_order_in_owl_express():
    entry = rulebook().courses["CSE 2300"]
    formula = (
        f"({mark('CSE 1321', 'B')} and {mark('CSE 1321L', 'B')}) or {mark('CSE 1311')} or "
        f"{mark('CSE 1301')} and ({mark('MATH 1113')} or ({mark('MATH 1190')} or {mark('MATH 1179')}) )"
    )
    page = html(entry.code, formula)
    assert verify(page, entry, "Spring 2027") == (0, False)
    for changed in (
        formula.replace("Grade of B", "Grade of C", 1),
        formula.replace("CSE 1311", "CSE 1322"),
        "(" + formula.replace(" and (", ") and ("),
        formula.replace(" or ", " and ", 1),
    ):
        with pytest.raises(ValueError, match="grouping"):
            verify(html(entry.code, changed), entry, "Spring 2027")


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027"])
@pytest.mark.parametrize("old", ["CSE 1301", "CSE 1311"])
def test_discrete_structures_does_not_infer_a_math_or_programming_waiver(term, old):
    def row(code, grade="C"):
        a = prior(code, grade)
        return a.model_copy(
            update={
                "term": "Fall 2017",
                "credits": 4 if code == old else a.credits,
                "credit_confirmed": False,
            }
        )

    def check(*attempts):
        return enrollment_check("CSE 2300", term, list(attempts), [])

    math = row("MATH 1113")
    lecture = row("CSE 1321", "B").model_copy(update={"term": "Fall 2024"})
    lab = row("CSE 1321L", "B").model_copy(update={"term": "Fall 2024"})
    proof = check(row(old), math)
    assert not proof.qualified
    assert any("scope of the math" in q and old in q for q in proof.notes)
    assert any(
        s.review_state == "conflict" and s.effective_from == term and old in s.finding
        for s in proof.supplemental
    )
    assert not check(lecture, lab).qualified
    assert not check(lecture.model_copy(update={"grade": "C"}), lab, math).qualified
    assert not check(lecture, lab.model_copy(update={"grade": "C"}), math).qualified
    full = check(lecture, lab, math, row(old))
    assert full.qualified
    assert not any("scope of the math" in q for q in full.notes)


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027"])
@pytest.mark.parametrize(
    ("target", "listed", "older"),
    [
        ("SWE 3683", "CS 3305", "CS 3304"),
        ("SWE 4633", "CS 3305", "CS 3304"),
        ("IT 4323", "CS 3503", "CS 3501"),
    ],
)
def test_registration_mismatch_applies_to_the_selected_prerequisite_only(
    term, target, listed, older
):
    from packages.planner.enrollment import registration_questions

    entry = rulebook().courses[target]
    question = entry.semester_routes.question
    current = prior(listed).model_copy(update={"term": "Fall 2024", "credit_confirmed": False})
    earlier = prior(older).model_copy(
        update={"term": "Fall 2017", "credits": 4, "credit_confirmed": False}
    )
    actual = enrollment_check(target, term, [current], [])
    assert actual.qualified and question in actual.notes
    assert any(
        s.effective_from == term and s.review_state == "conflict" and older in s.finding
        for s in actual.supplemental
    )
    proposed = enrollment_check(target, term, [earlier], [])
    assert not proposed.qualified and question in proposed.notes
    for row in (current, earlier):
        assert registration_questions([row], [], [term], targets={target}) == [question]

    ruling = Approval(
        kind="prerequisite",
        rule=target,
        courses=[older],
        substitutes_for=[listed],
        status="documented",
        evidence="Synthetic decision for this course",
    )
    allowed = enrollment_check(target, term, [earlier], [ruling])
    assert allowed.qualified and question not in allowed.notes
    assert allowed.used == [older] and allowed.matches[0].approval == 1
    assert not registration_questions([earlier], [ruling], [term], targets={target})
    assert not enrollment_check(
        target, term, [earlier.model_copy(update={"grade": "D"})], [ruling]
    ).qualified
    if target == "IT 4323":
        other = prior("IT 3123").model_copy(update={"term": "Fall 2024"})
        proof = enrollment_check(target, term, [other, current], [])
        assert proof.qualified and proof.used == ["IT 3123"] and question not in proof.notes
    else:
        other = "SWE 3683" if target == "SWE 4633" else "SWE 4633"
        assert not enrollment_check(other, term, [earlier], [ruling]).qualified


def test_blank_grade_list_must_agree_with_the_catalog_and_any_restrictions():
    entry = rulebook().courses["IT 1113"]
    blank = html(entry.code, "").replace(b"<span>Prerequisites:</span>", b"")
    assert verify(blank, entry, "Spring 2027") == (0, False)
    for variant in [
        html(entry.code, mark("CS 1301")),
        blank.replace(b"Levels:", b"Restrictions: approval required. Levels:"),
        blank.replace(b"Levels:", b"Corequisites: IT 1114. Levels:"),
    ]:
        with pytest.raises(ValueError):
            verify(variant, entry, "Spring 2027")
    other = rulebook().courses["IT 4323"]
    with pytest.raises(ValueError, match="eligibility"):
        verify(html(other.code, ""), other, "Spring 2027")


@pytest.mark.parametrize("intro", ["CPE 1000", "CPE 1001L", "EE 1000"])
def test_an_engineering_alternative_does_not_remove_the_digital_logic_requirement(intro):
    course = "CPE 2200"
    first = prior(intro)
    logic = prior("EE 2501").model_copy(update={"credits": 4})
    unconfirmed = enrollment_check(course, "Spring 2027", [first, logic], [])
    assert not unconfirmed.qualified
    assert any(
        "Owl Express" in n and "EE 2501 is still required" in n and intro in n
        for n in unconfirmed.notes
    )
    decision = Approval(
        kind="prerequisite",
        courses=[intro],
        substitutes_for=["ENGR 1000"],
        rule=course,
        status="documented",
        evidence="Synthetic engineering decision",
    )
    for rows in (
        [first],
        [first, logic.model_copy(update={"grade": "D"})],
        [prior(intro, "D"), logic],
    ):
        assert not enrollment_check(course, "Spring 2027", rows, [decision]).qualified
    resolved = enrollment_check(course, "Spring 2027", [first, logic], [decision])
    assert resolved.qualified and set(resolved.used) == {intro, "EE 2501"}
    assert not any("EE 2501 is still required" in n for n in resolved.notes)
    catalog = enrollment_check(
        course, "Spring 2027", [prior("ENGR 1000").model_copy(update={"credits": 1}), logic], []
    )
    assert catalog.qualified and not any("Owl Express" in n for n in catalog.notes)


def test_engineering_grade_group_is_conjunctive_for_every_route():
    entry = rulebook().courses["CPE 2200"]
    intro = " or ".join(mark(c) for c in ("CPE 1000", "CPE 1001L", "EE 1000", "ENGR 1000"))
    both = f"({intro}) and {mark('EE 2501')}"
    assert verify(html(entry.code, both), entry, "Spring 2027") == (4, False)
    for wrong in [
        both.replace(" and ", " or "),
        both.replace("CPE 1001L", "CPE 1001"),
        both.replace("(", "").replace(")", ""),
        both.replace("of C", "of B", 1),
    ]:
        with pytest.raises(ValueError):
            verify(html(entry.code, wrong), entry, "Spring 2027")


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "Corequisites: ECET 2111L",
        "Corequisites: ECET 2300L and ECET 2111L",
        "Corequisites: ECET 2300L Corequisites: ECET 2300L",
    ],
)
def test_semester_corequisite_must_be_exact_and_separate_from_the_grade_groups(bad):
    entry = rulebook().courses["ECET 2300"]
    raw = html(entry.code, mark("ECET 2111") + " and " + mark("MATH 2202"))

    def page(label):
        return raw.replace(b"<span>", label.encode() + b" <span>")

    assert verify(page("Corequisites: ECET 2300L"), entry, "Spring 2027") == (1, False)
    with pytest.raises(ValueError, match="semester corequisite|eligibility restrictions"):
        verify(page(bad), entry, "Spring 2027")


@pytest.mark.parametrize(
    "original,changed",
    [
        ("High School GPA 2.8", "High School GPA 2.7"),
        ("and ( ACT", "or ( ACT"),
        ("ACT Math 23", "ACT Math 22"),
        ("23 or MATH", "23 and MATH"),
        ("SCORE 570", "SCORE 560"),
        ("or Math ALEKS", "and Math ALEKS"),
        ("MathPrq 61", "MathPrq 60"),
        ("Grade of C", "Grade of B"),
        ("C) or (", "C) and ("),
    ],
)
def test_semester_placement_rechecks_both_routes_and_the_course_floor(original, changed):
    formula = (
        f"EXXX Y or ( ( ({mark('MATH 1111')}) or "
        "( ( High School GPA 2.8) and ( ACT Math 23 or MATH SECTION SCORE 570) ) or "
        "Math ALEKS Score for MathPrq 61 ) )"
    )
    entry = rulebook().courses["MATH 1113"]
    assert verify(html(entry.code, formula), entry, "Spring 2027") == (1, True)
    assert original in formula
    with pytest.raises(ValueError):
        verify(html(entry.code, formula.replace(original, changed, 1)), entry, "Spring 2027")


def test_calculus_groups_the_aleks_expression_without_a_bypass():
    formula = (
        f"{mark('MATH 1113')} or ( ( High School GPA 3.20) and ( ACT Math 26 or MATH SECTION SCORE 620) ) "
        "or ( Math ALEKS Score for MathPrq 76)"
    )
    entry = rulebook().courses["MATH 1179"]
    raw = html(entry.code, formula).replace(b"3.000 Credit", b"4.000 Credit")
    assert verify(raw, entry, "Spring 2027") == (1, False)
    with pytest.raises(ValueError):
        verify(raw.replace(b"MathPrq 76", b"MathPrq 61"), entry, "Spring 2027")


def test_blank_lookups_remain_distinct_from_verified_courses_and_future_terms():
    missing = set(missing_cases())
    assert missing.isdisjoint(cases())
    assert {code for code, course in missing if course == "CS 3642"} == {
        "202608",
        "202701",
        "202705",
    }
    for code, course in missing:
        key, url = locator(code, course)
        term = term_for(code)
        evidence = enrollment_check(course, term, [], [])
        entry = next(s for s in evidence.supplemental if s.source_id == key)
        assert entry.url == url and entry.review_state == "unavailable"
        assert entry.retrieved_at and entry.content_hash
        assert entry.effective_from == entry.effective_until == term
        assert entry.finding in evidence.notes and term in entry.finding
        assert evidence.coverage != "current"
    future = enrollment_check("CS 3642", "Fall 2027", [], [])
    assert not any(s.review_state == "unavailable" for s in future.supplemental)


def test_new_entry_or_site_error_cannot_pass_as_an_absent_registration_record(tmp_path):
    code, course = "202701", "CS 3642"
    key, url = locator(code, course)
    file = tmp_path / "owl-202701-CS3642.html"
    entry = rulebook().courses[course]
    page = """<html><head><title>Detailed Course Information</title></head>
    <body><div class="staticheaders">Spring Semester 2027<br>Dec 18, 2026</div>
    <div class="pagebodydiv">No course to display</div></body></html>"""

    def lookup(raw):
        file.write_text(raw)
        file.with_suffix(".meta").write_text(
            json.dumps(
                {
                    "retrieved_at": "2026-12-18T07:00:00+00:00",
                    "url": url,
                    "content_hash": hashlib.sha256(file.read_bytes()).hexdigest(),
                }
            )
        )
        return inspect(tmp_path, code, entry)

    source, count = lookup(page)
    assert not count and source.review_state == "unavailable" and source.source_id == key
    for bad in (
        page.replace("Spring Semester", "Summer Semester"),
        page.replace("No course to display", "Request failed"),
        page.replace("</body>", '<div class="nttitle">CS 3642</div></body>'),
        page.replace("</body>", "3.000 Credit hours</body>"),
        page.replace("Detailed Course Information", "Error"),
    ):
        with pytest.raises(ValueError, match="Review the registration listing"):
            lookup(bad)


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027"])
def test_archived_number_in_a_current_listing_does_not_restore_a_catalog_rule(term):
    entry = rulebook().courses["CS 4242"]
    earlier = Attempt(id="old", course="CS 3304", credits=4, term="Fall 2018", grade="A")
    proof = enrollment_check(entry.code, term, [earlier], [])
    assert proof.qualified is None and proof.coverage == "unconfirmed"
    assert not proof.matches and proof.source.edition == "2019-2020"
    (source,) = [s for s in proof.supplemental if s.source_id.startswith("owl.")]
    assert source.review_state == "conflict" and source.finding in proof.notes
    assert term in source.finding and all(
        c in source.finding for c in ("CS 3304", "CS 3305L", "EXXX")
    )
    assert not enrollment_check(entry.code, "Fall 2027", [earlier], []).supplemental


def test_legacy_data_structures_conditions_must_include_both_components():
    entry = rulebook().courses["CS 4242"]
    words = f"EXXX Y or (({mark('CS 3305')} and {mark('CS 3305L')}) or {mark('CS 3304')})"
    raw = html(entry.code, words).replace(b"Example", entry.title.encode())
    assert verify(raw, entry, "Spring 2027") == (2, True)
    for changed in (
        raw.replace(b" and ", b" or "),
        raw.replace(b"CS 3305L", b"CS 3305"),
        raw.replace(b"Grade of C", b"Grade of B"),
        raw.replace(entry.title.encode(), b"Another course"),
        raw.replace(b"EXXX Y or ", b""),
    ):
        with pytest.raises(ValueError):
            verify(changed, entry, "Spring 2027")


@pytest.mark.parametrize(
    "language",
    [
        "ARAB",
        "ASL",
        "CHIN",
        "FREN",
        "GRMN",
        "HEBR",
        "ITAL",
        "JAPN",
        "KOR",
        "LATN",
        "PORT",
        "RUSS",
        "SPAN",
        "WLC",
    ],
)
def test_second_language_course_accepts_prior_credit_or_a_separate_confirmed_placement(language):
    first, second = language + " 1001", language + " 1002"
    term = "Spring 2027"
    proof = enrollment_check(second, term, [prior(first)], [])
    assert proof.qualified and proof.used == [first]
    assert not enrollment_check(second, term, [prior(first, "D")], []).qualified
    assert not enrollment_check(
        second, term, [prior(first).model_copy(update={"term": term})], []
    ).qualified
    clearance = Approval(
        kind="permission", courses=[second], evidence="Synthetic placement", start=term, until=term
    )
    assert not enrollment_check(second, term, [], [clearance]).qualified
    clearance.status = "documented"
    placed = enrollment_check(second, term, [], [clearance])
    assert placed.qualified and placed.clearances == [1] and not placed.matches
    assert not enrollment_check(second, "Summer 2027", [], [clearance]).qualified


@pytest.mark.parametrize("language", ["ASL", "ARAB"])
def test_language_listing_checks_the_course_without_erasing_placement(language):
    code = language + " 1002"
    entry = rulebook().courses[code]
    assert verify(html(code, mark(language + " 1001")), entry, "Spring 2027") == (1, False)
    result = enrollment_check(code, "Spring 2027", [], [])
    assert not result.qualified
    assert any(
        s.review_state == "partial" and "placement" in s.finding for s in result.supplemental
    )
    for changed in (
        mark(language + " 1001", "B"),
        mark("SPAN 1001"),
        "",
        mark(language + " 1001") + " or EXXX Y",
    ):
        with pytest.raises(ValueError):
            verify(html(code, changed), entry, "Spring 2027")
    old = entry.model_copy(deep=True)
    old.rule = old.rule.children[0]
    with pytest.raises(ValueError, match="placement"):
        verify(html(code, mark(language + " 1001")), old, "Spring 2027")


def test_same_2332_title_has_two_different_prerequisite_lists_in_owl_express():
    for code in ("202608", "202701", "202705"):
        term = term_for(code)
        past = prior("MATH 1179").model_copy(update={"term": "Summer 2026"})
        current = enrollment_check("STAT 2332", term, [past], [])
        assert current.qualified and current.used == ["MATH 1179"]
        old = enrollment_check("MATH 2332", term, [past], [])
        assert old.qualified is None and old.coverage == "unconfirmed"
        support = next(s for s in old.supplemental if s.source_id == locator(code, "MATH 2332")[0])
        assert support.review_state == "conflict" and support.finding in old.notes
        assert "MATH 1190" in support.finding and "STAT 2332" in support.finding
    entry = rulebook().courses["MATH 2332"]
    actual = html(entry.code, f"EXXX Y or ({mark('MATH 1190')})").replace(
        b"Example", entry.title.encode()
    )
    assert verify(actual, entry, "Spring 2027") == (1, True)
    with pytest.raises(ValueError, match="MATH 2332"):
        verify(actual.replace(b"1190", b"1179"), entry, "Spring 2027")


def test_alternate_survey_lab_prompt_handles_a_concurrent_lecture_without_waiving_the_prior_lab():
    course, term = "CHEM 1152L", "Spring 2027"
    review = rulebook().courses[course].semester_routes.question
    prior_lab = prior("CHEM 1211L")
    lecture = prior("CHEM 1152").model_copy(update={"term": term})
    approval = Approval(
        kind="prerequisite",
        courses=[prior_lab.course],
        substitutes_for=["CHEM 1151L"],
        rule=course,
        status="documented",
        evidence="Synthetic lab decision",
    )
    for concurrent in (lecture, prior("CHEM 1152")):
        rows = [prior_lab, concurrent]
        unresolved = enrollment_check(course, term, rows, [])
        assert not unresolved.qualified and review in unresolved.notes
        resolved = enrollment_check(course, term, rows, [approval])
        assert resolved.qualified and review not in resolved.notes
        assert set(resolved.used) == {"CHEM 1211L", "CHEM 1152"}
    for row in [prior("CHEM 1211L", "D"), prior_lab.model_copy(update={"term": term})]:
        unresolved = enrollment_check(course, term, [row, lecture], [])
        assert not unresolved.qualified and review not in unresolved.notes
        assert not enrollment_check(course, term, [row, lecture], [approval]).qualified
    assert not enrollment_check(course, term, [prior_lab], [approval]).qualified


def test_confirming_a_combined_chemistry_course_leaves_the_math_gate_in_place():
    course, term = "CHEM 1212", "Spring 2027"
    old = prior("CHEM 1211K").model_copy(update={"credits": 4})
    math = prior("MATH 1113")
    check = rulebook().courses[course].semester_routes.question
    current = enrollment_check(course, term, [old, math], [])
    assert not current.qualified and check in current.notes
    approval = Approval(
        kind="prerequisite",
        courses=[old.course],
        substitutes_for=["CHEM 1211"],
        rule=course,
        status="documented",
        evidence="Synthetic combined course decision",
    )
    assert not enrollment_check(course, term, [old], [approval]).qualified
    assert not enrollment_check(
        course, term, [old, math.model_copy(update={"term": term})], [approval]
    ).qualified
    ok = enrollment_check(course, term, [old, math], [approval])
    assert ok.qualified and set(ok.used) == {"MATH 1113", "CHEM 1211K"} and check not in ok.notes
    placement = Approval(
        kind="permission",
        courses=[course],
        status="documented",
        evidence="Synthetic chemistry placement",
    )
    assert not enrollment_check(course, term, [old], [placement]).qualified
    assert enrollment_check(course, term, [old], [approval, placement]).qualified


def test_combined_chemistry_cannot_bypass_math_or_alter_placement_grouping():
    entry = rulebook().courses["CHEM 1212"]
    gates = "( High School GPA 2.8 and ( ACT Math 23 or MATH SECTION SCORE 570 or Math ALEKS Score for MathPrq 61) )"
    math = " or ".join(mark("MATH " + n) for n in ["1111", "1113", "1179", "1190", "2202"])
    chemistry = f"{mark('CHEM 1211')} or {mark('CHEM 1211K')}"
    raw = html(entry.code, f"({chemistry}) and ({math} or {gates})")
    assert verify(raw, entry, "Spring 2027") == (10, False)
    for bad in (
        html(entry.code, f"{mark('CHEM 1211K')} or ({mark('CHEM 1211')} and ({math} or {gates}))"),
        raw.replace(b"61)", b"60)"),
        raw.replace(b"2.8 and", b"2.8 or"),
        raw.replace(b"570 or", b"570) or").replace(b"61) )", b"61)"),
        raw.replace(b"1211K", b"1211"),
    ):
        with pytest.raises(ValueError):
            verify(bad, entry, "Spring 2027")


@pytest.mark.parametrize("course", ["ECON 2105", "ECON 2106"])
def test_economics_routes_distinguish_shared_math_from_one_source(course):
    entry = rulebook().courses[course]
    question = entry.semester_routes.question
    term = "Spring 2027"
    shared = ["MATH 1001", "MATH 1111", "MATH 1113", "MATH 1190", "MATH 1501"]
    for code in shared:
        check = enrollment_check(course, term, [prior(code)], [])
        assert check.qualified and question not in check.notes
        assert not enrollment_check(course, term, [prior(code, "D")], []).qualified
    for code in ["MATH 1101", "MATH 1179", "MATH 2202"]:
        check = enrollment_check(course, term, [prior(code)], [])
        assert check.qualified and question in check.notes
        for pair in [[code, "MATH 1190"], ["MATH 1190", code]]:
            check = enrollment_check(course, term, list(map(prior, pair)), [])
            assert check.qualified and question not in check.notes
            assert check.used == ["MATH 1190"]
    check = enrollment_check(course, term, [prior("STAT 1401")], [])
    assert not check.qualified and question in check.notes
    approval = Approval(
        kind="prerequisite",
        courses=["STAT 1401"],
        substitutes_for=["MATH 1001"],
        rule=course,
        status="documented",
        evidence="Synthetic prerequisite decision",
    )
    accepted = enrollment_check(course, term, [prior("STAT 1401")], [approval])
    assert accepted.qualified and question not in accepted.notes
    formula = " or ".join(map(mark, shared + ["STAT 1401"]))
    raw = html(course, formula)
    assert verify(raw, entry, term) == (6, False)
    for change in [b"MATH 1101", b"MATH 1401", b"STAT 1402"]:
        with pytest.raises(ValueError):
            verify(raw.replace(b"STAT 1401", change), entry, term)


def test_composition_quarter_listing_is_checked_separately():
    course = "ENGL 1102"
    entry = rulebook().courses[course]
    quarter = "Undergraduate Quarter level ENGL 101 Minimum Grade of C"
    raw = html(course, f"EXXX Y or ( ({mark('ENGL 1101')} or {quarter}) )")
    assert verify(raw, entry, "Spring 2027") == (1, True)
    for original, changed in [
        (b"101 Minimum", b"111 Minimum"),
        (b"Quarter", b"Semester"),
        (b"or Undergraduate", b"and Undergraduate"),
        (b"C)", b"B)"),
    ]:
        assert original in raw
        with pytest.raises(ValueError):
            verify(raw.replace(original, changed), entry, "Spring 2027")
    for term in ("Fall 2026", "Spring 2027", "Summer 2027"):
        check = enrollment_check(course, term, [], [])
        assert not check.qualified
        assert any(
            "quarter course ENGL 101" in src.finding and src.review_state == "partial"
            for src in check.supplemental
        )


@pytest.mark.parametrize(
    "course,earlier,current",
    [("JAPN 1002", "JPN 1001", "JAPN 1001"), ("WLC 1002", "FL 1001", "WLC 1001")],
)
def test_prior_language_prefix_requires_placement_or_confirmed_equivalence(
    course, earlier, current
):

    def check(rows, decisions):
        return enrollment_check(course, "Spring 2027", rows, decisions)

    question = rulebook().courses[course].semester_routes.question
    entry = prior(earlier)
    unconfirmed = check([entry], [])
    assert not unconfirmed.qualified and question in unconfirmed.notes
    assert question not in check([entry, prior(current)], []).notes
    assert not check([prior(earlier, "D")], []).qualified
    approval = Approval(
        kind="prerequisite",
        courses=[earlier],
        substitutes_for=[current],
        rule=course,
        status="documented",
        evidence="Synthetic language proficiency assessment",
    )
    accepted = check([entry], [approval])
    assert accepted.qualified and question not in accepted.notes


@pytest.mark.parametrize(
    ("subject", "other"),
    [
        ("MATH 1160", []),
        ("MATH 1190", []),
        ("PHYS 1111", []),
        ("PHYS 1112", ["PHYS 1111"]),
    ],
)
def test_additional_trigonometry_route_preserves_each_other_gate(subject, other):
    term = "Spring 2027"
    question = rulebook().courses[subject].semester_routes.question
    completed = [prior(code) for code in other]

    def lookup(code, grade="C"):
        return enrollment_check(subject, term, [prior(code, grade), *completed], [])

    tentative = lookup("MATH 1112")
    assert not tentative.qualified and question in tentative.notes
    assert question not in lookup("MATH 1112", "D").notes
    listed = lookup("MATH 1113")
    assert listed.qualified and question not in listed.notes
    ok = Approval(
        kind="prerequisite",
        courses=["MATH 1112"],
        substitutes_for=["MATH 1113"],
        rule=subject,
        status="documented",
        evidence="Synthetic case-specific substitution",
    )
    assert enrollment_check(subject, term, [prior("MATH 1112"), *completed], [ok]).qualified
    if other:
        assert not enrollment_check(subject, term, [prior("MATH 1112")], [ok]).qualified
    for semester in ("Fall 2026", "Spring 2027", "Summer 2027"):
        evidence = enrollment_check(subject, semester, [], [])
        assert any(
            s.review_state == "conflict" and "MATH 1112" in s.finding for s in evidence.supplemental
        )


@pytest.mark.parametrize(
    ("target", "math"), [("PHYS 1112", "MATH 1113"), ("PHYS 2212", "MATH 2202")]
)
@pytest.mark.parametrize("course", ["PHYS 1211K", "PHYS 2211K"])
def test_combined_lecture_alternative_for_physics_does_not_clear_math(target, math, course):
    term = "Spring 2027"
    question = rulebook().courses[target].semester_routes.question
    rows = [prior(course).model_copy(update={"credits": 4}), prior(math)]
    unconfirmed = enrollment_check(target, term, rows, [])
    assert not unconfirmed.qualified and question in unconfirmed.notes
    ruling = Approval(
        kind="prerequisite",
        rule=target,
        courses=[course],
        substitutes_for=["PHYS 2211"],
        status="documented",
        evidence="Synthetic physics credit",
    )
    assert not enrollment_check(target, term, rows[:1], [ruling]).qualified
    approved = enrollment_check(target, term, rows, [ruling])
    assert approved.qualified and set(approved.used) == {course, math}
    assert question not in approved.notes


def test_introductory_physics_department_restrictions_and_conjunction_are_checked():
    course = "PHYS 1112"
    entry = rulebook().courses[course]
    physics = " or ".join(
        mark(code) for code in ["PHYS 1111", "PHYS 2211", "PHYS 2211K", "PHYS 1211K"]
    )
    math = " or ".join(mark("MATH " + code) for code in ["1112", "1113", "1179", "1190"])
    raw = html(course, f"({physics}) and ({math})").replace(
        b"<span>Prerequisites:",
        b"Restrictions: May not be enrolled in one of the following Majors: Biochemistry Biochemistry Interest "
        b"Chemistry Chemistry-General Chemistry-Interest Chemistry-Undeclared <span>Prerequisites:",
    )
    assert verify(raw, entry, "Spring 2027") == (16, False)
    for altered in (
        raw.replace(b"and", b"or"),
        raw.replace(b"PHYS 1211K", b"PHYS 1111K"),
        raw.replace(b"Chemistry-General", b"Computer Science"),
        raw.replace(b"May not", b"Must"),
    ):
        with pytest.raises(ValueError):
            verify(altered, entry, "Spring 2027")


def test_science_d_is_a_question_never_a_lowered_catalog_prerequisite():
    from packages.planner.enrollment import registration_questions

    course = "SCI 1102"
    target = rulebook().courses[course]
    question = target.semester_routes.question
    term = "Spring 2027"
    for code in ["SCI 1101", "SCI 1101K"]:
        for grade in ["F", "D", "C"]:
            attempt = prior(code, grade)
            if code.endswith("K"):
                attempt.credits = 4
            proof = enrollment_check(course, term, [attempt], [])
            recognized = grade == "C" and code == "SCI 1101K"
            assert proof.qualified == recognized
            ask = not recognized and grade != "F"
            assert (question in proof.notes) == ask
            assert registration_questions([attempt], [], [term], targets={course}) == (
                [question] if ask else []
            )
    assert not enrollment_check(course, term, [prior("SCI 1101K", "D")], []).qualified
    raw = html(course, f"{mark('SCI 1101', 'D')} or {mark('SCI 1101K', 'D')}")
    assert verify(raw, target, term) == (2, False)
    for revised in [
        raw.replace(b"of D", b"of C", 1),
        raw.replace(b"1101K", b"1101"),
        raw.replace(b"or", b"and"),
    ]:
        with pytest.raises(ValueError):
            verify(revised, target, term)


def test_numerical_methods_has_a_shared_math_requirement_and_distinct_programming_routes():
    course = "MATH 3261"
    term = "Spring 2027"
    math = prior("MATH 3260")
    question = rulebook().courses[course].semester_routes.question
    result = enrollment_check(course, term, [math, prior("CSE 1321"), prior("CSE 1321L")], [])
    assert result.qualified and question in result.notes
    for code in ["CS 1301", "CSE 1301", "CSE 1311"]:
        attempt = prior(code)
        pending = enrollment_check(course, term, [math, attempt], [])
        assert not pending.qualified and question in pending.notes
        approval = Approval(
            kind="prerequisite",
            courses=[code],
            substitutes_for=["CSE 1321", "CSE 1321L"],
            status="documented",
            rule=course,
            evidence="Synthetic programming sequence decision",
        )
        assert not enrollment_check(course, term, [attempt], [approval]).qualified
        accepted = enrollment_check(course, term, [attempt, math], [approval])
        assert accepted.qualified and question not in accepted.notes


def test_registration_api_preserves_the_grade_of_every_semester_alternative():
    from fastapi.testclient import TestClient

    from apps.api.main import app

    courses = TestClient(app).get("/registration").json()["courses"]
    floors = {
        code: row["semester_routes"]["additional_grade"]
        for code, row in courses.items()
        if row.get("semester_routes")
    }
    assert floors["MATH 1190"] == "C"
    assert {code for code, grade in floors.items() if grade == "D"} == {"SCI 1102"}


def test_every_named_course_has_a_registration_check_in_each_current_semester():
    from packages.planner.catalog import YEARS, catalog

    named = {c for year in YEARS for c in catalog(year).courses}
    controls = set(cases())
    empty = set(missing_cases())
    assert controls.isdisjoint(empty)
    for semester in ("202608", "202701", "202705"):
        assert {(semester, course) for course in named} <= controls | empty


@pytest.mark.parametrize("term", ["Fall 2026", "Spring 2027", "Summer 2027"])
@pytest.mark.parametrize("course", ["JPN 1002", "PERS 2700"])
def test_dated_language_and_work_listings_cannot_grant_current_registration(course, term):
    record = prior("JPN 1001").model_copy(update={"term": "Summer 2026"})
    check = enrollment_check(course, term, [record], [])
    assert check.coverage == "unconfirmed" and check.qualified is None
    (source,) = [s for s in check.supplemental if s.source_id.startswith("owl.")]
    assert source.review_state == "conflict" and source.finding in check.notes
    assert term in source.finding and course in source.finding
    assert ("JPN 1001" in source.finding) == ("EXXX" in source.finding) == (course == "JPN 1002")


def test_semester_only_titles_and_graded_routes_must_match_their_own_listing():
    japanese = rulebook().courses["JPN 1002"]
    work = rulebook().courses["PERS 2700"]
    term = "Spring 2027"
    raw = html(japanese.code, f"EXXX Y or ({mark('JPN 1001')})").replace(
        b"Example", b"Introduction to Japanese II"
    )
    other = html(work.code, "").replace(b"Example", b"World of Work")
    assert verify(raw, japanese, term) == (1, True)
    assert verify(other, work, term) == (0, False)
    for entry, change in [
        (japanese, raw.replace(b"JPN 1001", b"JAPN 1001")),
        (japanese, raw.replace(b"Grade of C", b"Grade of D")),
        (japanese, raw.replace(b"Japanese II", b"Japanese I")),
        (work, other.replace(b"World of Work", b"Another title")),
        (work, html(work.code, mark("PERS 1001")).replace(b"Example", b"World of Work")),
    ]:
        with pytest.raises(ValueError):
            verify(change, entry, term)


def test_architecture_restriction_is_material_even_with_no_course_prerequisite():
    entry = rulebook().courses["ARCH 1000"]
    raw = (
        html(entry.code, "")
        .replace(b"3.000", b"2.000")
        .replace(
            b"<span>Prerequisites:",
            b"Restrictions: Must be enrolled in one of the following Fields of Study "
            b"(Major, Minor, or Concentration): Architecture <span>Prerequisites:",
        )
    )
    assert verify(raw, entry, "Spring 2027") == (0, False)
    check = enrollment_check(entry.code, "Spring 2027", [], [])
    assert not check.qualified
    assert any(
        "Architecture" in s.finding and s.review_state == "partial" for s in check.supplemental
    )
    for change in [
        raw.replace(b"Architecture", b"Mathematics"),
        raw.replace(b"Major, Minor", b"Major"),
        html(entry.code, "").replace(b"3.000", b"2.000"),
    ]:
        with pytest.raises(ValueError, match="Architecture"):
            verify(change, entry, "Spring 2027")


@pytest.mark.parametrize(
    "course, alternative, group_count",
    [("MATH 1501", "MATH 1112", 2), ("CHEM 1211K", "MATH 1112", 5), ("CHEM 1211K", "CHEM 1210", 5)],
)
def test_ecore_semester_alternatives_cannot_grant_registration(course, alternative, group_count):
    entry = rulebook().courses[course]
    term = "Spring 2027"
    posted = prior(alternative)
    view = enrollment_check(course, term, [posted], [])
    assert not view.qualified and not view.used
    assert entry.semester_routes.question in view.notes
    assert any("quiz" in note for note in view.notes)
    (source,) = (s for s in view.supplemental if s.source_id.startswith("owl."))
    assert source.effective_from == source.effective_until == term
    assert source.review_state == "conflict"
    assert alternative in source.finding and "eCore Orientation" in source.finding
    direct = enrollment_check(course, term, [posted, prior("MATH 1113")], [])
    assert direct.qualified and direct.used == ["MATH 1113"]
    assert entry.semester_routes.question not in direct.notes
    low = enrollment_check(course, term, [prior(alternative, "D")], [])
    assert not low.qualified and entry.semester_routes.question not in low.notes
    assert not enrollment_check(course, term, [], []).qualified

    if course == "MATH 1501":
        assert "ALEKS 76" in source.finding and entry.placement.aleks is None
        choices = mark("MATH 1113") + " or " + mark("MATH 1112")
        score = "( ( High School GPA 3.20) and ( ACT Math 26 or MATH SECTION SCORE 620) ) or ( Math ALEKS Score for MathPrq 76)"
        formula = f"({choices}) or {score}"
    else:
        assert "ACT Math 23" in source.finding
        choices = " or ".join(
            mark(c) for c in ("CHEM 1210", "MATH 1113", "MATH 1190", "MATH 2202", "MATH 1112")
        )
        score = "( MATH SECTION SCORE 570 or ACT Math 23)"
        formula = f"{score} or ({choices})"
    authorization = (
        b"Restrictions: Must be assigned one of the following Student Attributes: eCore Orientation"
    )
    raw = (
        html(course, f"EXXX Y or ( ( {formula} ) )")
        .replace(b"3.000 Credit", b"4.000 Credit")
        .replace(b"<span>Prerequisites:", authorization + b"<span>Prerequisites:")
    )
    assert verify(raw, entry, term) == (group_count, True)
    for wrong in [
        raw.replace(authorization, b""),
        raw.replace(b"Orientation", b"Other"),
        raw.replace(score.encode(), score.replace(" or ", " and ").encode()),
        raw.replace(alternative.encode(), b"MATH 1101"),
        raw.replace(b"Grade of C", b"Grade of B", 1),
        raw.replace(b"Prq 76", b"Prq 75").replace(b"Math 23)", b"Math 22)"),
    ]:
        with pytest.raises(ValueError):
            verify(wrong, entry, term)


def test_referenced_courses_keep_their_dated_results_without_implying_eligibility():
    available = {"JPN 1001", "FL 1001", "MATH 2008", "PHYS 1211K", "PHYS 2211K", "PHYS 2212K"}
    empty = {
        "CPE 1000",
        "CS 2301",
        "CS 2302",
        "CS 3150",
        "CS 3401",
        "CSE 1301",
        "CSE 1302",
        "CSE 1311",
        "EE 1000",
        "IT 1323",
        "IT 1323L",
        "IT 1324",
        "MTRE 1000",
    }
    assert set(reference_cases()) == {
        (stamp, c) for stamp in ("202608", "202701", "202705") for c in available | empty
    }
    assert not set(reference_cases()) & (set(cases()) | set(missing_cases()))
    for stamp, c in reference_cases():
        key, url = locator(stamp, c)
        check = enrollment_check(c, term_for(stamp), [], [])
        assert not check.qualified and check.coverage == "unconfirmed" and not check.source
        (source,) = check.supplemental
        assert source.source_id == key and source.url == url
        assert source.review_state == ("partial" if c in available else "unavailable")
        assert source.finding in check.notes
        assert source.effective_from == source.effective_until == term_for(stamp)
        if c == "MATH 2008":
            assert "exclude the BSCS alone" in source.finding
        for other in ("Spring 2026", "Fall 2027"):
            assert not enrollment_check(c, other, [], []).supplemental


def test_unapproved_historical_programming_pair_shows_only_relevant_lookups():
    rows = [prior("IT 1323"), prior("IT 1323L")]

    def lookups(attempts):
        result = enrollment_check("SWE 3313", "Spring 2027", attempts, [])
        return result.qualified, {
            s.source_id for s in result.supplemental if s.source_id.startswith("owl.")
        }

    target = {"owl.202701.SWE3313"}
    assert lookups(rows[:1]) == (False, target)
    assert lookups(rows) == (False, target | {"owl.202701.IT1323", "owl.202701.IT1323L"})
    assert lookups([*rows, prior("CSE 1322"), prior("CSE 1322L")]) == (True, target)


def test_changed_reference_title_or_hours_cannot_keep_the_same_review(tmp_path):
    key, url = locator("202701", "JPN 1001")
    file = tmp_path / (key.replace(".", "-") + ".html")

    def check(body):
        file.write_bytes(body)
        file.with_suffix(".meta").write_text(
            json.dumps(
                {
                    "retrieved_at": "2026-12-18T01:45:22+00:00",
                    "url": url,
                    "content_hash": hashlib.sha256(body).hexdigest(),
                }
            )
        )
        return reference_source(tmp_path, "202701", "JPN 1001")

    good = html("JPN 1001", "").replace(b"Example", b"Introduction to Japanese I")
    assert check(good).review_state == "partial"
    for bad in (good.replace(b"Japanese I", b"Japanese II"), good.replace(b"3.000", b"2.000")):
        with pytest.raises(ValueError, match="title and hours"):
            check(bad)
