# Review a local BSCS catalog revision

Run these commands from the repository root after `uv sync --frozen`. The importer reads local files only. It prints the path to a candidate and leaves the planner's catalogs unchanged.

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
3. Record disagreements as separate evidence. Explain the resolution in the findings and notes. Leave unresolved conflicts visible in coverage. An advising sheet alone cannot replace a catalog rule.
4. Stage the edited JSON with the first command above. Review the diff. The importer runs the same schema and edition compiler as the build. Every import remains a candidate, even when the submitted JSON cites checked sources.
5. Add a test with an independently checked passing case and a near miss for the changed rule. After review, place the approved Facts file in `data/sources/editions/<year>.json`. Keep the raw captures and candidate cache out of Git.
6. Rebuild the edition and verify the generated rules. Replace the example year with the reviewed edition.

```sh
uv run python -m scripts.catalogs --year 2026-2027
uv run python -m scripts.catalogs --year 2026-2027 --check
uv run pytest
```
