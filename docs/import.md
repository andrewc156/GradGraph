# Review a local BSCS catalog revision

Run these commands from the repository root after `uv sync --frozen`. The importer reads local files only. It prints the path to a candidate and leaves the planner's catalogs unchanged.

## Replay the original evidence

`make catalogs` and `make rebuild` use the reviewed data in this checkout. For a separate check against the **original captures**, install Poppler’s `pdftotext` and use a local collection with its original metadata. Keep these public copies outside Git. The tools only read the collection.

```sh
make replay CAPTURES=/path/to/reviewed-captures
# For just one catalog and its three semesters
uv run python -m scripts.replay_catalogs /path/to/reviewed-captures --year 2018-2019
```

Each file below has a sibling with the same stem and the extension `.meta`. The examples later in this guide explain each capture format. A year means the complete edition, such as `2018-2019`. Each folder or filename is relative to `CAPTURES`.

| Evidence | Expected files |
|---|---|
| Five rendered articles for each year | `publications/YEAR/degree.txt`, `core.txt`, `policies.txt`, `grading.txt` and `graduation.txt` in the same directory |
| Nine undergraduate PDFs | `YEAR.pdf` for 2017–18 through 2024–25 and `soar-2026.pdf` for 2026–27 |
| Named course pages | `y16_CS1301.txt` and the other codes for 2016–17, `y25_CS3305.txt` and the other codes for 2025–26, plus `y18_CHIN1002.txt` and `y18_CS4265.txt` for gaps in the 2018–19 PDF |
| Additional published hours | `wider/YEAR/CODE.txt` for each [individually reviewed course page](../data/sources/course_hours), with no space in the code |
| Dated Owl Express lookups | `owl-202701-CS3305.html` and the other course and term pairs, including confirmed blank responses |
| Current placement, eCore and forecast | `math-placement.html`, `math-results.html`, `usg-ksu.txt` and `forecast.html` |

The [catalog replay](../scripts/replay_catalogs.py) checks the five articles against the reviewed rules, compares the named course entries, verifies the credit and repeat indexes and checks the three semester results for every named code. It also compares the programming grade statements. The full target then checks the current prerequisite rules, additional semester references, placement thresholds, USG equivalencies and the forecast. Stop at a mismatch and inspect the effective dates, source and affected tests. A later copy may differ even if the rule is unchanged. Use the candidate commands below to review it separately.

## Stage a source

For an offline example, validate the current hand-authored snapshot.

```sh
uv run python -m scripts.import_catalog data/sources/editions/2026-2027.json --year 2026-2027
```

For a new capture, use public material you have permission to save. Keep the file and its retrieval record outside version control. Check the edition's [inventory entry](../GradGraph_KSU_Catalogs.json) before you start.

1. Set `URL` to the requested URL and `FINAL_URL` to the address after redirects. Supply both even when they match.
2. Set `RETRIEVED_AT` to the recorded ISO 8601 timestamp with a time zone. If the record is missing, recover it before importing. File modification times cannot establish retrieval dates.
3. Run the command for your file. Substitute its local path and full academic year.

For HTML, save the rendered degree page with the publication heading visible. Use the inventory's `bs_cs_url`.

```sh
uv run python -m scripts.import_catalog /tmp/program.html --year 2026-2027 \
    --url "$URL" --final-url "$FINAL_URL" --retrieved-at "$RETRIEVED_AT"
```

For PDF, use the complete text-searchable catalog at `pdf_fallback.url`. The importer reads the cover, opening pages and the inventory's one-based BSCS page range.

```sh
uv run python -m scripts.import_catalog /tmp/catalog.pdf --year 2024-2025 \
    --url "$URL" --final-url "$FINAL_URL" --retrieved-at "$RETRIEVED_AT"
```

The limits are 5 MiB for HTML or JSON and 64 MiB for PDF. A success means the file passed local checks. The importer cannot authenticate a capture, run JavaScript, follow course links or read a scanned image.

## Compare revisions

Open the printed `candidate.json` and its sibling `changes.diff`. The default cache is `.cache/catalog-imports`. Use `--cache PATH` for a separate review.

- Compare the SHA-256 `content_hash` with the original capture. The sibling `source.*` preserves the input bytes.
- Read the diff against the last distinct import for that edition and format. Import revisions in capture order. Identical bytes reuse the first record, including its original timestamp. Changed bytes create a separate directory even when extracted text matches.
- Check each locator against the original. HTML blocks retain heading paths, list depth, links and superscripts. PDF blocks use page and extracted line numbers. Inspect line breaks and page boundaries in the PDF.
- Read the full wording of choices, exclusions, hours and footnotes. Course and connector matches are clues. They can include ordinary prose. Check linked details against separately saved sources.

## Enter and test a rule by hand

If extraction fails or wording is ambiguous, check the original publication and the relevant linked pages. Keep missing evidence visible. Never change the year or source metadata to make an import pass.

1. Prepare a separate JSON file using [Facts](../scripts/catalogs.py) and the [current snapshot](../data/sources/editions/2026-2027.json) as a format example.
2. Cite the degree and general education evidence in `sources`. Include the edition, URL, locator, retrieval timestamp, original content hash, effective terms, review state and finding. A local JSON file has no retrieval URL or date of its own. Keep each underlying source's metadata.
3. Record disagreements as separate evidence. Explain the resolution in the findings and notes. Leave unresolved conflicts visible in coverage. An advising sheet alone cannot replace a catalog rule. For suggested core choices, use `core_guidance` with the degree source, a short explanation, the eligible course groups and how many groups the program recommends. The core rule still defines eligibility.
4. Stage the edited JSON with the first command above. Review the diff. The importer runs the same schema and edition compiler as the build. Every import remains a candidate, even when the submitted JSON cites checked sources.
5. Add a test with an independently checked passing case and a near miss for the changed rule. After review, place the approved Facts file in `data/sources/editions/<year>.json`. Keep the raw captures and candidate cache out of Git.
6. Rebuild the edition and verify the generated rules. Replace the example year with the reviewed edition.

```sh
uv run python -m scripts.catalogs --year 2026-2027
uv run python -m scripts.catalogs --year 2026-2027 --check
uv run pytest
```

## Compare a rendered catalog page

For an independent check, save the full displayed text of the original KSU page as UTF-8. Keep the publication selector, search form and selected edition. Save a neighboring JSON file with the same stem and the extension `.meta` containing `url`, `retrieved_at` with a time-zone offset, `content_hash` as the SHA-256 of the exact text file, and `format` set to `rendered text`. Keep the raw material outside the repository.

```sh
uv run python -m scripts.publication_evidence 2026-2027 degree /path/to/degree.txt
uv run python -m scripts.publication_evidence 2026-2027 core /path/to/core.txt
uv run python -m scripts.publication_evidence 2025-2026 policies /path/to/policies.txt
uv run python -m scripts.publication_evidence 2026-2027 grading /path/to/grading.txt
uv run python -m scripts.publication_evidence 2026-2027 graduation /path/to/graduation.txt
```

The [page checks](../scripts/publication_evidence.py) match the active publication and article to the source index. The degree check compares named courses **inside** each block, including the separate required and elective lists for each concentration. The core check compares each subgroup. Where the BSCS narrows a wider university list, the check tests inclusion. For the 40-hour major the check also compares both one-hour carryovers. It distinguishes the program’s math and science floors in 2020–24 from the online Core IMPACTS recommendations. Read the core and BSCS publications together. Review all footnotes, carryover, minimum grades and mandatory versus recommended wording. The policy index establishes publication identity only. Follow the dated policy sources for the rules themselves.

Follow the grading and graduation links in each policy index, including links on images. Record both navigation IDs in `POLICY_ARTICLES`. The grading check compares all five letter grades and point values. The graduation check compares composition, field and major minimums, including the separate campus writing paragraph. These checks establish grade rules for historical coursework. The [graduation checks](../packages/planner/graduation.py) for a prospective plan use the policy projected to apply at graduation.

When the BSCS requires a narrower choice, keep the allowed program choices in the degree rules. Use `core_restrictions` to link the affected core requirements to the specific BSCS source. If two publications differ on a particular placement, set a `review_leads` question with `trigger` set to `applied`. It appears only when a course actually fills that slot. Omit the trigger for a possible match that still needs a decision. For example, the [2017–18 BSCS](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3897&returnto=2697) specifies three science sequences. Its [general STEM list](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3977) includes a fourth. The source file preserves both lists and a review question for introductory physics. Use `core_guidance` when the program recommends a choice without requiring it.

Use `--candidate` to compare a different capture before reviewing it. This skips the match to the approved source digest and timestamp. It cannot approve a revision or change a degree. A changed layout or list needs a new comparison and human review. [The tests](../tests/test_publication_evidence.py) include changes that keep the same overall set of courses.

## Check course titles and credits

The normal rebuild uses the reviewed facts in each edition. For a second check against the original files, install Poppler's `pdftotext` locally for PDF input. The web app and the ordinary rebuild do not require it. Keep the source outside the repository. Place a UTF-8 JSON file with the same stem and a `.meta` extension beside each capture.

- `url` is the final course page or PDF URL without the page fragment.
- `retrieved_at` is the actual timestamp with time zone.
- `content_hash` is the lowercase SHA-256 digest of the exact PDF bytes or UTF-8 rendered text.

For an archive, provide the complete PDF. Page numbers count from the first physical page, including a repository cover when present. KSU's repository may generate a fresh cover at download. Treat different bytes as a new revision. For saved course pages, use one file per code such as `CSE1321L.txt`, with the original catalog heading, title, hours and institutional footer. For a full `preview_course_nopop.php` page, retain the publication menu and search heading. The importer checks the selected catalog immediately above the search form, since the menu also lists other academic years and graduate books. The optional `--prefix` applies to every file in that directory.

```sh
uv run python -m scripts.course_evidence /tmp/catalog.pdf --year 2024-2025
uv run python -m scripts.course_evidence /tmp/course-pages --year 2025-2026 --candidate /tmp/review.json
```

If the catalog names a course missing from the PDF, save that edition’s individual course page and metadata in a separate directory. Pass the PDF as the first argument and the directory with `--supplement`. The importer rejects overlapping codes. The credit index keeps the printed entries and checks the extra course links against the reviewed directory.

For 2018–19, use the archived PDF and the same edition's online entries for CS 4265 and CHIN 1002. The PDF lists CS 4365 and CHNS 1002. Preserve all four entries. The `online_rules` list identifies the two requirements that use the online publication. The [USG council vote](https://pxl-usgedu.terminalfour.net/prod01/channel_4/media/usg/advisory-committees/minutes/ActionsTakenJuly2018.pdf#page=2) confirms a change to the prefix of an existing Area B course. The two Chinese codes share a single award.

Without `--candidate` the command checks an existing directory of approved facts. With it, the command writes partial evidence to a new file. Compare the source, course codes, titles, page numbers, hour ranges and list of omissions by hand. The tool does not certify a capture or derive enrollment predicates. A course detail may clarify a title without adding the course to a BSCS list.

After review, place the approved directory in `course_details` in the edition's Facts. Set each reviewed source to `checked`. Keep unresolved descriptions out of the directory. The edition retains the listing and reports partial coverage. Each public course URL must identify a distinct course in the selected catalog. The compiler checks the course’s source ID and allowed credits. For PDFs, use the same URL and digest as the reviewed degree or full archive and cite a physical page. Run `make rebuild`, `make catalogs` and the [course evidence tests](../tests/test_course_evidence.py).

## Check courses outside the named degree lists

The [credit indexes](../data/sources/course_hours) are partial supplements for posted coursework. Each CSV has a JSON manifest with the publication, file hashes, page range and unresolved headings. `make catalogs` checks the hashes and compares every named BSCS course with its own edition's title, hours and page. To compare all entries with the original PDF and its `.meta` file, run the first command. The second stages an extraction from a reviewed PDF in a new directory.

```sh
uv run python -m scripts.course_directory --year 2024-2025 --pdf /tmp/catalog.pdf
uv run python -m scripts.course_directory --year 2024-2025 --pdf /tmp/catalog.pdf \
    --pages 721 1538 --candidate /tmp/check-hours
```

Check the first and last undergraduate course description pages in that edition. Compare the staged CSV with the prior one. Check variable options, repeated headings and page splits in the original. A pipe separates specific choices. A continuous interval includes each integer in the range. A class or lab hour is insufficient evidence of credit. The manifest’s unresolved map preserves the printed title and page when a heading is clear but the credit line is ambiguous. It leaves conflicting headings without a title. It can miss entries whose headings could not be identified. After review, replace both files together. Keep the raw publication local.

A separate scan starting at the credit lines reproduced 26,666 of the first 26,667 published ranges and page locations across nine PDFs. The remaining title, ECE 3340, crosses a page boundary in 2017–18. A direct reading confirmed three hours starting on PDF page 551. A second pass recovered seven entries. The [page checks](../tests/test_course_directory.py) cover TPS 3320 in the first four PDFs and ENGR 4490, HIST 4451 and MAED 4490 on pages 776, 863 and 951 of the 2022–23 PDF. TPS 3320 permits a zero-hour election after two attempts. Only the one-hour option can supply degree credit.

The nine indexes now contain 26,721 entries, including seven ENGR 3398 internship entries. The importer checks for an explicit noncredit audit description in the same course before treating its billing and audit hours as zero academic credit. Of 4,058 distinct codes, 82 have different allowed hours in different years. The indexes cover 1000 through 4000 level courses and six reviewed Learning Support codes. The [support tests](../tests/test_learning_support.py) keep those below 1000 out of degree credit and GPA totals. Check enrollment rules separately. The two editions without an index keep their own BSCS entries.

### What a course match establishes

The nine manifests identify 644 course entries explicitly titled Directed Study or Directed Studies. Four are [SM 4400 headings](../tests/test_course_headings.py) from 2017–18 through 2020–21. They show class hours only. Confirming the posted credit amount leaves the directed study limits in place. [Registration §2.13](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270) caps term enrollment at three hours. Up to ten hours can count toward the degree, including three toward free electives. Verify titles on a new extraction. An independent code check found four additional PSYC listings in 2026–27 and two 4400 entries with different titles in each PDF. Confirm Directed Research and any uncatalogued credit separately. See the [boundary tests](../tests/test_directed_study.py).

A [separate check](../tests/test_business.py) covers 108 entries whose descriptions limit the credit to BBA business electives. The extraction matches an explicit restriction within one course. Check its exact page, which can differ from the heading page. For example, the 2026–27 PDF lists MKTG 3397 on page 1310 and restricts its use on page 1311. These hours stay in the earned-credit ledger. A documented substitution can apply them to a specific BSCS requirement. Similar numbers in another subject or year require their own evidence.

Record search combines the selected degree's named courses with the entries from that year's index. The [zero-hour table](../data/zero_hours.json) distinguishes 110 noncredit entries from 311 with a zero-hour option. Both the API and import form check the term of instruction. Run `make rebuild` after updating an index. The catalog checks and [eligibility tests](../tests/test_zero_hours.py) verify these choices against all nine PDFs' indexed values. The public endpoint `GET /course-credits/{year}` returns the dated index or `null` for a missing supplement. It receives no transcript. The API returns the applicable entry for each supported attempt under `credit_sources` in the audit response.

The selected degree sets the allowed values for its named courses. Open lists use the student's term of instruction, including summer in the preceding academic year. For example, BUSA 1000 is three hours in Fall 2024 and two in Fall 2026. Projections beyond published years use the active 2026–27 snapshot. The [credit tests](../tests/test_open_credit.py) cover changing values, course suffixes, discrete options, residency, mismatched or missing evidence and stale schedules.

An unmatched code can remain in a transcript. GradGraph shows reported earned hours and GPA while withholding unconfirmed direct credit. If KSU has verified the code and amount for an unlisted attempt, enter a reference under **Topic, evidence and exceptions** and check the confirmation. In JSON, use `credit_confirmed: true` with `evidence`. A changed amount, code, term, topic or origin clears that confirmation in the editor. Published credit limits, transfer acceptance, non-letter grade minimums and topic permissions still apply. A documented degree substitution can authorize its specific target without making the original code freely applicable.

For CS 2290 the three 2026–27 [semester pages](registration.md#registration-in-a-specific-semester) accept one to three hours. The catalog lists three. GradGraph generates the catalog option only. To record a different approved KSU amount, enter the exact term, topic, hours, confirmation and supporting evidence. Permission to enroll is a separate decision. The [tests](../tests/test_topic_hours.py) cover a one- or two-hour award, transfers, changed terms, sections and invalid claims.

The PDF importer leaves `topic_hours` empty. Keep each reviewed semester value in the matching [course manifest](../data/sources/course_hours/2026-2027.json), with the public URL and evidence ID from the [registration ledger](../data/sources/registration.json). Recheck its pages using `scripts.owl_evidence` before adopting a candidate. A term without its own listing gets no exception, including projected terms.

The 2016–17 and 2025–26 course details use individual pages. At the time of review, the [KSU repository's undergraduate collection](https://soar.kennesaw.edu/collections/80cbb741-d359-485f-835c-c4175c489f91) listed neither full-year PDF. The former 2016–17 repository handle did not resolve to a publication. No later index fills either gap.

### Verify individual pages outside the degree lists

Store a separate folder for each edition. Use the same rendered course and metadata format as above, for example `AMST3740.txt` and `AMST3740.meta`. Keep the original publication menu. The first command below checks the installed entries. The next two stage a change without overwriting an existing review.

```sh
uv run python -m scripts.course_pages 2025-2026 /tmp/extra
uv run python -m scripts.course_pages 2025-2026 /tmp/extra --candidate /tmp/partial.json
# Review the staged facts and save the checked entries as /tmp/reviewed.json.
uv run python -m scripts.course_pages 2025-2026 /tmp/extra --package /tmp/reviewed.json /tmp/2025-2026.pages.json
```

Review each title, credit choice, directed study designation, business or STEM exclusion and repeat condition against the entire description. Set `source.review_state` to `checked` only for reviewed entries. Omit ambiguous entries. Packaging compares every fact and digest with its capture. Compare the changes with the old index, then place the reviewed file in [course_hours](../data/sources/course_hours). Keep the degree's named courses in its own directory.

For each affirmative repeat rule, use the positive credit options, source ID and condition in [repeatability.json](../data/sources/repeatability.json), with the locator `AMST 3740 / Repeat credit` for that example. Run `make rebuild` and `make catalogs` to check the correspondence and rebuild the form links and zero-hour options. The [page tests](../tests/test_course_pages.py) cover ambiguous notes, tampered facts and term-specific credit. Search covers only the captured courses. Unlisted entries still need confirmation.

### Verify the eCore agreement

Select Kennesaw State University on the [USG equivalency page](https://ecore.usg.edu/courses/course-equivalency/) linked by [KSU](https://www.kennesaw.edu/ecore/courses.php). Save the rendered text with tab-separated cells, its effective dates and the retrieval record in a sibling `.meta` file. Use the reviewed KSU PDF and its own metadata.

```sh
uv run python -m scripts.ecore_evidence --table /tmp/usg-ksu.txt --pdf /tmp/soar-2026.pdf
```

This replays the agreement for July 1, 2026 through June 30, 2027 and PDF pages 118–119. Compare a new capture with the [reviewed entries](../data/sources/ecore.json) before changing any rule. The USG area is broader than a BSCS subgroup. Preserve the course code KSU actually posted. Record any degree substitution and prerequisite authorization separately. For an eCore section check the [introductory quiz and separate calendar](https://www.kennesaw.edu/ecore/getting-started/index.php).

## Verify distinct-topic credit

The [topic ledger](registration.md#separate-credit-for-distinct-topics) applies to the academic year of the recorded attempt. For each attempt, check **Separate credit for documented, distinct topics**, enter the actual topic and reference the evidence for its content. A topic can grant credit only once. The identifier ignores case, whitespace differences and equivalent Unicode encodings. The recorded title stays intact. A different title alone cannot establish different course content.

For [IS 3397](gpa.md#record-a-zero-hour-course), the identifier names a field experience. Only the three-credit option qualifies for separate credit. The verifier requires the full published condition for 150 field hours in that edition and checks the credit options independently.

If you plan another attempt in a course already using this option, enter the proposed topic, term and evidence in **Record** as a planned attempt. A code alone cannot identify what you will study. A different topic can earn separate credit, while an ordinary retake of the same topic follows the repeat rules. Registration restrictions still apply.

For a reviewed PDF with a credit index, run the following command against the original and its metadata. It verifies the edition and recorded digest before checking the repeat note in each course description.

```sh
uv run python -m scripts.topic_evidence --year 2026-2027 --pdf archive.pdf
```

To stage a review, add `--candidate review.json`. Compare every proposed change with the full course entry. Check the published hours, content condition, permission requirements, exceptions and the page containing the note. The extractor handles explicit, uncapped grants for a different topic. It cannot decide whether two syllabi differ or establish permission to register. Keep capped repeats, material restrictions and unfamiliar wording for manual review. Never grant separate credit solely from a special-topics course number. See the [boundary tests](../tests/test_topic_evidence.py).

## Check decisions with effective dates

A documented degree substitution, waiver, topic decision or progression exception must apply to the selected catalog and rule at completion. Approval dates include the first and last term. A waiver supplies no credit. GradGraph counts the replacement toward the combined free-elective and 120-hour minimum, using the same eligibility and directed study limits. Confirm replacement conditions with advising. Do not enter a second waiver against a calculated minimum. A subsequent registration permission has its own scope and date. Pending and hypothetical decisions do not grant credit.

The planner compares the current record with each period in which the same degree decisions apply. The starting audit includes prior in-progress courses at their projected grades. A later audit cutoff cannot bring a future approval back before the planning start. When the last course ends before a decision takes effect, the finish can be a term with zero classes. The deadline still applies. No additional class is required just to reach that date.

The [date tests](../tests/test_decision_dates.py) cover an earlier course versus waiting for credit, a summer without enrollment, an expired approval and an attempted delay based on an unrelated decision.

## Replay the current enrollment conditions

Use the full [2026–27 KSU repository publication](https://soar.kennesaw.edu/entities/publication/d2098b09-a804-4ffb-bbff-e2efb603dd0b) and the same metadata format described above. The archive adds a dated cover. For a fresh download use its actual timestamp and digest with `--candidate`. Omit that flag to verify the exact snapshot in `catalog26` in the [registration ledger](../data/sources/registration.json).

```sh
uv run python -m scripts.registration_evidence /tmp/catalog-2026.pdf --candidate
```

The check reads the published clauses before each course description. It compares the title, hours, PDF locator when applicable and every sufficient combination of courses, grades and enrollment timing with the reviewed expression tree. It stops on unrecognized wording. No rule files change. The 2026–27 PDF matched 1,316 current entries and 1,622 routes after the separate §6.10 placement check, counting a course with no listed condition as one empty route. Thirty entries outside the current catalog are handled separately.

To check math placement, the same PDF command also reads §6.10 on page 104. A change in the joint GPA and test conditions, earlier SAT column or eCore coverage stops the comparison. For the separate department examples, save [the guide](https://campus.kennesaw.edu/colleges-departments/csm/academics/mathematics/placement/index.php) as `math-placement.html` and [the score table](https://campus.kennesaw.edu/colleges-departments/csm/academics/mathematics/placement/interpret-results.php) as `math-results.html`. Include matching `.meta` files with the original URL, timestamp and SHA-256. Run `uv run python -m scripts.placement_evidence /tmp/placement` on the retained copies. A later capture needs a new review.

A passing comparison still needs judgment. Placement, permissions and equivalent credit require student evidence. The check compares the presence of a clearance, leaving its content for individual review. It uses the reviewed math list for the economics requirement, the paired B reading for CSE 2300, and the classification and CCSE internship sources for CSE 4983. Check those interpretations and course notes separately. See [registration evidence](registration.md) for the exact decisions.

## Check programming grades

The [grade table](catalogs.md#programming-grades-in-each-edition) compares 60 course entries with 180 semester listings. For CS 3410, the minimum on the CSE 1322 route changed twice. The Fall 2018 listing says B. The listings from Spring 2019 through Fall 2020 say C. Spring 2021 returns to B. The BSCS minimum stays at B for the lecture and lab throughout those three catalog years. In Audit, open the course hours and programming grades section and choose a course marked Grades. The earlier courses are the ones whose grades matter. For CS 3305 in 2026–27, the B language applies to the two alternate engineering courses. The check does not attach that B to CSE 1322 or its lab.

To replay all rows, keep the source PDF files under their academic years, such as `2018-2019.pdf`. The 2026–27 archive is `soar-2026.pdf`. For the two years with individual course pages use names such as `y16_CS1302.txt` and `y25_CSE1322.txt` with matching `.meta` files. Place the Owl Express captures described below in the same folder.

```sh
uv run python -m scripts.programming_grades /path/to/captures
uv run python -m scripts.programming_grades /path/to/captures --year 2019-2020 --candidate /tmp/programming.json
```

Compare a candidate with the [reviewed records](../data/sources/programming.json), then check both publications and the [independent grade controls](../tests/test_programming_grades.py). The fingerprint binds the course and semester source hashes to the edition, course and assessment. A changed source invalidates that grade comparison. Check it again before revising the evidence. The historical values never enter a current enrollment decision.

## Check a semester in Owl Express

The optional [downloader](../scripts/fetch_owl.py) reads public course details on macOS or Linux. Run the following commands with the **same capture directory**. They can run together. The first covers all named fall courses. The second covers the other two semesters, registration controls and additional course references. The two queues overlap where registration and degree checks use the same fall entry. Together they check 4,338 distinct lookups for this release. Pass `--include extra.json` to check additional pairs such as `[["201808","CS 4265"]]`.

```sh
uv run python -m scripts.fetch_owl /path/to/captures fall
uv run python -m scripts.fetch_owl /path/to/captures later
```

Both workers share a file lock and a deadline. After each response they wait at least 0.5 seconds before the next request. An HTTP 429 or 503, an exhausted quota, or a server request to wait raises that minimum to two seconds for both workers. The cache records this change in `.owl-throttled` so a restart keeps the longer interval. Transient failures trigger waits of 6, 12, 24, 48, 96, 192 and 300 seconds. Longer server retry and quota deadlines take precedence, including fractional seconds. After the last failure the worker exits with the unfinished entry pending. Reuse the same command to resume. Request starts, completion times, responses, minimum delays and deadlines are in `.owl-requests.jsonl` in the capture directory.

A repeated run verifies and reuses the original files, including confirmed blank responses. It never refreshes a reviewed capture. Use a separate directory for a new revision and keep the old one. The offline build, CI and planner do not run the downloader. After both queues finish, repeat each command with `--check` for an offline check of the shared deadline history, hashes, course codes, terms and hours. The timing summary measures from the end of a response to the start of the next request across both queues. Older log rows without a response time contribute only their recorded deadline.

### Verify the December 18, 2026 timing

Run `uv run --frozen pytest -q tests/test_fetch_owl.py -k recorded_owl_timing` to check the [2,995 recorded attempts](benchmarks/owl.csv) without a KSU connection. The file records public course and semester codes, the worker that completed each request, Unix timestamps in seconds and the HTTP status. Logging began after 1,343 lookups were already cached. Older rows leave unrecorded values empty. The first 234 rows support a check of the shared deadline only.

For each consecutive pair, the next start must be at or after the previous `next` deadline. Subtract the previous `finished` from the next `start` to measure the wait when both times exist. Of the 2,222 requests made at the half-second setting, the first followed a one-second reservation. Among the remaining 2,221 pairs, 381 changed workers. The fall worker completed an extra batch of 18 lookups with `--include`. Those six courses across three semesters are now in the regular second queue. The test verifies those assignments separately.

### Review a specific course

The [semester ledger](registration.md#registration-in-a-specific-semester) links the reviewed public course detail pages. The [additional course references](registration.md#additional-course-references) confirm hours or a blank entry for other codes. These lookups cannot approve a prerequisite. The [metadata](../data/sources/registration.json) uses keys such as `owl.202701.CS3305`. Keep the original HTML outside the repository. For this example the filenames are `owl-202701-CS3305.html` and `owl-202701-CS3305.meta`. The JSON sidecar contains the exact `url`, a timezone-aware `retrieved_at` and the SHA-256 `content_hash` of the bytes.

```sh
uv run python -m scripts.owl_evidence /path/to/captures
uv run python -m scripts.owl_evidence /path/to/captures --candidate /tmp/term-review.json
```

The first command checks the reviewed digests and dates. A fresh download can change the page date and hash. The second command writes a separate candidate when the semester, level, course, hours, grouping and named grade thresholds still match. It refuses a changed rule. Review such a change against the effective catalog and add a separate test before adopting it. Both commands stay offline. There is no need for an account, a student record or a session cookie.

A blank entry has its own check. It must be the KSU course detail page for the requested term with an explicit empty result. An access error, a new result or a changed term stops the check. An older course description can still explain posted credit. Use a separate decision with evidence for any proposed replacement.

### Compare semester credit options across years

In **Audit → Sources and assumptions → Check course hours and programming grades**, select a course to compare its publication with fall, spring and summer of the same year. The browser fetches the local [comparison](../packages/planner/semester.py) for the whole edition from `GET /catalogs/{year}/credit-checks` on demand. Selecting a course stays in the browser. The two revision IDs identify the degree and the set of semester captures. If the semester file is missing or belongs to another year, the degree audit still works.

A separate [semester check](../scripts/semester_credits.py) compares each named course with its dated entries. Use the same saved file and metadata format. For example, use `owl-201608-CS3304.html` and `owl-201608-CS3304.meta` for Fall 2016. Keep the capture folder local. Each public link identifies a course and semester. The credit field can express a range or separate choices.

Keep fall, spring and summer captures from the same academic year together. For example, the check for CS 4472 uses terms `201608`, `201701` and `201705`. Each has its own URL, digest, retrieval time and disposition. `later_terms` keeps these additional checks in order. The report counts matches by semester. Each programming comparison needs a grade for every term. A spring listing cannot fill a blank fall response.

```sh
uv run python -m scripts.semester_credits /path/to/captures --year 2016-2017
uv run python -m scripts.semester_credits /path/to/captures --year 2016-2017 --candidate /tmp/semester-review.json
```

The first command matches an exact folder of reviewed pages to the [semester evidence](../data/sources/semester_credits) for that edition. The second stages a new candidate and requires a new output path. Review each difference and any unchecked terms before adopting a candidate. Retain a dated “No course to display” response in `unavailable` only when the semester, page identity and saved URL match. A broken page still fails import. A changed credit value is a conflict. A shorter semester title is retained for comparison. A missing capture establishes nothing about a course offering. The semester check has no power to change a degree rule or award credit. See the [year and course controls](../tests/test_semester_credits.py).

## Cite a grade threshold

The program source supports special B requirements. Preserve a checked source for the year's C minimum under `historical.grades.YYYY-YYYY` and a separate grading scale under `historical.passing.YYYY-YYYY`. Each key ends with the full edition, such as `historical.grades.2024-2025`. Give PDF locators a page such as `Graduation requirements / PDF p. 73`. The compiler adds an opening page to the displayed link while the source file retains the original URL.

The current edition draws on the separately checked grading and graduation policy ledger. New editions without their own evidence show partial grade coverage and a confirmation prompt beside the affected thresholds. Check each minimum, including higher thresholds for specific programs, before publication.

## Add the next BSCS catalog

The original eleven years remain in the supplied index. Add a year only after KSU publishes it. A new edition that uses the supported BSCS blocks and pathways needs no solver changes.

1. Save one JSON object at `data/sources/inventory/YYYY-YYYY.json`. Use the fields of one row in the [original inventory](../GradGraph_KSU_Catalogs.json). Check both year numbers, every `catoid`, the BSCS `poid`, actual core and policy links, framework and block totals against the new catalog. Set `pdf_fallback` to null if there is no KSU archive PDF. Otherwise give its URL and one-based BSCS page range. Restart any local server. The CLI and API will list the new edition as unavailable until a reviewed degree file exists.
2. Stage the program page, core, linked course details and dated policies separately. Follow the manual review steps above. A similar course code cannot authorize credit. Confirm any later amendment's effective dates. Preserve review questions in the edition file.
3. Use the new year with the commands above. Add independent complete, missing-course and threshold cases in [the transcript fixtures](../fixtures/transcripts.py) and [edition tests](../tests/test_editions.py), including all published pathways. Extend the comparison checks to include the new year while retaining the original comparisons.
4. Run `make rebuild`, `make catalogs` and `make test`. Inspect the new adjacent-year report, the evidence matrix, the missing-data behavior and the case where an ineligible student compares the new edition. Restart the app to load the revision. Commit the inventory row, reviewed facts, tests and generated files together.

The active registration and graduation snapshot stays at 2026–27. Promote a new policy set only after separate review of effective dates, enrollment predicates, grade and repeat policies, graduation checks and labels. A new requirement type, a different degree total or a new pathway requires explicit schema and test work. Do not force it into the current fields. The [future-edition test](../tests/test_inventory.py) stages a synthetic addition in a temporary directory and checks that the existing editions and policy dates survive.
