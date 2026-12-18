# BSCS catalog coverage

The degree and general education entries were checked separately in each reviewed edition. Each edition has a separate check of the online BSCS, general education and policy index. The archived undergraduate PDFs provide a second publication for 2017–18 through 2024–25. The notes below explain how the audit handles differences between publications. Each revision has a content digest and source ledger in its [source file](../data/sources/editions). A catalog on record stays visible even if attendance appears inconsistent.

Checked means the published block was transcribed and tested with the cases below. Partial means a decision can still require confirmation. Current projection means the university's 2026–27 graduation rules apply for planning. Review [the policy ledger](../data/sources/policy.json) for dates and scopes. The [original index](../GradGraph_KSU_Catalogs.json) supplies discovery links and cross-checks.

| Edition | Paths | Core | Field | Major | Electives | Grades | Course Details | Prerequisites | Equivalents | Graduation | Offerings |
|---|---:|---|---|---|---|---|---|---|---|---|---|
| [2016-2017](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3354&returnto=2354) | 1 | checked | partial | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2017-2018](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3897&returnto=2697) | 1 | checked | partial | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2018-2019](https://catalog.kennesaw.edu/preview_program.php?catoid=38&poid=4678&returnto=3040) | 1 | checked | partial | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2019-2020](https://catalog.kennesaw.edu/preview_program.php?catoid=44&poid=5173&returnto=3189) | 1 | checked | partial | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2020-2021](https://catalog.kennesaw.edu/preview_program.php?catoid=51&poid=5943&returnto=3722) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2021-2022](https://catalog.kennesaw.edu/preview_program.php?catoid=54&poid=6193&returnto=3995) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2022-2023](https://catalog.kennesaw.edu/preview_program.php?catoid=60&poid=6727&returnto=4533) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2023-2024](https://catalog.kennesaw.edu/preview_program.php?catoid=68&poid=8282&returnto=5468) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2024-2025](https://catalog.kennesaw.edu/preview_program.php?catoid=72&poid=9573&returnto=6894) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2025-2026](https://catalog.kennesaw.edu/preview_program.php?catoid=79&poid=10777&returnto=8280) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |
| [2026-2027](https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371) | 4 | checked | checked | checked | checked | checked | checked | partial | partial | current projection | partial |

## Tests and interpretation

The [32 passing ledgers](../fixtures/transcripts.py) are specified independently of the catalog compiler. They demonstrate allocation, without claiming the historical sections ran. [Edition tests](../tests/test_editions.py) require 120 hours with no unused credit in every pathway. Each year also faces an unrelated replacement for CS 4850 and a grade immediately below its published threshold.

| Check | Example | Evidence |
|---|---|---|
| Rendered publications | Match the selected edition, named courses within each degree block and separate core groups. Confirm program restrictions against the original wording. | [Publication checks](../tests/test_publication_evidence.py), [replay](import.md#compare-a-rendered-catalog-page) |
| Prerequisites versus admission | The 2018–19 admission threshold covers the second pair. The 2025–26 progression condition covers all four. | [Edition boundaries](../tests/test_editions.py) |
| Math, science, field and carryovers | Reject missing labs, missing surplus and invented credit. | [Carryovers](../tests/test_carryovers.py), [lab choices](../tests/test_science_options.py), [substitutions](../tests/test_credit_witnesses.py), [tampering](../tests/test_audit_extra.py) |
| Program recommendations | Allow the full core list and show when a choice departs from the 2025–26 or 2026–27 BSCS guidance. Check that a soft preference cannot override a pin or demand a repeat. | [Audit and schedule](../tests/test_program_guidance.py), [browser](../apps/web/e2e/files.spec.ts) |
| Major, additional and electives | No credit reuse. Check the CS quota, the upper math choice, retired labs and all three concentrations. | [Year-specific ledgers](../tests/test_editions.py) |
| Equivalence | A shared number calls for review. Substitutions and duplicate credit have different effects. | [Approval cases](../tests/test_audit.py), [duplicate credit](../tests/test_duplicate_credit.py), [overlapping restrictions](../tests/test_dual_credit.py) |
| Grade thresholds | Every requirement cites the program, graduation rules or passing scale for its own year. | [Grade evidence](../tests/test_editions.py), [browser checks](../apps/web/e2e/audit.spec.ts) |
| Course details | Check source digests and PDF pages or dated course links. Require exact allowed credits. | [Checks](../tests/test_course_evidence.py), [verification instructions](import.md) |
| Credit restrictions | Zero academic hours never raise GPA or count toward graduation. Courses restricted to business electives or closed to STEM majors keep earned credit and require a BSCS exception for allocation. | [Zero hours](../tests/test_zero_hours.py), [business credit](../tests/test_business.py), [STEM exclusions](../tests/test_stem.py) |
| Directed study | Up to three hours each term, ten toward the degree and three as free electives, including across waivers. | [Credit limits](../tests/test_directed_study.py) |
| Catalog status | A qualifying summer counts. A missed academic year, major change or readmission limits the window. | [Eligibility](../tests/test_history.py), [comparison](../tests/test_compare.py) |
| Missing evidence | Retain the original link. Keep other degrees, the active credit exclusions and registration guidance available. | [API](../tests/test_catalog_availability.py), [browser](../apps/web/e2e/history.spec.ts) |
| Graduation | Verify residence, level, institutional and cumulative GPAs, and the four legislative requirements. | [Checks](../tests/test_graduation.py), [GPA](../tests/test_gpa.py) |

The 2025–26 and 2026–27 degree entries recommend particular math and lab science choices. The core entries list other eligible courses. The audit shows which applied choices differ from the degree guidance. In Plan, open Class preferences to favor the BSCS choices. Each affected core requirement that uses new work adds one preference point. Previously recorded courses alone add no points. The degree requirements never change.

A carryover needs an actual fourth math hour or an eighth science hour. The 2025–26 and 2026–27 cores list individual labs as additional coursework. The planner allows three distinct listed one-hour labs after a four-hour lab choice. Confirm that interpretation with advising. These seven hours produce no surplus. For science the model assigns the surplus to a stand-alone lab or a combined laboratory course. An ordered sequence uses the second lab. The receiving field or major requires C on that credit. The catalog does not settle every mixed-grade combination. Confirm the allocation before repeating any course.

An accepted non-letter grade needs evidence that the receiving minimum is met. Use the [documented minimum](../tests/test_nonletter_minimum.py) for degree and enrollment thresholds. In a record, `approved` accepts C, B or A. A legacy `true` covers C. A course substitution alone does not certify a grade. None of these entries adds GPA points.

The editor limits new degree decisions to the catalog on record by default. Only choose all catalogs with evidence for that scope. In JSON, set `catalog_year` on a substitution, waiver, topic classification or progression decision. An omitted year has no edition restriction. The [scope tests](../tests/test_grade_scope.py) check the audit, comparison and GPA projection. A progression exception can lower a published B to C within its scope. It cannot grant registration clearance.

## Fall credit cross-checks

These [checks](../tests/test_semester_credits.py) compare each degree and core course with the public Owl Express catalog for the fall of the same year. An exact match requires every allowed credit value, including ranges. Semester titles can be abbreviated. A blank response confirms neither credit nor availability. The degree and course publications remain the primary evidence. A missing semester listing cannot remove an elective.

Each linked record includes the original URLs, dates and SHA-256 hashes. Counts cover fall, with spring and summer lookups shown separately under Later checks. The table shows the first 16 hash digits for the comparison file. [Replay instructions](import.md#compare-fall-credit-options-across-years) cover new or changed pages.

| Edition | Same hours | Different hours | No listing | Unchecked | Later checks | Retrieved | Revision |
|---|---:|---:|---:|---:|---:|---|---|
| [2016-2017](../data/sources/semester_credits/2016-2017.json) | 113 | 0 | 1 | 0 | 168 | 2026-12-18 | `f79ba3386b4a8eae` |
| [2017-2018](../data/sources/semester_credits/2017-2018.json) | 114 | 0 | 0 | 0 | 148 | 2026-12-18 | `cb4dd4d91a2285d9` |
| [2018-2019](../data/sources/semester_credits/2018-2019.json) | 119 | 0 | 2 | 0 | 110 | 2026-12-18 | `08a9279276c3c2f4` |
| [2019-2020](../data/sources/semester_credits/2019-2020.json) | 118 | 0 | 0 | 0 | 102 | 2026-12-18 | `112237e5194af480` |
| [2020-2021](../data/sources/semester_credits/2020-2021.json) | 119 | 0 | 0 | 0 | 104 | 2026-12-18 | `e026f8417d3c83dd` |
| [2021-2022](../data/sources/semester_credits/2021-2022.json) | 112 | 0 | 0 | 0 | 104 | 2026-12-18 | `58fbe71e1b9e6ff1` |
| [2022-2023](../data/sources/semester_credits/2022-2023.json) | 112 | 0 | 0 | 0 | 104 | 2026-12-18 | `90908d299e8c2619` |
| [2023-2024](../data/sources/semester_credits/2023-2024.json) | 113 | 0 | 0 | 0 | 106 | 2026-12-18 | `e0bf2b03a73c23dd` |
| [2024-2025](../data/sources/semester_credits/2024-2025.json) | 126 | 0 | 0 | 0 | 106 | 2026-12-18 | `68959a0c17c5baaa` |
| [2025-2026](../data/sources/semester_credits/2025-2026.json) | 144 | 0 | 0 | 0 | 110 | 2026-12-18 | `f99ebc7293686328` |
| [2026-2027](../data/sources/semester_credits/2026-2027.json) | 158 | 0 | 0 | 0 | 316 | 2026-12-18 | `2b2c0152ba441d36` |

- [CS 4472, Fall 2016](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201608&crse_numb_in=4472&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.
- [CS 4472, Spring 2017](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201701&crse_numb_in=4472&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.
- [CS 4472, Summer 2017](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201705&crse_numb_in=4472&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.
- [CHIN 1002, Fall 2018](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=1002&subj_code_in=CHIN) · No semester entry was displayed. The degree option is unchanged.
- [CHNS 1002, Spring 2019](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=1002&subj_code_in=CHNS) · No semester entry was displayed. The degree option is unchanged.
- [CHNS 1002, Summer 2019](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=1002&subj_code_in=CHNS) · No semester entry was displayed. The degree option is unchanged.
- [CS 4365, Fall 2018](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=4365&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.
- [CS 4365, Spring 2019](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=4365&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.
- [CS 4365, Summer 2019](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=4365&subj_code_in=CS) · No semester entry was displayed. The degree option is unchanged.

## Programming grades in each edition

The degree column is the BSCS minimum for the work in the second column. The course column reports only an explicit grade on that route to the next course. An entry can leave the grade unstated. Other eligibility rules can still apply. The last three columns give the grade in each semester’s Owl Express listing. Each value links to the corresponding publication.

For CS 3410 the 2018–19 course entry and fall listing require B in both components. The semester listings show C from Spring 2019 through Fall 2020, then B from Spring 2021. The course entry and BSCS minimum remained B during those semesters. Confirm any exception with CCSE. The 2026–27 Data Structures entry still names a B for the MTRE or CPE route. This table concerns only the programming route.

These [historical controls](../data/sources/programming.json) help explain differences. A registration listing cannot change a degree rule. For planning a future term use the [current enrollment checks](registration.md). [Replay the comparisons](import.md#check-programming-grades).

| Edition | Earlier work | Degree | Next course | Course | Fall | Spring | Summer |
|---|---|---|---|---|---|---|---|
| 2016-2017 | CS 1301 | C | CS 1302 | [Not specified](https://catalog.kennesaw.edu/preview_course.php?catoid=29&coid=49985) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201608&crse_numb_in=1302&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201701&crse_numb_in=1302&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201705&crse_numb_in=1302&subj_code_in=CS) |
| 2016-2017 | CS 1302 | C | CS 3304 | [Not specified](https://catalog.kennesaw.edu/preview_course.php?catoid=29&coid=50144) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201608&crse_numb_in=3304&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201701&crse_numb_in=3304&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201705&crse_numb_in=3304&subj_code_in=CS) |
| 2016-2017 | CS 1302 | C | CS 3501 | [Not specified](https://catalog.kennesaw.edu/preview_course.php?catoid=29&coid=50241) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201608&crse_numb_in=3501&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201701&crse_numb_in=3501&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201705&crse_numb_in=3501&subj_code_in=CS) |
| 2017-2018 | CS 1301 | C | CS 1302 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=512) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201708&crse_numb_in=1302&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201801&crse_numb_in=1302&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201805&crse_numb_in=1302&subj_code_in=CS) |
| 2017-2018 | CS 1302 | C | CS 3304 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=512) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201708&crse_numb_in=3304&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201801&crse_numb_in=3304&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201805&crse_numb_in=3304&subj_code_in=CS) |
| 2017-2018 | CS 1302 | C | CS 3501 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=513) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201708&crse_numb_in=3501&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201801&crse_numb_in=3501&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201805&crse_numb_in=3501&subj_code_in=CS) |
| 2018-2019 | CSE 1321 and CSE 1321L | C | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=568) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=1322&subj_code_in=CSE) |
| 2018-2019 | CSE 1321 and CSE 1321L | C | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=568) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=1322L&subj_code_in=CSE) |
| 2018-2019 | CSE 1322 and CSE 1322L | B | CS 3305 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=561) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=3305&subj_code_in=CS) |
| 2018-2019 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=562) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=3410&subj_code_in=CS) |
| 2018-2019 | CSE 1322 and CSE 1322L | B | CS 3503 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=562) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=3503&subj_code_in=CS) |
| 2018-2019 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=899) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201808&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201901&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201905&crse_numb_in=3313&subj_code_in=SWE) |
| 2019-2020 | CSE 1321 and CSE 1321L | C | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=787) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=1322&subj_code_in=CSE) |
| 2019-2020 | CSE 1321 and CSE 1321L | C | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=787) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=1322L&subj_code_in=CSE) |
| 2019-2020 | CSE 1322 and CSE 1322L | B | CS 3305 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=777) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=3305&subj_code_in=CS) |
| 2019-2020 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=777) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=3410&subj_code_in=CS) |
| 2019-2020 | CSE 1322 and CSE 1322L | B | CS 3503 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=778) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=3503&subj_code_in=CS) |
| 2019-2020 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=1281) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=201908&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202001&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202005&crse_numb_in=3313&subj_code_in=SWE) |
| 2020-2021 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=812) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=1322&subj_code_in=CSE) |
| 2020-2021 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=813) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=1322L&subj_code_in=CSE) |
| 2020-2021 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=800) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=3305&subj_code_in=CS) |
| 2020-2021 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=800) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=3410&subj_code_in=CS) |
| 2020-2021 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=801) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=3503&subj_code_in=CS) |
| 2020-2021 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=1333) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202008&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202101&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202105&crse_numb_in=3313&subj_code_in=SWE) |
| 2021-2022 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=663) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=1322&subj_code_in=CSE) |
| 2021-2022 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=663) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=1322L&subj_code_in=CSE) |
| 2021-2022 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=654) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=3305&subj_code_in=CS) |
| 2021-2022 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=654) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=3410&subj_code_in=CS) |
| 2021-2022 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=654) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=3503&subj_code_in=CS) |
| 2021-2022 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=1084) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202108&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202201&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202205&crse_numb_in=3313&subj_code_in=SWE) |
| 2022-2023 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=696) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=1322&subj_code_in=CSE) |
| 2022-2023 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=697) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=1322L&subj_code_in=CSE) |
| 2022-2023 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=688) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=3305&subj_code_in=CS) |
| 2022-2023 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=689) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=3410&subj_code_in=CS) |
| 2022-2023 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=689) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=3503&subj_code_in=CS) |
| 2022-2023 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=1050) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202208&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202301&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202305&crse_numb_in=3313&subj_code_in=SWE) |
| 2023-2024 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=760) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=1322&subj_code_in=CSE) |
| 2023-2024 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=760) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=1322L&subj_code_in=CSE) |
| 2023-2024 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=749) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=3305&subj_code_in=CS) |
| 2023-2024 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=749) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=3410&subj_code_in=CS) |
| 2023-2024 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=750) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=3503&subj_code_in=CS) |
| 2023-2024 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=1224) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202308&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202401&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202405&crse_numb_in=3313&subj_code_in=SWE) |
| 2024-2025 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=903) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=1322&subj_code_in=CSE) |
| 2024-2025 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=904) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=1322L&subj_code_in=CSE) |
| 2024-2025 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=891) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=3305&subj_code_in=CS) |
| 2024-2025 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=892) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=3410&subj_code_in=CS) |
| 2024-2025 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=892) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=3503&subj_code_in=CS) |
| 2024-2025 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=1487) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202408&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202501&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202505&crse_numb_in=3313&subj_code_in=SWE) |
| 2025-2026 | CSE 1321 and CSE 1321L | B | CSE 1322 | [B](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=128868) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=1322&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=1322&subj_code_in=CSE) |
| 2025-2026 | CSE 1321 and CSE 1321L | B | CSE 1322L | [B](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=128859) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=1322L&subj_code_in=CSE) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=1322L&subj_code_in=CSE) |
| 2025-2026 | CSE 1322 and CSE 1322L | B | CS 3305 | [B](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=127748) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=3305&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=3305&subj_code_in=CS) |
| 2025-2026 | CSE 1322 and CSE 1322L | B | CS 3410 | [B](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=127609) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=3410&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=3410&subj_code_in=CS) |
| 2025-2026 | CSE 1322 and CSE 1322L | B | CS 3503 | [B](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=128869) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=3503&subj_code_in=CS) | [B](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=3503&subj_code_in=CS) |
| 2025-2026 | CSE 1322 and CSE 1322L | B | SWE 3313 | [Not specified](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=127851) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202508&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202601&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202605&crse_numb_in=3313&subj_code_in=SWE) |
| 2026-2027 | CSE 1321 and CSE 1321L | C | CSE 1322 | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=863) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=1322&subj_code_in=CSE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=1322&subj_code_in=CSE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=1322&subj_code_in=CSE) |
| 2026-2027 | CSE 1321 and CSE 1321L | C | CSE 1322L | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=864) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=1322L&subj_code_in=CSE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=1322L&subj_code_in=CSE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=1322L&subj_code_in=CSE) |
| 2026-2027 | CSE 1322 and CSE 1322L | C | CS 3305 | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=850) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=3305&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=3305&subj_code_in=CS) |
| 2026-2027 | CSE 1322 and CSE 1322L | C | CS 3410 | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=851) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=3410&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=3410&subj_code_in=CS) |
| 2026-2027 | CSE 1322 and CSE 1322L | C | CS 3503 | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=852) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=3503&subj_code_in=CS) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=3503&subj_code_in=CS) |
| 2026-2027 | CSE 1322 and CSE 1322L | C | SWE 3313 | [Not specified](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1528) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202608&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202701&crse_numb_in=3313&subj_code_in=SWE) | [C](https://owlexpress.kennesaw.edu/prodban/bwckctlg.p_disp_course_detail?cat_term_in=202705&crse_numb_in=3313&subj_code_in=SWE) |

## Courses outside the degree lists

The [per-edition credit indexes](../data/sources/course_hours) include course codes, titles, allowed hours and individual course links or one-based PDF pages. Coverage is partial. A manifest flags unresolved headings and explicit BBA and STEM restrictions for the year of instruction. It preserves distinct options such as 3, 6 or 9 and excludes unclear statements. Zero-credit entries cannot fill a requirement. A matching entry gives no registration permission, course equivalence or repeat authorization. See [the extraction checks](../tests/test_course_directory.py) and [offline replay instructions](import.md).

KSU’s [eCore guidance](https://www.kennesaw.edu/ecore/courses.php) points to the [USG equivalency table](https://ecore.usg.edu/courses/course-equivalency/). For July 1, 2026 through June 30, 2027, [41 entries](../data/sources/ecore.json) include 40 courses in the KSU catalog and PERS 2004, which maps to ELEC 2T00. The [checks](../tests/test_ecore.py) preserve the four elective-only footnotes, the STEM exclusions and the distinction between a broad area and a BSCS subgroup. Check dates, the posted code, lab credit and registration separately.

## Dated university policies

- [Grading §§3.1–3.3, 3.7](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271) · 2026-12-17. Keep posted grades, institutional repeat treatment and cumulative attempts distinct. Re-enrollment cannot clear an incomplete.
- [Program Requirements and Graduation §§5.1–5.6, 5.9, 5.11](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273) · 2026-12-17. University GPA, residence, upper division credit, grade floors, writing, continuous enrollment, duplicate credit and legislation. The July 2018 USG council decision (pp. 2 and 4) changes the prefix on the existing Chinese course. Apply §5.6 once across the two codes.
- [Registration §§2.2, 2.5–2.8, 2.11, 2.13, 2.17, 2.18](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9270) · 2026-12-17. Three consecutive terms without enrollment, including summer, require an application for readmission. Undergraduate substitutions and transfers must be within one course level. C is the default prerequisite minimum. Concurrent prerequisites allow same-term enrollment. Corequisites require it. Check third-attempt permission and approved overloads. Directed study allows 3 hours per term, 10 toward the degree and 3 as free electives. Transient authorization and consortium registration involve separate approvals. Transient grades provide no KSU quality points. Consortium transfer credit adds no KSU residence.
- [Registrar / State legislative requirements](https://campus.kennesaw.edu/current-students/registrar/student-resources/academic-records/legislative-requirements.php) · 2026-12-17. U.S. and Georgia history and constitution are four distinct requirements. Exam clearance adds no course credit.
- [CCSE / first-year registration](https://campus.kennesaw.edu/colleges-departments/ccse/first-year-experience/registration.php) · 2026-12-17. Initial lecture and lab registration and exceptions for a previously completed component.
- [Registrar / Degree Works](https://campus.kennesaw.edu/current-students/registrar/student-resources/academic-records/degree-works.php) · 2026-12-17. Use the catalog and approved exceptions recorded in the official audit.
- [Academic standing §§4.1.1–4.1.4 / PDF p. 88](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=88) · 2026-12-18. During warning or probation the load limit is 13 credits in fall or spring and 9 in summer. Dismissal requires a separate readmission decision.
- [MATH 1179 / course notes / PDF p. 1261](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1261) · 2026-12-18. The two Calculus I options cannot both earn credit. The restriction does not convert them into repeat attempts for GPA. KSU also advises CS students against MATH 1179.
- [Computer Science, B.S. / Core IMPACTS / lab science footnote](https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371) · 2026-12-17. Award credit once across the two introductory physics tracks for each level, including the associated labs.
- [Academic Policies §6.9 / PDF p. 103](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=103) · 2026-12-18. Learning Support grades are excluded from both GPAs. §6.9 lists MATH 1101. Use MATH 1001 for MATH 0997 based on the course entry and advising guidance. Confirm the required pair and placement.
- [Learning Support / PDF p. 89](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=89) · 2026-12-17. Archived grading exclusion for support coursework including MATH 0989 and MATH 0998. Check older records and the exact attempted semester.
- [Learning Support Advising / LE, LM1 and LM2](https://campus.kennesaw.edu/current-students/academics/academic-advising/resources/learning-support-advising.php) · 2026-12-18. Paired registration requires designated sections. Have the advisor confirm placement, section links and any hold.
- [CCSE / Prerequisite bypass guidance](https://campus.kennesaw.edu/colleges-departments/ccse/advising/forms/prereq-bypass-form.php) · 2026-12-18. Ask CCSE about prior MATH 1112 credit for CSE 1322 or registration trouble after a transfer substitution. This guidance offers no automatic equivalence.
- [Office of the Registrar / Credit-by-Exam / Quick Guidelines](https://campus.kennesaw.edu/current-students/registrar/transfer/credit-by-exam.php) · 2026-12-18. For the same course, count one exam award at the highest hour value. A completed C or higher takes precedence. Elective codes ending in T00 can represent distinct awards.
- [Academic policies §6.7.2 / PDF pp. 101–102](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=101) · 2026-12-18. Check previous failures, audits and the method of assessment before relying on prior learning credit. CLEP and DSST have specific limits.
- [Owl Transfer Credit Database / Transfer Equivalency Guide](https://campus.kennesaw.edu/current-students/registrar/transfer/transfer-credit.php) · 2026-12-18. An elective code gives a level and an assigned number. Computer science and other departments may need to review the posting before it can stand in for a specific course.
- [Academic policies §§6.10–6.11 / PDF pp. 104–105](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=104) · 2026-12-18. Math placement and a posted K award are separate decisions. Check the completed course, transfer evaluation or exam route and lower math record. An earlier attempt at the requested course, including withdrawal or audit, prevents an award under §6.11.
- [Academic policies §6.12 / PDF p. 106](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=106) · 2026-12-18. Check the initial transfer evaluation for ENGL 1101 K credit when ENGL 1102 transfers at C or higher and there was no prior ENGL 1101 equivalent attempt.
- [Academic policies §6.13 / PDF pp. 106–107](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=106) · 2026-12-18. Ask about unattempted world language prerequisites. Check the initial transfer evaluation or request departmental verification of placement and a C or higher. The Registrar can post up to nine hours.
- [ENGR 3407 / PDF pp. 1199–1200](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1199) · 2026-12-18. ENGR 3407 cannot earn credit with IET 3407 or with ISYE 3407. This note does not resolve the older pair.
- [MGT 4001 and 4002 / PDF p. 1298](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1298) · 2026-12-18. Neither course can be used with MGT 4160 or 4170. The estimate applies the one-credit rule in §5.6 to each restricted pair. Confirm the retained hours.
- [MGT and MKTG 4476 / PDF pp. 1303, 1318](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1303) · 2026-12-18. The entries describe the same course. Use one posting for earned hours and graduation under §5.6.
- [Course notes / PDF pp. 757, 776, 980, 1006–1007, 1155, 1399, 1419, 1447, 1566](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=757) · 2026-12-18. Confirm whether cross-listed or possibly shared sections carry the same credit. The WLC 3309 note refers to FL 3309 and ASIA 3309. No automatic equivalence follows.
- [Mathematics minor / PDF pp. 224–226](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=224) · 2026-12-18. The minor lists two credit restrictions. Ask whether they affect a BSCS student before removing hours.
- [IET and ISYE 3407 / PDF pp. 884, 888](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=884) · 2026-12-17. The two older entries have matching titles. Check for duplicate credit if both were posted.
- [MGT 4004 / PDF p. 931](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=931) · 2026-12-17. The earlier description restricts use alongside MGT 4120. The 2026–27 description omits that note. Verify the applicable restriction with KSU.
- [PHE 3330 and NURS 3330 / PDF pp. 1161, 1403](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=1161) · 2026-12-17. Check the earlier PHE cross-listing and the PH prefix in the current catalog before counting both courses.
- [KSU eCore courses / Similar titles and different numbering](https://www.kennesaw.edu/ecore/courses.php) · 2026-12-18. KSU warns that course numbering can differ. The potential overlaps are questions for advising, with no automatic exclusions.

## 2016-2017

Revision [919c4d092dd492d2](../data/sources/editions/2016-2017.json). Options include General electives.

Course descriptions checked for 114 of 114 named courses. [Dated entries and page numbers](../data/sources/editions/2016-2017.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [additional course pages](../data/sources/course_hours/2016-2017.pages.json) cover 5 entries outside the degree lists. These include 1 directed studies, 0 BBA restrictions, 0 STEM exclusions, 0 zero-hour options and 1 conditional repeat rules. Confirm unlisted credit with KSU.

- [Computer Science B.S. / program requirements through program total](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3354&returnto=2354) · 2026-12-17 · checked. The program lists CS 1301, 1302, 3304, 3501 and 4305. The revised curriculum sheet uses newer codes. Ask CCSE to document any substitution and its scope before applying it.
- [General education / Areas A–E](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3434) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2016.pdf) · 2026-12-17 · conflict. Later sheets name CSE lecture/lab replacements and higher programming grades. The published degree controls. Verify any substitutions individually.
- [BSCS course descriptions / CS 1301, 1302, 3304, 3501 and 4400](https://soar.kennesaw.edu/bitstream/handle/11360/7084/ksu-24-01-001_2016-2017.pdf?isAllowed=y&sequence=1) · 2026-12-17 · checked. The four legacy courses have four credits each. CS 4400 permits one to three hours.
- [Graduation Policies and Procedures / Grade Point Average for Graduation, Degree Program Hours and Campus Writing Requirement](https://catalog.kennesaw.edu/content.php?catoid=29&navoid=2337) · 2026-12-18 · checked. C in the major, lower-division major and both English compositions. The campus writing section specifies ENGL 1102 despite a shortened number in the GPA paragraph.
- [Graduation Policies and Procedures / Degree Program Hours](https://catalog.kennesaw.edu/content.php?catoid=29&navoid=2337) · 2026-12-18 · checked. The general 123-hour figure and the separate 120-hour degree minimum have different scopes. Apply the BSCS exemption and the later retroactive amendment.
- [University-Wide Degree Requirements](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3491) · 2026-12-18 · checked. Originally CCSE students were exempt from WELL 1000, which could not count as a free elective. A first-year seminar or learning community was required for full-time first-year entrants with fewer than 15 hours.
- [2016–17 catalog / University-Wide Degree Requirements / Summer 2019 amendment applying to all prior editions](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3491) · 2026-12-18 · checked. KSU discontinued the wellness and first-year requirements retroactively. These courses may count as free electives within the program limit.
- [Grading System / Final Grades](https://catalog.kennesaw.edu/content.php?catoid=29&navoid=2335) · 2026-12-18 · checked. D is a passing grade. The composition, field and major minimums are checked separately.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=29&navoid=2345) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.

- The core allows STEM carryover to Area F. One surplus hour each from D1 and D2 is the advising-sheet route. Other science or math credit needs confirmation.
- The Area F science elective uses a separate four-hour lecture and lab from the science choices on the CCSE sheet. Confirm other selections.
- A different 3000- or 4000-level math course needs advising confirmation before replacing a listed math elective.
- The four-hour Area F elective has no exhaustive BSCS list. The advising sheet points to a different Area D lecture and lab. Confirm the choice, especially PHYS 1111 or 1112, before enrollment.
- Revised CCSE sheets apply B to both CSE pairs, list CS 4265, 4267, 4270, 4523 and 4720 as electives, and omit SWE 3843 and CS 4472. The original program has no published B rule for CS 1301 or 1302.
- The historical graduation page mentions 123 hours overall. The 120-hour degree excludes university-wide requirements. The Summer 2019 amendment removed those separate requirements retroactively. WELL 1000 may count as a free elective.
- The advising sheet recommends COM 1100, MATH 1112 or 1113, and a science sequence. Check the course prerequisites before using a different A2 option.

## 2017-2018

Revision [cced80a181be9c98](../data/sources/editions/2017-2018.json). Options include General electives.

Course descriptions checked for 114 of 114 named courses. [Dated entries and page numbers](../data/sources/editions/2017-2018.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2017-2018.csv) covers 2,770 undergraduate entries. All named degree courses appear in that index. The manifest marks 66 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=405). [Archive and checksums](../data/sources/course_hours/2017-2018.json), [PDF pp. 405–870](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=405). Headings without a clear credit entry include CHEM 3701, CS 3223, ENED 4000, FILM 2290, SM 3398, SM 4400, SM 4490.

- [Computer Science B.S. / program requirements through program total / PDF pp. 158–159](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=158) · 2026-12-17 · checked. The program lists CS 1301, 1302, 3304, 3501 and 4305. The revised curriculum sheet uses newer codes. Ask CCSE to document any substitution and its scope before applying it.
- [General education / Areas A–E / PDF pp. 93–96](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=93) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2017.pdf) · 2026-12-17 · conflict. Later sheets name CSE lecture/lab replacements and higher programming grades. The published degree controls. Verify any substitutions individually.
- [Graduation requirements / PDF p. 51](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=51) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [University-Wide Degree Requirements / PDF p. 97](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=97) · 2026-12-17 · checked. Originally CCSE students were exempt from WELL 1000, which could not count as a free elective. A first-year seminar or learning community was required for full-time first-year entrants with fewer than 15 hours.
- [2016–17 catalog / University-Wide Degree Requirements / Summer 2019 amendment applying to all prior editions](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3491) · 2026-12-18 · checked. KSU discontinued the wellness and first-year requirements retroactively. These courses may count as free electives within the program limit.
- [Graduation Requirements / Degree Program Hours / PDF p. 51](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=51) · 2026-12-17 · checked. The general 123-hour figure includes obligations outside the 120-hour degree. Apply the later retroactive amendment for current projections.
- [Grading scale / PDF p. 43](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2017-2018-undergrad-catalog.pdf#page=43) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / General Education / Area D sequences](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3897&returnto=2697) · 2026-12-18 · conflict. The online BSCS entry requires a sequence in biology, chemistry or calculus-based physics. It prints PHYS221 beside PHYS 2211L. The core and CCSE sheet identify the lecture as PHYS 2211. The PDF degree entry only refers to general education.
- [Online general education / Areas A–E / STEM instructions](https://catalog.kennesaw.edu/preview_program.php?catoid=34&poid=3977) · 2026-12-18 · checked. All twelve groups match the core. The STEM note includes both physics sequences. The separate BSCS entry narrows Area D and retains the additional Area F science elective.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=34&navoid=2688) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.

- The online BSCS entry narrows Area D2 to BIOL 1107–1108, CHEM 1211–1212 or PHYS 2211–2212 with labs. The general STEM entry also includes PHYS 1111–1112. Confirm any exception for introductory physics. The four-hour Area F elective is separate.
- The core allows STEM carryover to Area F. One surplus hour each from D1 and D2 is the advising-sheet route. Other science or math credit needs confirmation.
- The core describes K credit for MATH 1113 after qualifying first math credit in MATH 1190. Add only credit officially posted by KSU.
- The Area F science elective uses a separate four-hour lecture and lab from the science choices on the CCSE sheet. Confirm other selections.
- A different 3000- or 4000-level math course needs advising confirmation before replacing a listed math elective.
- The four-hour Area F elective has no exhaustive BSCS list. The advising sheet points to a different Area D lecture and lab. Confirm the choice, especially PHYS 1111 or 1112, before enrollment.
- Revised CCSE sheets apply B to both CSE pairs, list CS 4265, 4267, 4270, 4523 and 4720 as electives, and omit SWE 3843. The original program has no published B rule for CS 1301 or 1302.
- The historical graduation page mentions 123 hours overall. The 120-hour degree excludes university-wide requirements. The Summer 2019 amendment removed those separate requirements retroactively. WELL 1000 may count as a free elective.
- The advising sheet recommends COM 1100 and MATH 1112 or 1113. Check prerequisites before choosing another A2 option.

## 2018-2019

Revision [08c4cfb129d010fe](../data/sources/editions/2018-2019.json). Options include General electives.

Course descriptions checked for 121 of 121 named courses. [Dated entries and page numbers](../data/sources/editions/2018-2019.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2018-2019.csv) covers 2,826 undergraduate entries. The degree has separate online entries for CHIN 1002, CS 4265. The manifest marks 67 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=451). [Archive and checksums](../data/sources/course_hours/2018-2019.json), [PDF pp. 451–934](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=451). Headings without a clear credit entry include CHEM 3701, CS 3223, ENED 4000, FILM 2290, SM 3398, SM 4400, SM 4490.

- [Computer Science B.S. / program requirements through program total / PDF pp. 172–174](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=172) · 2026-12-17 · checked. BSCS admission requires B or higher in CSE 1322 and its lab. The degree specifies MATH 1113 in A2, MATH 1190 in D1, and a matched science sequence in D2.
- [General education / Areas A–E / PDF pp. 100–103](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=100) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2018.pdf) · 2026-12-17 · conflict. The sheet permits MATH 1112 at A2 and shows B for both programming pairs. The BSCS entry names MATH 1113 and places the B admission rule on the second pair.
- [Graduation requirements / PDF p. 54](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=54) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [University-Wide Degree Requirements / PDF p. 98](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=98) · 2026-12-17 · checked. Originally CCSE students were exempt from WELL 1000, which could not count as a free elective. A first-year seminar or learning community was required for full-time first-year entrants with fewer than 15 hours.
- [2016–17 catalog / University-Wide Degree Requirements / Summer 2019 amendment applying to all prior editions](https://catalog.kennesaw.edu/preview_program.php?catoid=29&poid=3491) · 2026-12-18 · checked. KSU discontinued the wellness and first-year requirements retroactively. These courses may count as free electives within the program limit.
- [Grading scale / PDF p. 45](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2018-2019-undergrad-catalog.pdf#page=45) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=38&navoid=3032) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [General Education Council, April 18 / PDF pp. 5–6](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/committees/docs/gened-080918.pdf#page=5) · 2026-12-18 · checked. KSU approved a change from CHNS to CHIN for the same course. Page 4 lists the July 20 review date.
- [USG Council on General Education, July 20 / PDF pp. 2, 4](https://pxl-usgedu.terminalfour.net/prod01/channel_4/media/usg/advisory-committees/minutes/ActionsTakenJuly2018.pdf#page=2) · 2026-12-18 · checked. The council approved CHIN 1002 as a prefix change to an existing three-hour Area B course at KSU.
- [Online BSCS / major electives](https://catalog.kennesaw.edu/preview_program.php?catoid=38&poid=4678&returnto=3040) · 2026-12-18 · conflict. The online degree uses CS 4265. The archived PDF lists CS 4365 on pages 174 and 564. The advising sheet and semester records support the online entry.
- [Online general education / Area B2](https://catalog.kennesaw.edu/preview_program.php?catoid=38&poid=4757) · 2026-12-18 · conflict. The online core uses CHIN 1002 and permits Hebrew sections of FL 1002. PDF page 100 lists both CHNS 1002 and HEBR 1002. Only the Chinese prefix change has a council decision here.

- The catalog assigns two Area D hours to Area F. The CCSE sheet specifies one surplus hour each from D1 and D2. The separate upper-level CS labs remain required.
- The Area F science elective uses a separate four-hour lecture and lab from the science choices on the CCSE sheet. Confirm other selections.
- A different 3000- or 4000-level math course needs advising confirmation before replacing a listed math elective.
- The four-hour Area F elective has no exhaustive BSCS list. The advising sheet points to a different Area D lecture and lab. Confirm the choice, especially PHYS 1111 or 1112, before enrollment.
- KSU removed the separate wellness and first-year requirements in Summer 2019 for all prior editions. WELL 1000 may count as a free elective.
- The online BSCS lists CS 4265 for Big Data Analytics. The advising sheet and all three semester listings agree. If your transcript uses the PDF number CS 4365, ask CCSE to confirm it.
- Area B2 accepts the original CHNS 1002 and its approved new prefix CHIN 1002 for a single three-hour credit. Owl Express uses CHNS in Fall 2018 and CHIN from Spring 2019. Confirm standalone HEBR 1002, which appears only in the PDF list of B2 options.

## 2019-2020

Revision [e4dfe7ff4a86c29c](../data/sources/editions/2019-2020.json). Options include General electives.

Course descriptions checked for 118 of 118 named courses. [Dated entries and page numbers](../data/sources/editions/2019-2020.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2019-2020.csv) covers 2,843 undergraduate entries. All named degree courses appear in that index. The manifest marks 68 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=611). [Archive and checksums](../data/sources/course_hours/2019-2020.json), [PDF pp. 610–1333](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=610). Headings without a clear credit entry include CHEM 3701, CS 3223, ENED 4000, FILM 2290, SM 3398, SM 4400, SM 4490.

- [Computer Science B.S. / program requirements through program total / PDF pp. 247–250](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=247) · 2026-12-17 · checked. BSCS admission requires B or higher in CSE 1322 and its lab. The degree specifies MATH 1113 in A2, MATH 1190 in D1, and a matched science sequence in D2.
- [General education / Areas A–E / PDF pp. 149–153](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=149) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2019-2020.pdf) · 2026-12-17 · conflict. The sheet permits MATH 1112 at A2 and shows B for both programming pairs. The BSCS entry names MATH 1113 and places the B admission rule on the second pair.
- [Graduation requirements / PDF p. 84](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=84) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [Grading scale / PDF p. 70](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2019-2020-undergrad-catalog.pdf#page=70) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / Areas A2, D1, D2, F and upper division](https://catalog.kennesaw.edu/preview_program.php?catoid=44&poid=5173&returnto=3189) · 2026-12-18 · checked. MATH 1113 in A2 and MATH 1190 in D1. D2 requires the matched biology, chemistry or calculus-based physics sequence. Admission requires B in both CSE 1322 components. Major electives include CS 4265.
- [Online general education / Areas A–E and D2 exceptions](https://catalog.kennesaw.edu/preview_program.php?catoid=44&poid=5249) · 2026-12-18 · checked. The science list permits introductory physics. The BSCS degree has a narrower D2 sequence. Students cannot count both introductory and calculus-based physics at the same level. Area B2 lists CHIN 1002.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=44&navoid=3181) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.

- The catalog assigns two Area D hours to Area F. The CCSE sheet specifies one surplus hour each from D1 and D2. The separate upper-level CS labs remain required.
- The Area F science elective uses a separate four-hour lecture and lab from the science choices on the CCSE sheet. Confirm other selections.
- A different 3000- or 4000-level math course needs advising confirmation before replacing a listed math elective.
- The four-hour Area F elective has no exhaustive BSCS list. The advising sheet points to a different Area D lecture and lab. Confirm the choice, especially PHYS 1111 or 1112, before enrollment.

## 2020-2021

Revision [3c713d1c5296c384](../data/sources/editions/2020-2021.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 119 of 119 named courses. [Dated entries and page numbers](../data/sources/editions/2020-2021.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2020-2021.csv) covers 2,895 undergraduate entries. All named degree courses appear in that index. The manifest marks 71 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=640). [Archive and checksums](../data/sources/course_hours/2020-2021.json), [PDF pp. 639–1381](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=639). Headings without a clear credit entry include CHEM 3701, ENED 4000, FILM 2290, SM 3398, SM 4400, SM 4490.

- [Computer Science B.S. / program requirements through program total / PDF pp. 251–256](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=251) · 2026-12-17 · checked. Published progression requires B or higher in all four introductory programming components. Check any later cohort-specific exception with advising.
- [General education / Areas A–E / PDF pp. 128–132](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=128) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2020.pdf) · 2026-12-17 · partial. The degree governs when a recommended sequence differs from the published requirements.
- [Graduation requirements / PDF p. 71](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=71) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [Grading scale / PDF p. 59](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2020-2021-undergrad-catalog.pdf#page=59) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / major-specific math and lab requirements](https://catalog.kennesaw.edu/preview_program.php?catoid=51&poid=5943&returnto=3722) · 2026-12-18 · conflict. A2 requires MATH 1113 or higher. D1 requires MATH 1190 or higher. The archived PDF names only the two courses. The online program requires two approved lab sciences and sets grade B for all four programming components.
- [Online general education / A2 and D1 math, D2 lecture and lab choices](https://catalog.kennesaw.edu/preview_program.php?catoid=51&poid=6018) · 2026-12-18 · conflict. The science note names MATH 1113 in A2, while the online BSCS degree permits higher math. D1 permits MATH 1190 or higher. D2 lists eight science pairs with two physics exclusions.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=51&navoid=3714) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [Grading System / final grades and quality points](https://catalog.kennesaw.edu/content.php?catoid=51&navoid=3700) · 2026-12-18 · checked. The article assigns A through D four through one quality points per hour. D is passing and F earns zero points.
- [Graduation Requirements / ENGL 1101 and 1102, The Campus Writing Requirement](https://catalog.kennesaw.edu/content.php?catoid=51&navoid=3702) · 2026-12-18 · checked. ENGL 1101 and ENGL 1102 require C. The major C minimum also covers lower division major requirements.

- Use two distinct approved laboratory sciences. Overlapping physics sets cannot both count. Each major carryover requires a real surplus.
- Check topics and permissions for research, special topics and internships. No automatic equivalence is inferred from a changed prefix.
- The online BSCS entry allows MATH 1113 or higher in A2 and MATH 1190 or higher in D1. The archived BSCS PDF names only those courses. The core science note agrees with the online D1 rule but names only MATH 1113 in A2. Confirm any higher placement. One course cannot satisfy two consuming slots.

## 2021-2022

Revision [a83f4c5a2ba36873](../data/sources/editions/2021-2022.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 112 of 112 named courses. [Dated entries and page numbers](../data/sources/editions/2021-2022.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2021-2022.csv) covers 3,004 undergraduate entries. All named degree courses appear in that index. The manifest marks 72 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=504). [Archive and checksums](../data/sources/course_hours/2021-2022.json), [PDF pp. 503–1130](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=503). Headings without a clear credit entry include CHEM 3701, ENED 4000, FILM 2290.

- [Computer Science B.S. / program requirements through program total / PDF pp. 122–125](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=122) · 2026-12-17 · checked. Published progression requires B or higher in all four introductory programming components. Check any later cohort-specific exception with advising.
- [General education / Areas A–E / PDF pp. 71–74](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=71) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2021.pdf) · 2026-12-17 · partial. The degree governs when a recommended sequence differs from the published requirements.
- [Graduation requirements / PDF p. 63](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=63) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [Grading scale / PDF p. 53](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2021-2022-undergrad-catalog.pdf#page=53) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / Areas A2, D1 and D2 and the 40-hour major](https://catalog.kennesaw.edu/preview_program.php?catoid=54&poid=6193&returnto=3995) · 2026-12-18 · checked. MATH 1113 or higher in A2 and MATH 1190 or higher in D1. D2 needs two approved four-hour sciences. The major names STAT 2332 and includes one credit each from D1 and D2.
- [Online general education / Areas A–E and science-major conditions](https://catalog.kennesaw.edu/preview_program.php?catoid=54&poid=6268) · 2026-12-18 · checked. The science notes permit higher math in A2 and D1 and require two four-hour lab sciences. The physics exclusions apply to both levels.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=54&navoid=3985) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [Grading System / final grades and quality points](https://catalog.kennesaw.edu/content.php?catoid=54&navoid=3971) · 2026-12-18 · checked. The article assigns A through D four through one quality points per hour. D is passing and F earns zero points.
- [Graduation Requirements / ENGL 1101 and 1102, The Campus Writing Requirement](https://catalog.kennesaw.edu/content.php?catoid=54&navoid=3973) · 2026-12-18 · checked. ENGL 1101 and ENGL 1102 require C. The major C minimum also covers lower division major requirements.

- Use two distinct approved laboratory sciences. Overlapping physics sets cannot both count. Each major carryover requires a real surplus.
- Check topics and permissions for research, special topics and internships. No automatic equivalence is inferred from a changed prefix.

## 2022-2023

Revision [bb840d277047e263](../data/sources/editions/2022-2023.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 112 of 112 named courses. [Dated entries and page numbers](../data/sources/editions/2022-2023.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2022-2023.csv) covers 3,038 undergraduate entries. All named degree courses appear in that index. The manifest marks 74 directed study entries and 14 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=568). 3 entries [exclude STEM majors](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=630). [Archive and checksums](../data/sources/course_hours/2022-2023.json), [PDF pp. 568–1088](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=568). Headings without a clear credit entry include ENED 4000, FILM 2290.

- [Computer Science B.S. / program requirements through program total / PDF pp. 151–155](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=151) · 2026-12-17 · checked. Published progression requires B or higher in all four introductory programming components. Check any later cohort-specific exception with advising.
- [General education / Areas A–E / PDF pp. 92–99](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=92) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2022.pdf) · 2026-12-17 · partial. The degree governs when a recommended sequence differs from the published requirements.
- [Graduation requirements / PDF p. 82](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=82) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [Grading scale / PDF p. 68](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2022-2023-undergrad-catalog.pdf#page=68) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / math and lab requirements and the 40-hour major](https://catalog.kennesaw.edu/preview_program.php?catoid=60&poid=6727&returnto=4533) · 2026-12-18 · conflict. The BSCS program permits MATH 1113 or higher in A2 and MATH 1190 or higher in D1. Use two approved four-hour lab sciences. Confirm the A2 placement because the general education science note names MATH 1113.
- [Online general education / A2, D1 and D2 for science majors](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4670) · 2026-12-18 · conflict. The core science note requires MATH 1113 in A2. The BSCS program also permits higher math. D1 permits MATH 1190 or higher. Eight science pairs and two physics exclusions apply.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4510) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [Grading System / final grades and quality points](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4496) · 2026-12-18 · checked. The article assigns A through D four through one quality points per hour. D is passing and F earns zero points.
- [Graduation Requirements / ENGL 1101 and 1102, The Campus Writing Requirement](https://catalog.kennesaw.edu/content.php?catoid=60&navoid=4498) · 2026-12-18 · checked. ENGL 1101 and ENGL 1102 require C. The major C minimum also covers lower division major requirements.

- Use two distinct approved laboratory sciences. Overlapping physics sets cannot both count. Each major carryover requires a real surplus.
- The BSCS entry permits MATH 1113 or higher for A2. The general science note names MATH 1113. Confirm a higher placement before relying on that option.
- Check topics and permissions for research, special topics and internships. No automatic equivalence is inferred from a changed prefix.
- Some course titles differ between the program or core lists and the course descriptions. The course descriptions supply the display titles for AADS 1102, ENGL 2300, PERS 2700, PHYS 1112L, PHYS 2211L, PHYS 2212L. Match the code and suffix on the official record.

## 2023-2024

Revision [e55aa95a112d7a7c](../data/sources/editions/2023-2024.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 113 of 113 named courses. [Dated entries and page numbers](../data/sources/editions/2023-2024.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2023-2024.csv) covers 3,081 undergraduate entries. All named degree courses appear in that index. The manifest marks 75 directed study entries and 8 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=595). 3 entries [exclude STEM majors](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=675). [Archive and checksums](../data/sources/course_hours/2023-2024.json), [PDF pp. 594–1271](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=594). Headings without a clear credit entry include ENED 4000, FILM 2290.

- [Computer Science B.S. / program requirements through program total / PDF pp. 139–142](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=139) · 2026-12-17 · checked. Published progression requires B or higher in all four introductory programming components. Check any later cohort-specific exception with advising.
- [General education / Areas A–E / PDF pp. 76–83](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=76) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs-2023.pdf) · 2026-12-17 · partial. The degree governs when a recommended sequence differs from the published requirements.
- [Graduation requirements / PDF p. 61](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=61) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [MATH 1179 / course notes / PDF p. 1082](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=1082) · 2026-12-17 · checked. Count at most one of MATH 1179 and MATH 1190. MATH 1189 can complete the MATH 1179 route to Calculus II.
- [Grading scale / PDF p. 52](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2023-2024-undergrad-catalog.pdf#page=52) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online BSCS / math and lab requirements and the 40-hour major](https://catalog.kennesaw.edu/preview_program.php?catoid=68&poid=8282&returnto=5468) · 2026-12-18 · conflict. The BSCS program permits MATH 1113 or higher in A2 and MATH 1179 or higher in D1. Use two approved four-hour lab sciences. Confirm the A2 placement because the general education science note names MATH 1113.
- [Online general education / A2, D1 and D2 for science majors](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5466) · 2026-12-18 · conflict. The core science note requires MATH 1113 in A2. The BSCS program also permits higher math. D1 permits MATH 1179 or higher. Eight science pairs and two physics exclusions apply.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5849) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [3.1 / grading scale](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5844) · 2026-12-18 · checked. The article assigns A through D four through one quality points per hour. D is passing and F earns zero points.
- [5.1 / graduation and 5.11 / campus writing](https://catalog.kennesaw.edu/content.php?catoid=68&navoid=5846) · 2026-12-18 · checked. ENGL 1101 and ENGL 1102 require C. The major C minimum also covers the lower division major requirements in Area F.

- Use two distinct approved laboratory sciences. Overlapping physics sets cannot both count. Each major carryover requires a real surplus.
- The BSCS entry permits MATH 1113 or higher for A2. The general science note names MATH 1113. Confirm a higher placement before relying on that option.
- Check topics and permissions for research, special topics and internships. No automatic equivalence is inferred from a changed prefix.
- MATH 1179 and MATH 1190 cannot both earn credit. Check the MATH 1179 plus MATH 1189 route before planning Calculus II.
- Some course titles differ between the program or core lists and the course descriptions. The course descriptions supply the display titles for BIOL 1108, BIOL 1108L, BLCK 1102, FL 1002, MATH 1179, PERS 2700, PHYS 1112L, PHYS 2211L. Match the code and suffix on the official record.

## 2024-2025

Revision [a65e584d72c93444](../data/sources/editions/2024-2025.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 126 of 126 named courses. [Dated entries and page numbers](../data/sources/editions/2024-2025.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2024-2025.csv) covers 3,105 undergraduate entries. All named degree courses appear in that index. The manifest marks 75 directed study entries and 8 [BBA elective restrictions](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=722). 3 entries [exclude STEM majors](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=811). [Archive and checksums](../data/sources/course_hours/2024-2025.json), [PDF pp. 721–1538](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=721). Headings without a clear credit entry include FILM 2290.

- [Computer Science B.S. / program requirements through program total / PDF pp. 162–166](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=162) · 2026-12-17 · checked. Published progression requires B or higher in all four introductory programming components. Check any later cohort-specific exception with advising.
- [Core IMPACTS / I, M, P, A, C, T and S / PDF pp. 90–98](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=90) · 2026-12-17 · checked. 42 applied core hours. Science and math choices are restricted by the program and science-major instructions.
- [CCSE curriculum sheet / general education and major](https://campus.kennesaw.edu/colleges-departments/ccse/advising/resources/docs/curriculum-sheets/bscs_2024.pdf) · 2026-12-17 · partial. The degree governs when a recommended sequence differs from the published requirements.
- [Graduation requirements / PDF p. 73](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=73) · 2026-12-17 · checked. The archived policy confirms C in both compositions, the major and lower-division major or field courses. Current graduation checks are separate.
- [MATH 1179 / course notes / PDF p. 1314](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=1314) · 2026-12-17 · checked. Count at most one of MATH 1179 and MATH 1190. MATH 1189 can complete the MATH 1179 route to Calculus II. The course notes advise CS students against MATH 1179 even though the degree page includes it in the applied math guidance.
- [Online BSCS / progression, degree blocks and concentrations](https://catalog.kennesaw.edu/preview_program.php?catoid=72&poid=9573&returnto=6894) · 2026-12-18 · conflict. The named courses, CSE 3801 and all four B conditions agree. The degree page recommends math and two four-hour sciences. The PDF requires them.
- [Grading scale / PDF p. 63](https://campus.kennesaw.edu/faculty-staff/academic-affairs/curriculum-instruction-assessment/academic-program-planning-development/docs/2024-2025-undergrad-catalog.pdf#page=63) · 2026-12-17 · checked. D is a passing grade. Apply higher English composition, major, field and progression minimums separately. Check approved transfer equivalencies and prerequisites before enrollment.
- [Online Core IMPACTS / M, Applied Math and Natural Sciences](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6731) · 2026-12-18 · conflict. The online core recommends MATH 1113 or higher and MATH 1179 or higher for science majors. The PDF requires those minima. Both versions specify two four-hour course pairs from the eight science and engineering rows, with both physics exclusions.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6885) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [3.1 / grading scale](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6880) · 2026-12-18 · checked. The article assigns A through D four through one quality points per hour. D is passing and F earns zero points.
- [5.1 / graduation and 5.11 / campus writing](https://catalog.kennesaw.edu/content.php?catoid=72&navoid=6882) · 2026-12-18 · checked. ENGL 1101 and ENGL 1102 require C. The major C minimum also covers the Core Field Requirements.

- Use two distinct approved laboratory sciences. Overlapping physics sets cannot both count. Each major carryover requires a real surplus.
- The online BSCS entry, archive PDF, course description and CCSE sheet all list CSE 3801. Verify a different prefix with advising. The C field minimum and B progression rule are separate checks.
- Check topics and permissions for research, special topics and internships. No automatic equivalence is inferred from a changed prefix.
- MATH 1179 and MATH 1190 cannot both earn credit. Check the MATH 1179 plus MATH 1189 route before planning Calculus II.
- Both the online BSCS and Core IMPACTS articles say science majors “should” take MATH 1113 or higher and MATH 1179 or higher. Both archived PDF entries say “must”. This audit uses the shared math options and flags the other choices for confirmation. Both versions of Core IMPACTS direct science majors to select two four-hour lab pairs from the science and engineering table.
- The BSCS page includes MATH 1179, but its course entry cautions against it for CS. MATH 1190 leads directly to Calculus II. If you already earned MATH 1179, ask about the MATH 1189 bridge.

## 2025-2026

Revision [52e6eed25484bea1](../data/sources/editions/2025-2026.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 144 of 144 named courses. [Dated entries and page numbers](../data/sources/editions/2025-2026.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [additional course pages](../data/sources/course_hours/2025-2026.pages.json) cover 6 entries outside the degree lists. These include 2 directed studies, 0 BBA restrictions, 0 STEM exclusions, 0 zero-hour options and 1 conditional repeat rules. Confirm unlisted credit with KSU.

- [Computer Science, B.S. / Admission, progression and program course requirements](https://catalog.kennesaw.edu/preview_program.php?catoid=79&poid=10777&returnto=8280) · 2026-12-17 · checked. The published field and progression rules require B grades in both programming lectures and labs. Confirm any documented exception with advising.
- [General Education Core IMPACTS / I, M, P, A, C, T and S](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8105) · 2026-12-17 · checked. 42 hours across seven areas. A course can apply only once.
- [BSCS advising sheet / core and major](https://www.kennesaw.edu/ccse/advising/resources/docs/curriculum-sheets/bscs-2025.pdf) · 2026-12-17 · partial. Cross-check only. The published degree controls.
- [Graduation requirements §§5.1 and 5.11](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8256) · 2026-12-18 · checked. A C or higher is required for both English compositions and for courses in the major and core field. The program publishes additional B requirements for the four programming components.
- [Grading System §3.1 / Final Grades](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8254) · 2026-12-18 · checked. D passes under the grading scale. Apply the higher composition, field, major and programming rules separately.
- [MATH 1179 / course notes](https://catalog.kennesaw.edu/preview_course.php?catoid=79&coid=129278) · 2026-12-18 · checked. Count at most one of MATH 1179 and MATH 1190. MATH 1189 can complete the MATH 1179 route to Calculus II. The course notes advise CS students against MATH 1179 even though the degree page includes it in the applied math guidance.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=79&navoid=8259) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.

- A three-hour math course or a seven-hour science block can satisfy the core without generating its major carryover. Confirm any replacement for missing surplus.
- Only documented substitutions can change course identity. A shared number is insufficient.
- Confirm special topics, research and internship approval. CS 4491 and CSE 4983 require concentration-specific work when applied to a concentration.
- The program’s university electives section separately specifies D and a cumulative GPA of 2.00.
- MATH 1179 and MATH 1190 cannot both earn credit. Check the MATH 1179 plus MATH 1189 route before planning Calculus II.
- KSU recommends MATH 1113 or higher for mathematics and MATH 1179 or higher for applied mathematics.
- The program recommends two four-hour labs in biology, chemistry or physics. Confirm alternative science choices with advising.
- The BSCS page includes MATH 1179, but its course entry cautions against it for CS. MATH 1190 leads directly to Calculus II. If you already earned MATH 1179, ask about the MATH 1189 bridge.

## 2026-2027

Revision [e0142c0a83442132](../data/sources/editions/2026-2027.json). Options include General electives, Artificial Intelligence, Data Science, Cyber and Network Security.

Course descriptions checked for 158 of 158 named courses. [Dated entries and page numbers](../data/sources/editions/2026-2027.json) appear under `course_details`. The description supplies the display title when a list uses different wording.

The [wider credit index](../data/sources/course_hours/2026-2027.csv) covers 3,159 undergraduate entries. All named degree courses appear in that index. The manifest marks 76 directed study entries and 8 [BBA elective restrictions](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=648). 3 entries [exclude STEM majors](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=746). [Archive and checksums](../data/sources/course_hours/2026-2027.json), [PDF pp. 638–1577](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=638). Headings without a clear credit entry include FILM 2290.

- [Computer Science, B.S. / Admission, progression and program course requirements](https://catalog.kennesaw.edu/preview_program.php?catoid=84&poid=11680&returnto=9371) · 2026-12-17 · checked. The program lists no special B progression condition. The current university C floor applies to field and major courses.
- [General Education Core IMPACTS / I, M, P, A, C, T and S](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9311) · 2026-12-17 · checked. 42 hours across seven areas. A course can apply only once.
- [Recommended IMPACTS courses](https://campus.kennesaw.edu/current-students/academics/academic-advising/explore-majors/computer-science.php) · 2026-12-17 · partial. Cross-check only. The published degree controls.
- [MATH 1179 / course notes / PDF p. 1261](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=1261) · 2026-12-18 · checked. Count at most one of MATH 1179 and MATH 1190. MATH 1189 can complete the MATH 1179 route to Calculus II. The course notes advise CS students against MATH 1179 even though the degree page includes it in the applied math guidance.
- [Core IMPACTS, BSCS and course descriptions / PDF pp. 109–117, 172–176 and individual entries](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=109) · 2026-12-18 · checked. The university archive confirms all named BSCS course hours, including ARAB and ASL. The Applied Math recommendation in the degree differs from the caution for CS majors in MATH 1179.
- [KSU eCore courses / Course equivalencies](https://www.kennesaw.edu/ecore/courses.php) · 2026-12-18 · checked. KSU links to the USG table. Check the agreement dates, exact posting and program use with your advisor. A shared title does not establish a substitution.
- [eCore at KSU / PDF pp. 118–119](https://soar.kennesaw.edu/bitstreams/b9a4fa55-2e2e-4318-8ec9-7f2d8c008a61/download#page=118) · 2026-12-18 · checked. CSCI 1301K, GEOL 1121K, SPAN 2001 and SPAN 2002 earn elective credit only through eCore. The calendar is separate from KSU’s.
- [Academic policies / contents](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9340) · 2026-12-18 · checked. Verified the undergraduate policy index and graduation section for this edition. Grade thresholds have separate sources.
- [Grading §§3.1–3.3, 3.7](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9271) · 2026-12-17 · checked. Keep posted grades, institutional repeat treatment and cumulative attempts distinct. Re-enrollment cannot clear an incomplete.
- [Program Requirements and Graduation §§5.1–5.6, 5.9, 5.11](https://catalog.kennesaw.edu/content.php?catoid=84&navoid=9273) · 2026-12-17 · checked. University GPA, residence, upper division credit, grade floors, writing, continuous enrollment, duplicate credit and legislation. The July 2018 USG council decision (pp. 2 and 4) changes the prefix on the existing Chinese course. Apply §5.6 once across the two codes.

- A three-hour math course or a seven-hour science block can satisfy the core without generating its major carryover. Confirm any replacement for missing surplus.
- Only documented substitutions can change course identity. A shared number is insufficient.
- Confirm special topics, research and internship approval. CS 4491 and CSE 4983 require concentration-specific work when applied to a concentration.
- The program’s university electives section separately specifies D and a cumulative GPA of 2.00.
- MATH 1179 and MATH 1190 cannot both earn credit. Check the MATH 1179 plus MATH 1189 route before planning Calculus II.
- KSU recommends MATH 1113 or higher for mathematics and MATH 1179 or higher for applied mathematics.
- The program recommends two four-hour labs in biology, chemistry or physics. Confirm alternative science choices with advising.
- The BSCS page includes MATH 1179, but its course entry cautions against it for CS. MATH 1190 leads directly to Calculus II. If you already earned MATH 1179, ask about the MATH 1189 bridge.

## Adjacent changes

For lists, the two sides are removed and added choices. See Compare in the app for every individual sequence and course title. Every inferred prefix lead needs verification.

### 2016-2017 → 2017-2018

- Removed from the lists · CS 4472
- Added to the lists · HEBR 1002
- **CS 3501 · course**. Computer Organization, Architecture, and Communications · 4 credits → Computer Organization and Architecture · 4 credits
- **Laboratory science surplus · candidates**. PHYS 1112L → —
- **Area B2 · Institutional option · candidates**. — → HEBR 1002
- **Area D2 · Lab sciences · candidates**. PHYS 1111, PHYS 1111L, PHYS 1112, PHYS 1112L → —
- **Area D2 · Lab sciences · sequence**. 1 combinations → 0 combinations
- **CS 3501 · Computer Organization and Architecture · rule**. CS 3501 · Computer Organization, Architecture, and Communications · major · required course · 4 hours · minimum grade C → CS 3501 · Computer Organization and Architecture · major · required course · 4 hours · minimum grade C
- **Major electives · general · candidates**. CS 4472 → —

### 2017-2018 → 2018-2019

- Removed from the lists · CS 1301, CS 1302, CS 3304, CS 3501, CS 4305, MATH 1101, MATH 1111, MATH 1112, SWE 3843
- Added to the lists · CHIN 1002, CS 3305, CS 3305L, CS 3503, CS 3503L, CS 4265, CS 4267, CS 4270, CS 4365, CS 4523, CSE 1321, CSE 1321L, CSE 1322, CSE 1322L, LDRS 2300, SWE 3313
- **B progression requirement · progression**. — → CSE 1322, CSE 1322L
- **Cannot count together · exclusions**. — → CHIN 1002 + CHNS 1002
- **CS 4732 · course**. Digital Image Processing · 3 credits → Machine Vision · 3 credits
- **RELS 1102 · course**. Understanding Religious Studies · 3 credits → Introduction to Religion · 3 credits
- **Mathematics surplus · candidates**. MATH 2202 → —
- **Area D1 · Applied mathematics · rule**. Area D1 · Applied mathematics · core · choose one · 3 hours · minimum grade D → Area D1 · Applied mathematics · core · required course · 3 hours · minimum grade D
- **Area D1 · Applied mathematics · candidates**. MATH 2202 → —
- **Area B2 · Institutional option · candidates**. HEBR 1002 → CHIN 1002, LDRS 2300
- **Area A2 · Mathematics and quantitative skills · rule**. Area A2 · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D → Area A2 · Mathematics and quantitative skills · core · required course · 3 hours · minimum grade D
- **Area A2 · Mathematics and quantitative skills · candidates**. MATH 1101, MATH 1111, MATH 1112, MATH 1190 → —
- **CS 1301 · Programming Principles I · rule**. CS 1301 · Programming Principles I · field · required course · 4 hours · minimum grade C → —
- **CS 1301 · Programming Principles I · candidates**. CS 1301 → —
- **CS 1302 · Programming Principles II · rule**. CS 1302 · Programming Principles II · field · required course · 4 hours · minimum grade C → —
- **CS 1302 · Programming Principles II · candidates**. CS 1302 → —
- **CSE 1321 · Programming and Problem Solving I · rule**. — → CSE 1321 · Programming and Problem Solving I · field · required course · 3 hours · minimum grade C
- **CSE 1321 · Programming and Problem Solving I · candidates**. — → CSE 1321
- **CSE 1321L · Programming and Problem Solving I Laboratory · rule**. — → CSE 1321L · Programming and Problem Solving I Laboratory · field · required course · 1 hour · minimum grade C
- **CSE 1321L · Programming and Problem Solving I Laboratory · candidates**. — → CSE 1321L
- **CSE 1322 · Programming and Problem Solving II · rule**. — → CSE 1322 · Programming and Problem Solving II · field · required course · 3 hours · minimum grade B
- **CSE 1322 · Programming and Problem Solving II · candidates**. — → CSE 1322
- **CSE 1322L · Programming and Problem Solving II Laboratory · rule**. — → CSE 1322L · Programming and Problem Solving II Laboratory · field · required course · 1 hour · minimum grade B
- **CSE 1322L · Programming and Problem Solving II Laboratory · candidates**. — → CSE 1322L
- **CS 3304 · Data Structures · rule**. CS 3304 · Data Structures · major · required course · 4 hours · minimum grade C → —
- **CS 3304 · Data Structures · candidates**. CS 3304 → —
- **CS 3305 · Data Structures · rule**. — → CS 3305 · Data Structures · major · required course · 3 hours · minimum grade C
- **CS 3305 · Data Structures · candidates**. — → CS 3305
- **CS 3305L · Data Structures Lab · rule**. — → CS 3305L · Data Structures Lab · major · required course · 1 hour · minimum grade C
- **CS 3305L · Data Structures Lab · candidates**. — → CS 3305L
- **CS 3501 · Computer Organization and Architecture · rule**. CS 3501 · Computer Organization and Architecture · major · required course · 4 hours · minimum grade C → —
- **CS 3501 · Computer Organization and Architecture · candidates**. CS 3501 → —
- **CS 3503 · Computer Organization and Architecture · rule**. — → CS 3503 · Computer Organization and Architecture · major · required course · 3 hours · minimum grade C
- **CS 3503 · Computer Organization and Architecture · candidates**. — → CS 3503
- **CS 3503L · Computer Organization and Architecture Lab · rule**. — → CS 3503L · Computer Organization and Architecture Lab · major · required course · 1 hour · minimum grade C
- **CS 3503L · Computer Organization and Architecture Lab · candidates**. — → CS 3503L
- **CS 4305 · Software Engineering · rule**. CS 4305 · Software Engineering · major · required course · 3 hours · minimum grade C → —
- **CS 4305 · Software Engineering · candidates**. CS 4305 → —
- **SWE 3313 · Introduction to Software Engineering · rule**. — → SWE 3313 · Introduction to Software Engineering · major · required course · 3 hours · minimum grade C
- **SWE 3313 · Introduction to Software Engineering · candidates**. — → SWE 3313
- **Major electives · general · candidates**. SWE 3843 → CS 4265, CS 4267, CS 4270, CS 4504, CS 4523, CS 4720
- **Shared number only. Equivalence unconfirmed. · prefix**. HEBR 1002 → CHIN 1002

### 2018-2019 → 2019-2020

- Removed from the lists · CHNS 1002, CS 4365, HEBR 1002
- **Cannot count together · exclusions**. CHIN 1002 + CHNS 1002 → —
- **Area B2 · Institutional option · candidates**. CHNS 1002 → —

### 2019-2020 → 2020-2021

- Removed from the lists · CGDD 4203, CS 3305L, CS 3503L, CS 4242, CS 4270, CS 4322, CS 4400, CS 4512, CS 4514, CS 4523, CS 4632, CS 4712, CS 4720, ECON 2100, MATH 3261, MATH 3272, MATH 3332
- Added to the lists · CS 3622, CS 3626, CS 3642, CS 4277, CS 4422, CS 4492, CS 4626, CS 4742, CSE 4983, ECON 2106, IT 4823, IT 4833, IT 4843, IT 4853, IT 4883, MATH 2332, PERS 2700, PHIL 2010
- **B progression requirement · progression**. — → CSE 1321, CSE 1321L
- **CHEM 1211 · course**. General Chemistry I · 3 credits → Principles of Chemistry I · 3 credits
- **CHEM 1211L · course**. General Chemistry I Laboratory · 1 credit → Principles of Chemistry Laboratory I · 1 credit
- **CHEM 1212 · course**. General Chemistry II · 3 credits → Principles of Chemistry II · 3 credits
- **CHEM 1212L · course**. General Chemistry II Laboratory · 1 credit → Principles of Chemistry Laboratory II · 1 credit
- **CS 4504 · course**. Distributed Computing · 3 credits → Parallel and Distributed Computing · 3 credits
- **CS 4612 · course**. Secure Software Development · 3 credits → Software Security · 3 credits
- **SWE 4633 · course**. Component-Based Software Development · 3 credits → Cloud Software Development · 3 credits
- **Additional hours · group**. 12 → 0
- **Major hours · group**. 31 → 40
- **MATH 2345 · Discrete Mathematics · rule**. MATH 2345 · Discrete Mathematics · additional · required course · 3 hours · minimum grade C → —
- **MATH 2345 · Discrete Mathematics · candidates**. MATH 2345 → —
- **MATH 3332 · Probability and Inference · rule**. MATH 3332 · Probability and Inference · additional · required course · 3 hours · minimum grade C → —
- **MATH 3332 · Probability and Inference · candidates**. MATH 3332 → —
- **TCOM 2010 · Technical Writing · rule**. TCOM 2010 · Technical Writing · additional · required course · 3 hours · minimum grade C → —
- **TCOM 2010 · Technical Writing · candidates**. TCOM 2010 → —
- **Upper-division mathematics · rule**. Upper-division mathematics · additional · choose one · 3 hours · minimum grade C → —
- **Upper-division mathematics · candidates**. MATH 3260, MATH 3261, MATH 3272 → —
- **Mathematics surplus · rule**. Mathematics surplus · field · carryover · 1 hour · minimum grade C · from core.applied → Mathematics surplus · major · carryover · 1 hour · minimum grade C · from core.applied
- **Mathematics surplus · candidates**. — → MATH 2202
- **Laboratory science surplus · rule**. Laboratory science surplus · field · carryover · 1 hour · minimum grade C · from core.science → Laboratory science surplus · major · carryover · 1 hour · minimum grade C · from core.science
- **Laboratory science surplus · candidates**. — → BIOL 1107L, CHEM 1211L, PHYS 1111L, PHYS 1112L, PHYS 2211L
- **Area D1 · Applied mathematics · rule**. Area D1 · Applied mathematics · core · required course · 3 hours · minimum grade D → Area D1 · Applied mathematics · core · choose one · 3 hours · minimum grade D
- **Area D1 · Applied mathematics · candidates**. — → MATH 2202
- **Area B2 · Institutional option · candidates**. — → PERS 2700
- **Area C1 · Humanities · candidates**. — → PHIL 2010
- **Area A2 · Mathematics and quantitative skills · rule**. Area A2 · Mathematics and quantitative skills · core · required course · 3 hours · minimum grade D → Area A2 · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D
- **Area A2 · Mathematics and quantitative skills · candidates**. — → MATH 1190
- **Area D2 · Lab sciences · candidates**. — → PHYS 1111, PHYS 1111L, PHYS 1112, PHYS 1112L
- **Area D2 · Lab sciences · sequence**. 0 combinations → 23 combinations
- **Area E4 · Social sciences · candidates**. ECON 2100 → ECON 2106
- **CSE 1321 · Programming and Problem Solving I · rule**. CSE 1321 · Programming and Problem Solving I · field · required course · 3 hours · minimum grade C → CSE 1321 · Programming and Problem Solving I · field · required course · 3 hours · minimum grade B
- **CSE 1321L · Programming and Problem Solving I Laboratory · rule**. CSE 1321L · Programming and Problem Solving I Laboratory · field · required course · 1 hour · minimum grade C → CSE 1321L · Programming and Problem Solving I Laboratory · field · required course · 1 hour · minimum grade B
- **MATH 2345 · Discrete Mathematics · rule**. — → MATH 2345 · Discrete Mathematics · field · required course · 3 hours · minimum grade C
- **MATH 2345 · Discrete Mathematics · candidates**. — → MATH 2345
- **TCOM 2010 · Technical Writing · rule**. — → TCOM 2010 · Technical Writing · field · required course · 3 hours · minimum grade C
- **TCOM 2010 · Technical Writing · candidates**. — → TCOM 2010
- **Additional science elective · rule**. Additional science elective · field · sequence · 4 hours · minimum grade C → —
- **Additional science elective · candidates**. BIOL 1107, BIOL 1107L, BIOL 1108, BIOL 1108L, CHEM 1211, CHEM 1211L, CHEM 1212, CHEM 1212L, PHYS 1111, PHYS 1111L, PHYS 1112, PHYS 1112L, PHYS 2211, PHYS 2211L, PHYS 2212, PHYS 2212L → —
- **Additional science elective · sequence**. 8 combinations → 0 combinations
- **CS 3305L · Data Structures Lab · rule**. CS 3305L · Data Structures Lab · major · required course · 1 hour · minimum grade C → —
- **CS 3305L · Data Structures Lab · candidates**. CS 3305L → —
- **CS 3503L · Computer Organization and Architecture Lab · rule**. CS 3503L · Computer Organization and Architecture Lab · major · required course · 1 hour · minimum grade C → —
- **CS 3503L · Computer Organization and Architecture Lab · candidates**. CS 3503L → —
- **CS 3622 · Fundamentals of Data Communications · rule**. — → CS 3622 · Fundamentals of Data Communications · major · required course · 3 hours · minimum grade C
- **CS 3622 · Fundamentals of Data Communications · candidates**. — → CS 3622
- **CS 4504 · Parallel and Distributed Computing · rule**. — → CS 4504 · Parallel and Distributed Computing · major · required course · 3 hours · minimum grade C
- **CS 4504 · Parallel and Distributed Computing · candidates**. — → CS 4504
- **MATH 2332 · Probability and Data Analysis · rule**. — → MATH 2332 · Probability and Data Analysis · major · required course · 3 hours · minimum grade C
- **MATH 2332 · Probability and Data Analysis · candidates**. — → MATH 2332
- **MATH 3260 · Linear Algebra I · rule**. — → MATH 3260 · Linear Algebra I · major · required course · 3 hours · minimum grade C
- **MATH 3260 · Linear Algebra I · candidates**. — → MATH 3260
- **Major course choice · rule**. Major course choice · major · choose one · 3 hours · minimum grade C → —
- **Major course choice · candidates**. CS 4504, CS 4720 → —
- **Artificial Intelligence · ai · pathway**. — → Available
- **Electives hours · ai · group**. 0 → 15
- **CS 3642 · Artificial Intelligence · ai · rule**. — → CS 3642 · Artificial Intelligence · electives · required course · 3 hours · minimum grade C
- **CS 3642 · Artificial Intelligence · ai · candidates**. — → CS 3642
- **CS 4267 · Machine Learning · ai · rule**. — → CS 4267 · Machine Learning · electives · required course · 3 hours · minimum grade C
- **CS 4267 · Machine Learning · ai · candidates**. — → CS 4267
- **CS 4732 · Machine Vision · ai · rule**. — → CS 4732 · Machine Vision · electives · required course · 3 hours · minimum grade C
- **CS 4732 · Machine Vision · ai · candidates**. — → CS 4732
- **CS 4742 · Natural Language Processing · ai · rule**. — → CS 4742 · Natural Language Processing · electives · required course · 3 hours · minimum grade C
- **CS 4742 · Natural Language Processing · ai · candidates**. — → CS 4742
- **Concentration elective · ai · rule**. — → Concentration elective · electives · choose one · 3 hours · minimum grade C · pathway topic required for CS 4491, CSE 4983
- **Concentration elective · ai · candidates**. — → CS 4277, CS 4491, CS 4492, CSE 4983
- **Cyber and Network Security · cyber · pathway**. — → Available
- **Electives hours · cyber · group**. 0 → 15
- **CS 3626 · Cryptography · cyber · rule**. — → CS 3626 · Cryptography · electives · required course · 3 hours · minimum grade C
- **CS 3626 · Cryptography · cyber · candidates**. — → CS 3626
- **CS 4612 · Software Security · cyber · rule**. — → CS 4612 · Software Security · electives · required course · 3 hours · minimum grade C
- **CS 4612 · Software Security · cyber · candidates**. — → CS 4612
- **CS 4622 · Computer Networks · cyber · rule**. — → CS 4622 · Computer Networks · electives · required course · 3 hours · minimum grade C
- **CS 4622 · Computer Networks · cyber · candidates**. — → CS 4622
- **CS 4626 · Computer and Network Security · cyber · rule**. — → CS 4626 · Computer and Network Security · electives · required course · 3 hours · minimum grade C
- **CS 4626 · Computer and Network Security · cyber · candidates**. — → CS 4626
- **Concentration elective · cyber · rule**. — → Concentration elective · electives · choose one · 3 hours · minimum grade C · pathway topic required for CS 4491, CSE 4983
- **Concentration elective · cyber · candidates**. — → CS 4491, CS 4492, CSE 4983, IT 4823, IT 4833, IT 4843, IT 4853, IT 4883
- **Data Science · data · pathway**. — → Available
- **Electives hours · data · group**. 0 → 15
- **CS 4265 · Big Data Analytics · data · rule**. — → CS 4265 · Big Data Analytics · electives · required course · 3 hours · minimum grade C
- **CS 4265 · Big Data Analytics · data · candidates**. — → CS 4265
- **CS 4412 · Data Mining · data · rule**. — → CS 4412 · Data Mining · electives · required course · 3 hours · minimum grade C
- **CS 4412 · Data Mining · data · candidates**. — → CS 4412
- **CS 4422 · Information Retrieval · data · rule**. — → CS 4422 · Information Retrieval · electives · required course · 3 hours · minimum grade C
- **CS 4422 · Information Retrieval · data · candidates**. — → CS 4422
- **CS 4522 · HPC & Parallel Programming · data · rule**. — → CS 4522 · HPC & Parallel Programming · electives · required course · 3 hours · minimum grade C
- **CS 4522 · HPC & Parallel Programming · data · candidates**. — → CS 4522
- **Concentration elective · data · rule**. — → Concentration elective · electives · choose one · 3 hours · minimum grade C · pathway topic required for CS 4491, CSE 4983
- **Concentration elective · data · candidates**. — → CS 4491, CS 4492, CS 4524, CS 4722, CSE 4983
- **Electives hours · general · group**. 12 → 15
- **Major electives · general · rule**. Major electives · electives · credits from eligible courses · 12 hours · minimum grade C · 4 courses → Major electives · electives · credits from eligible courses · 15 hours · minimum grade C · at least 9 upper-level CS hours · at most 6 other hours
- **Major electives · general · candidates**. CGDD 4203, CS 4242, CS 4265, CS 4267, CS 4270, CS 4322, CS 4400, CS 4412, CS 4491, CS 4504, CS 4512, CS 4514, CS 4522, CS 4523, CS 4524, CS 4612, CS 4622, CS 4632, CS 4712, CS 4720, CS 4722, CS 4732 → CSE 4983

### 2020-2021 → 2021-2022

- Removed from the lists · ENGL 2111, ENGL 2112, ENGL 2121, ENGL 2122, ENGL 2131, ENGL 2132, MATH 2332, PHIL 2200
- Added to the lists · STAT 2332
- **Area B2 · Institutional option · candidates**. PHIL 2200 → —
- **Area C1 · Humanities · candidates**. ENGL 2111, ENGL 2112, ENGL 2121, ENGL 2122, ENGL 2131, ENGL 2132 → —
- **MATH 2332 · Probability and Data Analysis · rule**. MATH 2332 · Probability and Data Analysis · major · required course · 3 hours · minimum grade C → —
- **MATH 2332 · Probability and Data Analysis · candidates**. MATH 2332 → —
- **STAT 2332 · Probability and Data Analysis · rule**. — → STAT 2332 · Probability and Data Analysis · major · required course · 3 hours · minimum grade C
- **STAT 2332 · Probability and Data Analysis · candidates**. — → STAT 2332
- **Shared number only. Equivalence unconfirmed. · prefix**. MATH 2332 → STAT 2332

### 2021-2022 → 2022-2023

- Removed from the lists · COM 1100, JPN 1002
- Added to the lists · COMM 1100, JAPN 1002
- **BIOL 1107 · course**. Biological Principles I · 3 credits → Principles of Biology I · 3 credits
- **BIOL 1107L · course**. Biological Principles I Laboratory · 1 credit → Principles of Biology I Laboratory · 1 credit
- **CHIN 1002 · course**. Introduction to Chinese Language and Culture II · 3 credits → Elementary Chinese II · 3 credits
- **ENGL 1101 · course**. Composition I · 3 credits → English Composition I · 3 credits
- **ENGL 1102 · course**. Composition II · 3 credits → English Composition II · 3 credits
- **FL 1002 · course**. Introduction to Foreign Language and Culture II · 3 credits → Elementary Foreign Language and Culture II · 3 credits
- **FREN 1002 · course**. Introduction to French Language and Culture II · 3 credits → Elementary French II · 3 credits
- **GRMN 1002 · course**. Introduction to German Language and Culture II · 3 credits → Elementary German II · 3 credits
- **HIST 1100 · course**. Introduction to World History · 3 credits → Survey of World History · 3 credits
- **HIST 1111 · course**. Pre-Modern World History · 3 credits → Survey of World History I · 3 credits
- **HIST 1112 · course**. Modern World History · 3 credits → Survey of World History II · 3 credits
- **HIST 2111 · course**. United States History to 1877 · 3 credits → Survey of U.S. History I · 3 credits
- **HIST 2112 · course**. United States History Since 1877 · 3 credits → Survey of U.S. History II · 3 credits
- **ITAL 1002 · course**. Introduction to Italian Language and Culture II · 3 credits → Elementary Italian II · 3 credits
- **KOR 1002 · course**. Introduction to Korean Language and Culture II · 3 credits → Elementary Korean II · 3 credits
- **LATN 1002 · course**. Introduction to Latin Language and Culture II · 3 credits → Elementary Latin II · 3 credits
- **PORT 1002 · course**. Introduction to Portuguese Language and Lusophone Cultures II · 3 credits → Elementary Portuguese II · 3 credits
- **RUSS 1002 · course**. Introduction to Russian Language and Culture II · 3 credits → Elementary Russian II · 3 credits
- **SPAN 1002 · course**. Introduction to Spanish Language and Culture II · 3 credits → Elementary Spanish II · 3 credits
- **Area B2 · Institutional option · candidates**. COM 1100, JPN 1002 → COMM 1100, JAPN 1002
- **Shared number only. Equivalence unconfirmed. · prefix**. COM 1100 → COMM 1100
- **Shared number only. Equivalence unconfirmed. · prefix**. JPN 1002 → JAPN 1002

### 2022-2023 → 2023-2024

- Removed from the lists · AADS 1102, ENGL 2300
- Added to the lists · BLCK 1102, ENGL 2140, MATH 1179
- **Cannot count together · exclusions**. — → MATH 1179 + MATH 1190
- **BIOL 1108 · course**. Biological Principles II · 3 credits → Principles of Biology II · 3 credits
- **BIOL 1108L · course**. Biological Principles II Laboratory · 1 credit → Principles of Biology II Laboratory · 1 credit
- **FL 1002 · course**. Elementary Foreign Language and Culture II · 3 credits → Elementary Foreign Language II · 3 credits
- **Mathematics surplus · candidates**. — → MATH 1179
- **Area D1 · Applied mathematics · candidates**. — → MATH 1179
- **Area B2 · Institutional option · candidates**. AADS 1102 → BLCK 1102
- **Area C1 · Humanities · candidates**. ENGL 2300 → ENGL 2140
- **Shared number only. Equivalence unconfirmed. · prefix**. AADS 1102 → BLCK 1102

### 2023-2024 → 2024-2025

- Removed from the lists · FL 1002, PERS 2700
- Added to the lists · CHIN 1001, FREN 1001, GRMN 1001, HEBR 1001, HEBR 1002, ISD 2700, ITAL 1001, JAPN 1001, KOR 1001, LATN 1001, PORT 1001, RUSS 1001, SPAN 1001, WLC 1002, WLC 2209
- **General education · framework**. Areas A through E → Core IMPACTS
- **MATH 1179 · course**. Calculus for Life Sciences · 4 credits → Calculus I for Life Sciences · 4 credits
- **T · Applied mathematics · rule**. Area D1 · Applied mathematics · core · choose one · 3 hours · minimum grade D → T · Applied mathematics · core · choose one · 3 hours · minimum grade D
- **A · Fine arts · rule**. Area C2 · Fine arts · core · choose one · 3 hours · minimum grade D → A · Fine arts · core · choose one · 3 hours · minimum grade D
- **I · Critical thinking 2 · rule**. Area B2 · Institutional option · core · choose one · 3 hours · minimum grade D → I · Critical thinking 2 · core · choose one · 3 hours · minimum grade D
- **I · Critical thinking 2 · candidates**. CHIN 1002, FL 1002, FREN 1002, GRMN 1002, ITAL 1002, JAPN 1002, KOR 1002, LATN 1002, PERS 2700, PORT 1002, RUSS 1002, SPAN 1002 → ISD 2700
- **P · American government · rule**. Area E1 · American government · core · required course · 3 hours · minimum grade D → P · American government · core · required course · 3 hours · minimum grade D
- **C · Composition I · rule**. Area A1 · Composition I · core · required course · 3 hours · minimum grade C → C · Composition I · core · required course · 3 hours · minimum grade C
- **C · Composition II · rule**. Area A1 · Composition II · core · required course · 3 hours · minimum grade C → C · Composition II · core · required course · 3 hours · minimum grade C
- **A · Humanities · rule**. Area C1 · Humanities · core · choose one · 3 hours · minimum grade D → A · Humanities · core · choose one · 3 hours · minimum grade D
- **A · Humanities · candidates**. — → CHIN 1001, CHIN 1002, FREN 1001, FREN 1002, GRMN 1001, GRMN 1002, HEBR 1001, HEBR 1002, ITAL 1001, ITAL 1002, JAPN 1001, JAPN 1002, KOR 1001, KOR 1002, LATN 1001, LATN 1002, PORT 1001, PORT 1002, RUSS 1001, RUSS 1002, SPAN 1001, SPAN 1002, WLC 1002, WLC 2209
- **I · Critical thinking 1 · rule**. Area B1 · Institutional option · core · required course · 2 hours · minimum grade D → I · Critical thinking 1 · core · required course · 2 hours · minimum grade D
- **M · Mathematics and quantitative skills · rule**. Area A2 · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D → M · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D
- **T · Technology and science · rule**. Area D2 · Lab sciences · core · sequence · 7 hours · minimum grade D → T · Technology and science · core · sequence · 7 hours · minimum grade D
- **S · Social sciences · rule**. Area E4 · Social sciences · core · choose one · 3 hours · minimum grade D → S · Social sciences · core · choose one · 3 hours · minimum grade D
- **P · U.S. history · rule**. Area E2 · U.S. history · core · choose one · 3 hours · minimum grade D → P · U.S. history · core · choose one · 3 hours · minimum grade D
- **S · World history · rule**. Area E3 · World history · core · choose one · 3 hours · minimum grade D → S · World history · core · choose one · 3 hours · minimum grade D
- **Shared number only. Equivalence unconfirmed. · prefix**. FL 1002 → HEBR 1002
- **Shared number only. Equivalence unconfirmed. · prefix**. FL 1002 → WLC 1002
- **Shared number only. Equivalence unconfirmed. · prefix**. PERS 2700 → ISD 2700

### 2024-2025 → 2025-2026

- Added to the lists · ANTH 1105, CHEM 1151, CHEM 1151L, CHEM 1152, CHEM 1152L, DATA 1501, ECON 2105, GEOG 1110, GEOG 1112K, GEOG 1113K, GEOG 1125, MATH 1001, MATH 1111, MATH 1160, SCI 1101, SCI 1102, STAT 1401, WLC 1001
- **KOR 1001 · course**. Introduction to Korean Language and Culture I · 3 credits → Elementary Korean I · 3 credits
- **Laboratory science surplus · candidates**. — → CHEM 1151L, CHEM 1152L, GEOG 1112K, GEOG 1113K, SCI 1101
- **T · Applied mathematics · rule**. T · Applied mathematics · core · choose one · 3 hours · minimum grade D → T · Applied mathematics · core · choose one · 3 hours · minimum grade D · BSCS recommends 1 from MATH 1179, MATH 1190, MATH 2202
- **T · Applied mathematics · candidates**. — → DATA 1501, MATH 1113, MATH 1160, STAT 1401
- **A · Humanities · candidates**. — → WLC 1001
- **M · Mathematics and quantitative skills · rule**. M · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D → M · Mathematics and quantitative skills · core · choose one · 3 hours · minimum grade D · BSCS recommends 1 from MATH 1113, MATH 1190
- **M · Mathematics and quantitative skills · candidates**. — → MATH 1001, MATH 1111, STAT 1401
- **T · Technology and science · rule**. T · Technology and science · core · sequence · 7 hours · minimum grade D → T · Technology and science · core · sequence · 7 hours · minimum grade D · one four-hour lab plus three additional hours from BIOL 1107L, BIOL 1108L, CHEM 1151L, CHEM 1152L, CHEM 1211L, CHEM 1212L, PHYS 1111L, PHYS 1112L, PHYS 2211L, PHYS 2212L · BSCS recommends 2 from CHEM 1211 + CHEM 1211L, CHEM 1212 + CHEM 1212L, PHYS 1111 + PHYS 1111L, PHYS 1112 + PHYS 1112L, PHYS 2211 + PHYS 2211L, PHYS 2212 + PHYS 2212L, BIOL 1107 + BIOL 1107L, BIOL 1108 + BIOL 1108L
- **T · Technology and science · candidates**. — → ANTH 1105, CHEM 1151, CHEM 1151L, CHEM 1152, CHEM 1152L, GEOG 1110, GEOG 1112K, GEOG 1113K, GEOG 1125, SCI 1101, SCI 1102
- **T · Technology and science · sequence**. 0 combinations → 218 combinations
- **S · Social sciences · candidates**. — → ECON 2105

### 2025-2026 → 2026-2027

- Removed from the lists · CS 3642, CS 4267, CS 4277, CS 4732, CS 4742, SCI 1101
- Added to the lists · AI 3642, AI 4267, AI 4277, AI 4732, AI 4742, ARAB 1001, ARAB 1002, ASL 1001, ASL 1002, CS 4270, CS 4322, CS 4400, CS 4493, CS 4512, CS 4514, CS 4523, CS 4632, CS 4712, CS 4720, SCI 1101K
- **B progression requirement · progression**. CSE 1321, CSE 1321L, CSE 1322, CSE 1322L → —
- **Cannot count together · exclusions**. — → CHIN 1002 + CHNS 1002
- **Laboratory science surplus · candidates**. SCI 1101 → CSE 1321L, SCI 1101K
- **A · Humanities · candidates**. — → ARAB 1001, ARAB 1002, ASL 1001, ASL 1002
- **T · Technology and science · rule**. T · Technology and science · core · sequence · 7 hours · minimum grade D · one four-hour lab plus three additional hours from BIOL 1107L, BIOL 1108L, CHEM 1151L, CHEM 1152L, CHEM 1211L, CHEM 1212L, PHYS 1111L, PHYS 1112L, PHYS 2211L, PHYS 2212L · BSCS recommends 2 from CHEM 1211 + CHEM 1211L, CHEM 1212 + CHEM 1212L, PHYS 1111 + PHYS 1111L, PHYS 1112 + PHYS 1112L, PHYS 2211 + PHYS 2211L, PHYS 2212 + PHYS 2212L, BIOL 1107 + BIOL 1107L, BIOL 1108 + BIOL 1108L → T · Technology and science · core · sequence · 7 hours · minimum grade D · one four-hour lab plus three additional hours from BIOL 1107L, BIOL 1108L, CHEM 1151L, CHEM 1152L, CHEM 1211L, CHEM 1212L, CSE 1321L, PHYS 1111L, PHYS 1112L, PHYS 2211L, PHYS 2212L · BSCS recommends 2 from CHEM 1211 + CHEM 1211L, CHEM 1212 + CHEM 1212L, PHYS 1111 + PHYS 1111L, PHYS 1112 + PHYS 1112L, PHYS 2211 + PHYS 2211L, PHYS 2212 + PHYS 2212L, BIOL 1107 + BIOL 1107L, BIOL 1108 + BIOL 1108L
- **T · Technology and science · candidates**. SCI 1101 → CSE 1321, CSE 1321L, SCI 1101K
- **T · Technology and science · sequence**. 26 combinations → 66 combinations
- **CSE 1321 · Programming and Problem Solving I · rule**. CSE 1321 · Programming and Problem Solving I · field · required course · 3 hours · minimum grade B → CSE 1321 · Programming and Problem Solving I · field · required course · 3 hours · minimum grade C
- **CSE 1321L · Programming and Problem Solving I Laboratory · rule**. CSE 1321L · Programming and Problem Solving I Laboratory · field · required course · 1 hour · minimum grade B → CSE 1321L · Programming and Problem Solving I Laboratory · field · required course · 1 hour · minimum grade C
- **CSE 1322 · Programming and Problem Solving II · rule**. CSE 1322 · Programming and Problem Solving II · field · required course · 3 hours · minimum grade B → CSE 1322 · Programming and Problem Solving II · field · required course · 3 hours · minimum grade C
- **CSE 1322L · Programming and Problem Solving II Laboratory · rule**. CSE 1322L · Programming and Problem Solving II Laboratory · field · required course · 1 hour · minimum grade B → CSE 1322L · Programming and Problem Solving II Laboratory · field · required course · 1 hour · minimum grade C
- **AI 3642 · Artificial Intelligence · ai · rule**. — → AI 3642 · Artificial Intelligence · electives · required course · 3 hours · minimum grade C
- **AI 3642 · Artificial Intelligence · ai · candidates**. — → AI 3642
- **AI 4267 · Machine Learning · ai · rule**. — → AI 4267 · Machine Learning · electives · required course · 3 hours · minimum grade C
- **AI 4267 · Machine Learning · ai · candidates**. — → AI 4267
- **AI 4732 · Machine Vision · ai · rule**. — → AI 4732 · Machine Vision · electives · required course · 3 hours · minimum grade C
- **AI 4732 · Machine Vision · ai · candidates**. — → AI 4732
- **AI 4742 · Natural Language Processing · ai · rule**. — → AI 4742 · Natural Language Processing · electives · required course · 3 hours · minimum grade C
- **AI 4742 · Natural Language Processing · ai · candidates**. — → AI 4742
- **CS 3642 · Artificial Intelligence · ai · rule**. CS 3642 · Artificial Intelligence · electives · required course · 3 hours · minimum grade C → —
- **CS 3642 · Artificial Intelligence · ai · candidates**. CS 3642 → —
- **CS 4267 · Machine Learning · ai · rule**. CS 4267 · Machine Learning · electives · required course · 3 hours · minimum grade C → —
- **CS 4267 · Machine Learning · ai · candidates**. CS 4267 → —
- **CS 4732 · Machine Vision · ai · rule**. CS 4732 · Machine Vision · electives · required course · 3 hours · minimum grade C → —
- **CS 4732 · Machine Vision · ai · candidates**. CS 4732 → —
- **CS 4742 · Natural Language Processing · ai · rule**. CS 4742 · Natural Language Processing · electives · required course · 3 hours · minimum grade C → —
- **CS 4742 · Natural Language Processing · ai · candidates**. CS 4742 → —
- **Concentration elective · ai · candidates**. CS 4277 → AI 4277
- **Shared number only. Equivalence unconfirmed. · prefix**. CS 3642 → AI 3642
- **Shared number only. Equivalence unconfirmed. · prefix**. CS 4267 → AI 4267
- **Shared number only. Equivalence unconfirmed. · prefix**. CS 4277 → AI 4277
- **Shared number only. Equivalence unconfirmed. · prefix**. CS 4732 → AI 4732
- **Shared number only. Equivalence unconfirmed. · prefix**. CS 4742 → AI 4742
