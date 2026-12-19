# GradGraph

**[Open GradGraph on GitHub Pages](https://andrewc156.github.io/GradGraph/)**

GradGraph plans a Kennesaw State University B.S. in Computer Science. It checks all eleven degree catalogs from 2016–17 through 2026–27.

Try the sample student without installing anything. Open a full plan or change the sample constraints to load the solver and catalogs in your browser. The first download can take a moment. Your records stay on your device.

**Can I finish by Fall 2027, work ten hours in Marietta and avoid morning classes? What happens if I take Data Structures in summer?**

In the six-course example, the afternoon section overlaps work. Taking the 9 a.m. class preserves Fall 2027. Waiting until summer pushes Operating Systems to fall and Senior Project to Spring 2028. The times, offerings and reduced record in this example are synthetic.

![GradGraph compares the original plan with Data Structures moved to summer. The highlighted courses move the finish to Spring 2028.](docs/move.png)

## Run locally

Use `make`, [uv](https://docs.astral.sh/uv/), Python 3.12 and Node.js 24 with npm. Run these from the repository root. The first install downloads the locked dependencies and Playwright Chromium. On a fresh Linux host, use `make install PLAYWRIGHT_FLAGS=--with-deps` to install its system libraries too.

```sh
make install
make demo
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The browser and Python planner run locally with the included academic data. No sign-in, API key or live KSU connection is needed. The demo restricts app requests to its own address. Opening an official source link takes you to that site. Stop with Ctrl+C.

## Try a decision

1. Choose **Try a sample student**. Check the weekly schedule and choose **Move CS 3305 to summer**. Compare the changed courses, then **Restore original**. Require late starts and set a Fall 2027 deadline to test a repair.
2. Choose **Start over** → **New plan** → **Try a 93-credit record**. This separate synthetic example accounts for every credit under the 2026–27 BSCS. Open CS 3305, check its prerequisites, test a delay and inspect **Week**. The two Spring sections are illustrative. Later times remain unknown.
3. For your own plan, start with the year on your official audit. Review completed credit, transfer decisions and unresolved checks. Set your constraints and inspect projected grades. **Compare** keeps hypothetical catalog choices separate. Confirm substitutions, graduation eligibility and actual sections with KSU.

Sessions start unsaved. Under **Export**, browser storage is opt-in. Private JSON includes academic records and evidence. **Clear plan data** resets the session and deletes the browser copy. If the browser blocks deletion, clear site data for this address in browser settings. Delete downloaded files separately. Keep names, IDs, credentials and personal records out of public issues.

## Reproduce the result

```sh
uv run python -m packages.planner plans fixtures/move.json
uv run python -m packages.planner plans fixtures/degree.json
make test       # Python, web units, production build and Chromium
make test-pages # Build and test the static site under /GradGraph/
make catalogs   # Check the catalog, forecast and registration outputs
make rebuild    # Regenerate public data and reports from local snapshots
make verify     # Check locks and formatting, regenerate API types and run tests
make stress     # Replay 256 synthetic scenarios across all 32 pathways
make stress-audits  # Try moving credit to ineligible requirements
uv run python -m scripts.stress_plans --case 31
```

Compare the [move request](fixtures/move.json) with its [expected response](fixtures/move.response.json). Term 0 is Spring 2027, term 3 is Spring 2028. The same JSON works at `POST /plans`. See the [API schema](docs/openapi.json) or open the [local schema](http://127.0.0.1:8000/openapi.json) while the server is running.

The [solver](docs/optimization.md) assigns credit to requirements while choosing courses, terms, sections and work shifts. It can reconsider an elective if another choice permits an earlier finish. By default it minimizes the finish term first, then ranks ties. A separate checker reconstructs credit, prerequisites, times and costs from the result. Changing a constraint runs the solver again. A feasible result without a proof can still have a faster alternative.

Each edition has its own degree and core rules. Future registration and graduation use the 2026–27 policies until a newer set is reviewed. A forecast cannot confirm a seat or meeting time. GradGraph is independent of KSU and cannot certify graduation.

[Replay original captures](docs/import.md#replay-the-original-evidence) · [Coverage by year](docs/catalogs.md) · [Registration](docs/registration.md) · [GPA and repeats](docs/gpa.md) · [Schedules](docs/offerings.md) · [Add an edition](docs/import.md) · [Engineering report](docs/engineering.md)
