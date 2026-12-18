# Course forecasts and public section files

## Check a course

The December 17, 2026 [KSU course forecast](https://campus.kennesaw.edu/current-students/academics/academic-advising/resources/course-forecasts-1.php)
shows a dash for CS 4850 in Summer 2027. A later public schedule can change the result.

```python
from pathlib import Path
from packages.planner.offerings import ImportRequest, availability, import_sections

assert availability("CS 4850", "Summer 2027").state == "not_expected"
request = ImportRequest(format="csv", content=Path("fixtures/sections.csv").read_text())
snapshot = import_sections(request)
assert availability("CSE 1321", "Spring 2027", snapshot).state == "scheduled"
```

The planner searches all reviewed registration entries, including prerequisite alternatives and open electives with no forecast row. An imported section can make an eligible elective available without a course pin. The forecast affects availability in its covered terms. [Course selection tests](../tests/test_course_pool.py) exercise these cases across all degree editions.

A non-canceled section takes precedence over the forecast. A scheduled course can have full or closed sections.
Check seats and times separately. A schedule with no active section rules out the course only if
the file declares complete coverage for that course or its subject in that term.
A course declaration takes precedence over a subject declaration. A partial declaration or only canceled
sections leave availability unknown. Queries outside the supplied sections and coverage use the forecast.

## Compare travel

**Fewer trips** uses the deadline you set. It first minimizes the number of credits without known meeting times and locations. At that level of coverage it minimizes campus weekdays summed across terms, then campus changes on actual dates. The other priorities break ties. A known Monday and Wednesday class costs two campus weekdays. Dropping those meetings merely because a partial listing allows an unconfirmed section cannot establish a saving.

An asynchronous section has no required meetings and can reduce travel. An unspecified online format, missing section or arranged component cannot. The comparison reports the change in credits without times. When a plan still has missing times, the known campus days are a lower bound. Use strict terms to require verified timing and open sections. See the [two-term coverage tests](../tests/test_trip_coverage.py) and [independent objective tests](../tests/test_objective_search.py).

## Prepare a public schedule

Use only public information from the [Registrar's Schedule of Classes](https://campus.kennesaw.edu/current-students/registrar/registration/).
Omit student details and credentials. The [CSV](../fixtures/sections.csv) and [JSON](../fixtures/sections.json)
examples describe the same synthetic Spring 2027 lecture and linked lab. Both formats use the
[section schema](../packages/planner/schedule.py).

Use UTF-8 and at most 1,000,000 bytes, 2,500 sections and 500 coverage records.
The importer rejects the entire file on errors. It rejects duplicate fields, conflicting CRNs,
unrecognized fields, unsafe labels and invalid dates or times.

- Give the file a `source` and a `snapshot_date` in YYYY-MM-DD format. Set `synthetic` to true for test data.
- In JSON, put the records in `sections` and `coverage` arrays. In CSV, use a header and one record per row.
  Set `kind` to `section` or `coverage`. The default is `section`. Repeat the same file metadata on each row.
  Leave unused columns empty. Encode arrays, objects, integers and booleans as JSON inside CSV fields.
  Quote fields that contain commas and double each internal quote.
- Each coverage record needs a `term` and `subject`. Add `course` to restrict its scope.
  Use `complete: true` only if the file includes every section in that scope, even when there are none.
  The default is partial. An individual section never establishes subject coverage.
- Each section needs `term`, `course`, `crn` as a string, `status` and `delivery`.
  Set status to `open`, `waitlisted`, `full`, `closed`, `canceled`, `permission` or `unknown`.
  Use `in_person`, `hybrid`, `synchronous`, `asynchronous`, `online` or `unknown` for delivery.
  Use `online` when meeting requirements remain unclear. Reserve `asynchronous` for confirmed sections without meetings.
- Include `campus_restriction` when a CRN is limited to `main` or `online_learner` students. Omit the field for an unrestricted CRN. `main` refers to registration status and can include an online section. Enter the physical meeting location separately.
- Keep all `meetings` for one CRN in the same record. Use Monday 0 through Sunday 6 in `days`.
  Use minutes after midnight in America/New_York for `start` and `end`. Include `campus`,
  inclusive `first` and `last` dates, and any `exceptions`. Mark unscheduled required components with `arranged`.
  Use `links` to map another course to its compatible CRNs.

## Check a linked section

If lecture A links to lab B, an open lab C cannot satisfy that link. Include each compatible CRN in the list. The planner checks the companion's own status, meetings, credit load and prerequisites. It can use an earlier passing component or a documented pairing exception. The Week view shows selected sections. Use **Why not** to check a blocked link.

A required lab can raise the term load even if the degree has no space left for its credit. A pair of links alone cannot justify adding two unnecessary courses. A missing compatible CRN in a partial file leaves a question for the registrar. [Linked section tests](../tests/test_section_components.py) cover these cases.

## Read the calendar

A day follows the New York calendar, even where short sessions from different terms overlap. The Week view labels events from a neighboring term. Calendar export includes each occurrence once. The planner orders all classes, fixed work and proposed shifts on each shared day. A meeting ending at 10 a.m. leaves 30 minutes before a 10:30 a.m. commitment. A live online class in that interval splits the time available for travel.

A shift marked Other or TBA still blocks time. Its location is unknown, so the comparison cannot establish travel savings. Check the commute for each flagged term, including any term with meetings on the same date. The count of terms with timed classes covers open sections with known times and locations.

The planner counts distinct physical weekdays per term. It counts actual idle minutes and trips across the full date range, assigning each gap or transition to the term of the arriving event. See [examples at a term boundary](../tests/test_shared_dates.py) and [3,072 possible shift pairs](../tests/test_shift_orders.py) across 48 schedules.

## Interpret the dated forecast

The [source record](../data/sources/forecast.json) retains the URL, capture time, SHA-256 digests,
legend, construction notice terms and corrected headers. The [course rows](../data/offerings/2026-12-17.csv)
retain courses below 1000 and fifth-year Architecture courses for review. The planner accepts 1000 through 4999.
The [coverage index](../data/offerings/forecast.json) lists the complete terms for each subject.

| Forecast code | Meaning |
|---|---|
| F | In person |
| H | Hybrid |
| O(S) | Online with scheduled meetings |
| O(A) | Online without scheduled meetings |
| O | Online with timing unspecified |
| * | Expected, format unknown |
| - | No expected offering in a complete forecast |

Slashes separate possible formats. A trailing asterisk adds an unknown format.
The extract normalizes lowercase codes and doubled dashes. An empty CSV cell means the source table
omits that term. The markers `blank`, `note` and `group` identify empty source cells, referrals to notes
and courses offered as a group with no individual commitment. Those markers and malformed codes leave
the subject and term incomplete. Header corrections follow adjacent terms and also mark coverage partial.

An independent check of the December HTML reconciled 19,105 term cells across 2,123 rows, including merged columns. Of those codes, 2,116 fall within the 1000–4999 range. Four more are Learning Support courses. The three remaining ARCH rows are above 4999. The CPE rows use the column headings because individual cells lack labels. Three blank CRJU 3312 cells have inconsistent mobile labels in construction terms. They remain unknown.

KSU marked Fall 2028, Spring 2029 and Summer 2029 under construction. Positive entries remain forecasts.
In partial terms, a dash or missing course leaves availability unknown. In complete terms, a missing
course in a covered subject means KSU currently expects no offering. Never infer a weekly schedule from a forecast.

On first use, the planner verifies the dated CSV, the capture metadata and the complete subject/term index together. Missing or inconsistent files produce an unavailable forecast revision and unknown availability. The planner explains the gap and still evaluates imported schedules. Disable unknown offerings to require evidence. [Forecast integrity tests](../tests/test_forecast_integrity.py) cover missing and changed inputs, section precedence and strict mode.

## Rebuild offline

Run these commands at the repository root. The first command verifies the normalized CSV digest
and rebuilds the coverage index. The second checks for drift without writing.

```sh
uv run python -m scripts.forecast
uv run python -m scripts.forecast --check
```

To review a new capture, use a local HTML file and a metadata JSON object with `url`, `retrieved_at`
as an ISO timestamp and `content_hash` as the lowercase SHA-256 of the HTML bytes.
Choose a new directory for each candidate.

```sh
uv run python -m scripts.forecast --html forecast.html --meta forecast.meta --candidate review
```

The extractor verifies the digest and writes only the dated CSV and source metadata to the review directory.
Check the legend meanings, absence rule, construction notice, header corrections and unusual cells against the page.
After review, put the CSV in `data/offerings/`, replace `data/sources/forecast.json` with the candidate metadata
and rebuild the index. Restart the planner to load the new snapshot.
