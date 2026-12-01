# Sigma Airlines FMEA engineering support

Offline financial analysis and labor/quality collection templates are documented in
[analysis/financial_impact/README.md](analysis/financial_impact/README.md).
It consumes existing metadata without model calls and creates versioned preliminary
reports under `reports/financial_impacts/`. Accepted-FMEA costs and empirical savings
intervals remain unavailable until comparable engineering labor and acceptance data
exist. Future standalone generation stores timing in `*_execution.json` sidecars;
new CSVs omit the repeated `generation_minutes` column. Historical outputs are unchanged.

This repository supports two distinct Python workflows and preserves a historical R
prototype. All generated analyses require engineering review.

- **Standalone Gemini skill v2.0:** `fmea_generator.py` uses
  `skill/fmea_instructions.md` and input packages `system_descriptions/system_A.txt`
  through `system_E.txt`. It estimates provisional S/O/D scores and calculates RPN.
- **Canonical research package:** `src/sigma_fmea/` provides profiles, provider
  integrations, controlled experiments, validation, evaluation and auditable
  FMECA-to-FMEA conversion. Its unrated policies intentionally leave unsupported
  target risk ratings null, including when converting source risk data.
- **Historical research:** `fmea_generator.R`, `run_experiment.R`, `README.txt` and
  `project.Rproj` preserve the original R prototype. They are not the current Python
  entry points. See [cleanup decisions](docs/fmea-v2-integration.md).

Do not pool standalone v2 and canonical research outputs as one experimental
condition: they use different prompts, schemas, scoring policies and research aims.
Keep prompt versions separate as well.

The archived `research_results/preliminary-2026-11-01/` evidence is frozen. Its
preliminary smoke result demonstrates execution, not engineering accuracy or a
completed eight-run comparison. See [the historical reviewer guide](docs/pilot-reviewer.md)
and [the four-dataset amendment](docs/four-dataset-pilot.md) for provenance and
limitations; preparation-time status statements describe those historical snapshots.

## Standalone Gemini v2

Use Python 3.12 or 3.13 and install `python -m pip install -r requirements.txt`.
Configure `GEMINI_API_KEY` locally (environment or ignored `.env`). The following
command makes one paid generation; run it only with explicit generation authorization:

```powershell
python fmea_generator.py --system system_descriptions/system_A.txt --case-id system_A --version v2.0 --run 1 --model YOUR_MODEL_ID
```

Outputs go to ignored `results/`. The version must match the active prompt and the
run number must be a positive integer. Either existing CSV or raw-response output
blocks the request. Exclusive file creation prevents overwriting; a raw-output file
is reserved before calling Gemini. Failed calls can leave an empty reservation, and
invalid/truncated responses retain raw text for manual inspection. Inspect these
before choosing a fresh run number; never automatically retry an uncertain paid call.
Provisional scores and RPN are hypotheses requiring engineering review, not approved
risk assessments. The skill text and its v2.0 version remain bound together.

## Team generation with the shared Gemini secret

Store the team's key as a repository Actions secret named `GEMINI_API_KEY`
under **Settings > Secrets and variables > Actions**. Do not commit a key or `.env`.
The generator already reads this environment variable; GitHub supplies it during
the generation step. Local runs still need a locally configured key.

After `.github/workflows/generate-fmea.yml` is pushed to the default branch,
teammates with write access can open **Actions > Generate FMEA with shared Gemini key >
Run workflow**, select a system description and an accessible model, and start a run.
This manually triggered workflow uses the team's API quota; pushes and pull requests
do not trigger generation. A model overload (503) may require trying again later.

Open the completed run and download **fmea-results-...** under **Artifacts** for
the CSV and raw model response. Results are retained for 14 days, including a raw
response when generation succeeds but parsing fails. Outputs require engineering review.

### Run from Terminal using GitHub CLI

These commands start generation on GitHub using the shared secret, then download
the results to your computer. No local `.env` is needed. Running
`python fmea_generator.py` directly on your computer still requires a local key;
it cannot retrieve the repository secret.

On macOS, install GitHub CLI with Homebrew and sign in once:

```bash
brew install gh
gh auth login
```

From your cloned project folder, start the workflow (it must already be pushed
to the repository's default branch):

```bash
gh workflow run generate-fmea.yml \
  -f system=system_2_nasa_fmeca \
  -f model=gemini-3.8-flash
```

Use `-f system=system_1` for the original hydraulic system. Each workflow run
uses the shared account's API quota.

Find your run by its time and user in the list:

```bash
gh run list --workflow generate-fmea.yml --limit 5
```

Replace `RUN_ID` below with the numeric ID of your run. Watch it until it finishes,
then download the artifact:

```bash
gh run watch RUN_ID
gh run download RUN_ID --dir results/github/RUN_ID
```

The downloaded artifact contains the CSV and raw response when generation succeeds.
For failures, inspect the run logs with `gh run view RUN_ID --log-failed`.
If the key is missing, configure the `GEMINI_API_KEY` repository Actions secret.
If Google returns 503, wait and start a new workflow run.


**Research deadline prototype:** real OpenAI/Anthropic adapters, baseline/improved
conditions, a 24-generation runner, deterministic evaluation and descriptive analysis
are now available locally. Start with [the research runbook](docs/research-prototype.md).
Paid calls require explicit approval; offline mock and the converter remain available.

Python-first offline milestone. Outputs are **FMEA drafts requiring engineering review**.
The original R scripts and README.txt remain the historical baseline.

## Canonical package and offline tests

Python 3.12 is the target runtime (3.13 is also tested). From the repository root in PowerShell:

```powershell
python -m pip install --upgrade setuptools wheel
python -m pip install -r requirements.txt
python -m pip install -e ".[analysis]"
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
python -m sigma_fmea profiles
python -m sigma_fmea generate --context examples/context.json --profile general --output results/mock
python -m sigma_fmea convert --context examples/context.json --profile aerospace --input examples/fmeca.json --output results/conversion
python -m sigma_fmea validate results/mock
python -m sigma_fmea validate results/conversion
python -m unittest discover -s tests -v
```

For a console command, install with `python -m pip install -e .` and use `sigma-fmea`.
Installation may require a locally available setuptools build backend; source execution
and model/conversion tests need only Python's standard library. The installed-CLI test
also requires pip, venv/ensurepip, and either local setuptools/wheel build tools or a
prebuilt wheel supplied in `SIGMA_TEST_WHEEL`. Its install uses `--no-index --no-deps`
in a temporary isolated environment, clears provider keys and PYTHONPATH, and runs the
actual console executable outside the repository. All tests and build/install steps
run offline with those tools available. There are no API calls or credentials.

The complete suite also tests the standalone Gemini SDK with mocked clients, so it
requires `requirements.txt`. Install dependencies before running offline tests; package
installation may require network access. Tests never need live provider credentials.

For a target runtime without local build tools, build once using an available Python
with setuptools/wheel, then run the suite on Python 3.12:

```powershell
python -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir .venv/test-wheels .
$env:SIGMA_TEST_WHEEL = (Resolve-Path .venv/test-wheels/sigma_fmea-0.3.0-py3-none-any.whl).Path
# Run using your Python 3.12 interpreter:
python -m unittest discover -s tests -v
```

## Scope and profiles

Select `general`, `dfmea`, `pfmea`, or `aerospace` explicitly. All four are initial
**preliminary unrated team-policy profiles**, sharing the core field contract. Version
0.3 adds distinct workflows, context-gap checks, review questions and mock hypotheses.
Licensed methodology-specific procedures, scoring, and action-priority tables remain
unimplemented. No standards-compliance claim is made.
The methodology registry references IEC, AIAG–VDA, SAE, ASQ, and NASA and distinguishes
bibliographic references from reviewed guidance. Additional sources require registry review.

The deterministic mock creates one loss-of-function hypothesis per context item. It
does not assess failure coverage, establish causes/effects, or supply ratings. Context
evidence supports the item/function, not the generated hypothesis. Missing content is
identified explicitly. The canonical package implements OpenAI Responses, Anthropic
Messages and Gemini REST adapters in `src/sigma_fmea/llm.py`, plus the offline mock.
The standalone generator uses the Google Gen AI SDK. No Ollama adapter exists.

## Conversion and artifacts

CSV or JSON source records must use the documented field map in
[docs/architecture.md](docs/architecture.md). JSON input is an array; CSV cells are
literal strings (including numeric source ratings), not automatically interpreted JSON.
CSV headers are normalized with Unicode NFKC, trimming, case folding, and space-to-
underscore replacement. Blank/duplicate normalized headers, malformed quoting, and
row-width mismatches are rejected. Original header spellings are retained. JSON duplicate
keys at every depth and nonfinite numbers are rejected at every CLI JSON boundary.
CSV `controls` cells may contain strict JSON arrays; other CSV fields remain strings.
The converter requires a source ID, locator, edition, and item. Keep source scope,
hierarchy, phase, and definitions in source metadata; reconcile them with target context
through engineering review. Unknown source fields remain in the report.

Each conversion produces `fmea.json`, `fmea.csv`, `conversion_report.json`, and `manifest.json`.
The report preserves original records, hashes, field mappings, unmapped content, and
review flags. Keep it with the FMEA; the FMEA alone is not the complete conversion record.
Source criticality, severity, likelihood, detection, D/P, probability, RPN, and declared
units remain source metadata. Target ratings stay null. No risk-scale crosswalk exists.

Controls are individual objects with `kind` (`prevention`, `detection`, `mitigation`),
`description`, `status` (`implemented`, `proposed`, `unknown`), and `evidence_refs`.
Only individually evidenced implemented controls populate existing-control lists.
Proposed and unknown controls retain their statuses and flags; they are never promoted.
Legacy text control columns become unknown-status controls. A shared `controls_status`
is preserved as unmapped data and never determines implementation.

JSON is canonical. Nested CSV cells contain JSON; null scalar cells are empty. CSV
formula-like text is escaped for spreadsheet viewing. The JSON carries full analysis
context. Export requires a **new output directory**. Reuse is rejected, preserving the
previous bundle. Files are flushed in a hidden sibling staging directory, verified,
then published with one same-filesystem directory rename. A manifest binds the artifact
identity, content version, mapping version, and file hashes. Validate the directory to
check JSON/CSV consistency, preserved-source hashes, report mappings, and file identities.
Validating only `fmea.json` checks the draft, not the complete bundle.

Package/profile versions are now 0.3; schema/mapping remain 0.2. Profile 0.2 remains
supported when validating existing bundles. Old 0.1 drafts require regeneration from
retained original inputs; they are rejected rather than silently migrated. Hashes detect
inconsistency, not malicious re-authoring or authenticated authorship. See
[docs/integrity.md](docs/integrity.md) for transaction/review limits.

Examples are **synthetic software fixtures**, not reviewed NASA benchmarks. Source
documents, secrets, benchmarks, and experimental outputs are excluded from Git.

The separate `tests/fixtures/nasa_2019_candidate.json` is a two-row public-source
conversion candidate, not an approved benchmark. Its page locators, source definitions,
review gaps and generation exclusion are documented in [docs/public-conversion-candidate.md](docs/public-conversion-candidate.md).

Inspect profile-specific gaps without generation:

```powershell
python -m sigma_fmea scope --context examples/context.json --profile dfmea
```

Missing profile context produces persistent review flags; the tool does not infer
requirements, interfaces, mission phases or process assumptions. General asks for an
analysis hierarchy; DFMEA adds design requirement/interface traceability; PFMEA asks for
phase, output requirements and process assumptions; Aerospace asks for hierarchy, phase,
interfaces and assumptions. These checks test presence, not engineering adequacy.

## Verification and limitations

Tests cover the original offline behavior and the engineering-review regressions:
duplicate keys/headers, malformed CSV, mixed controls, provenance contradictions,
source mutation/checksums, review-version binding, nonfinite/non-JSON values, bundle
reuse/corruption, failed/interrupted publication, and installed console execution.
They establish software behavior, not engineering validity.

The research prototype adds allowlisted guidance retrieval, real-provider adapters,
an experiment runner and descriptive reporting; see docs/research-prototype.md.
Actual paid generation still requires configured credentials and explicit approval.
The canonical package has no PDF/DOCX importer, reviewed crosswalk, RPN calculator, authenticated review,
LLM judge, vector database, or frontend. Review-decision
metadata validates zoned ISO timestamps and exact content-version binding, but reviewer
identity is not authenticated. Unresolved flags remain attached to decisions and
`approval_status` must stay `unauthenticated_draft`. Providers cannot create review
decisions. A future controlled workflow must establish approval authority.

### Skill v2.0 (`skill/fmea_instructions.md`)

CSV rows and file names carry `version` v2.0; do not pool them with v1.0 sheets as one condition.
Intentional differences from v1.0 that change what a comparison measures:

- v1.0 analysed "ONLY the supplied system description"; v2.0 allows general engineering
  knowledge for modes, causes, effects and actions, but forbids recalled details of a known design.
- One row per individual unit ("Motor 1", "Motor 2"), never grouped. Grouped reference
  sheets ("Motor #1-#4") must be expanded to one row per unit before matching.
- Banded severity/detection scales; occurrence from apportioned package failure rates or
  calibration anchors; detection only from provisions the package states.

### Skill v3.0

The active version. Sheets carry `version` v3.0 and are not pooled with v2.0. v3.0 keeps all
v2.0 rules and adds three general coverage rules, aimed at the two largest causes of missed
failure modes in the v2.0 round (repeated units skipped, distinct failures merged into one row):

- Step 1: list every item first, expanding quantities into numbered units and including the
  connections and sub-assemblies the package describes (a connection described once for a
  group of units is a separate item per unit).
- Step 2: a general failure-type checklist per item, written as separate rows: fails on demand,
  stops during operation, partial, uncommanded; each direction for switching or connecting
  items; contained vs spreading for energy-storing items; drive loss vs seizure for rotating items.
- A completeness check before returning; output length is never a reason to merge or drop rows.

None of the rules names a part or system from the test set.

The generator uses the selected model's own maximum output length, fails with a clear error
when the response is truncated or stops for any other reason (raw output is still saved),
and rejects the whole sheet if any text cell is empty.

C/E recovery: see [manual workflow, artifact restoration and offline financial reporting](docs/ce-recovery.md).

Additional D/E replication campaigns: see [three new datasets per system](docs/de-replicates.md).

Automatic standalone metrics, ten-figure dashboards, offline financial execution and
review-only aggregate publication: see [experiment reporting](analysis/experiments/README.md).
Raw data and locally generated reports remain under ignored `results/`; no model calls
are needed to regenerate reports.

## Dashboards and Financial Figures

[View all 13 generated financial figures](reports/experiment_metrics/AE-metrics-6a745cc-v5/financial_figures.md),
including the actual high-resolution PNG images rendered directly in GitHub.
[Open the A-E experiment dashboard](reports/experiment_metrics/AE-metrics-6a745cc-v5/dashboard.md)
for ten additional figures, or browse the [reports index](reports/README.md).
Observed operational data, assumed tariff estimates and unavailable economics are
identified separately. All FMEA ratings remain provisional pending engineering review.

### Overall FMEA Run Health

The available standalone A-E history contains **24 attempts: 14 valid drafts and
10 failed requests**. Five failures are verified HTTP 503 and two are HTTP 429.
All 14 valid drafts remain unreviewed; CSV validity does not establish engineering acceptance.
[See system-by-system health counts and all dashboard figures](reports/experiment_metrics/AE-metrics-6a745cc-v5/dashboard.md).

![Generation outcomes across Systems A-E](reports/experiment_metrics/AE-metrics-6a745cc-v5/figures/01_generation_success.png)

### Observed Financial Operations

The financial report includes observed request durations and token-based tariff
estimates. Actual billing and manual-versus-AI savings remain unavailable.
[View every financial figure and its caption](reports/experiment_metrics/AE-metrics-6a745cc-v5/financial_figures.md).

![Observed generation duration by system](reports/experiment_metrics/AE-metrics-6a745cc-v5/financial-figures/08_observed_duration.png)

## Standalone v3 and Round 2

Explicit `--version v3.0` selects the new inventory/case audit; existing commands
still default to v2.0. See [Round 2 execution and import runbook](docs/round2-runbook.md)
for private judge imports, analysis workbooks, controlled pilot dispatch and limitations.

## Skill v4.0

`skill/fmea_instructions_v4.md` is skill v4.0: v3.0's text plus rules for escalation
levels, assembly sub-elements, per-unit supply connections and system-level severity,
derived from the judged Round 2 (v3.0) results. It keeps v3.0's 13-column JSON array, so
judge v1.2 reads it unchanged. Select it with `-f skill_version=v4.0` (the default is
still v2.0). The changelog is at the end of the skill. The separate inventory-audit
condition described below is labelled `v4.0-inventory`.

## Skill v5.0

`skill/fmea_instructions_v5.md` is skill v5.0: v4.0 with one change. v4.0's severity
rule is removed and v3.0's severity guidance is restored (rate the worst credible end
effect on the whole system). Every coverage rule from v4.0 is unchanged word for word.
The change follows the Round 3 (v4.0) results, where severity and RPN agreement fell
below the charter goal. Select it with `-f skill_version=v5.0`. The changelog is at the
end of the skill.

## V4 research platform and Shiny poster

V4 extends the discovered remote V3 and complementary local audit work while retaining
both prompts. Main's V2 remains the default. See [branch discovery](docs/v4-discovery.md)
and [the V4 implementation/runbook](docs/v4-research-platform.md) for independent input
inventory verification, controlled generation, unchanged external judging, validated
aggregation, system-stratified confidence intervals and R Shiny/poster export.

```powershell
python -m analysis.research build --output results/research/my-new-build
Rscript -e ".libPaths(c('.venv/r-library',.libPaths())); shiny::runApp('dashboard',port=5384,launch.browser=FALSE)"
```

The offline dashboard contains report-derived V2 aggregates. V3/V4 evaluated performance
is pending; no model calls, public deployment or statistical efficacy claims are implied.

## Research dashboard V4.1

[The V4.1 runbook](docs/v41-research-dashboard.md) extends the existing Shiny app with
one private workflow/FMEA/evaluation registry, read-only GitHub synchronization,
previewed independent judge imports, six dark dashboard views and editable quality-linked
financial scenarios. [Metric definitions](docs/v41-metrics.md) distinguish operational,
judged, measured and modeled quantities. No paid model request is needed to monitor data.

```powershell
python -m analysis.research sync --metadata-only
python -m analysis.research preview-judge --file results/imports/judge_export.json
python -m analysis.research watch --interval 60
```

Shiny reads the resulting sanitized `results/research/current.json` every 30 seconds.
Authenticated artifact backfill needs a server-side Actions-read token. Public deployment
and publication remain approval gates. Historical baseline aggregates are not fabricated
into run observations, and unevaluated generations receive no quality scores.

## V4.2 visualization architecture

Dashboard charts now use compact HTML/SVG components while academic ggplot2 figures
remain available through the existing export command. Both consume the same validated
Python snapshot. See [visualization refactor](docs/v42-visualization-refactor.md) for
rendering tests, before/after previews, benchmark commands and retained data boundaries.

The [premium workspace redesign](docs/v42-premium-dashboard.md) documents the six-view
layout, manifest-matched progress, compact Explorer, financial tabs and 16:9 focus mode.

The [private engineering workspace](docs/v42-engineering-integration.md) adds explicit
V4 artifact imports, row-level evidence inspection, append-only human review,
rating-safe risk analysis and private CSV/JSON exports within Experiment Explorer.
Start the opt-in loopback-only workstation with `Rscript dashboard/run_private.R`.
It is disabled in public mode and never contributes unjudged rows to research metrics.

## Single-page engineering analytics

The [single-page dashboard](docs/v42-single-page-analytics.md) replaces primary tabs
with a light analytics report: six compact KPIs, deterministic attention findings,
risk and AI-validation charts, and an inline FMEA register. Shared global filters
drive Python-calculated selected-record metrics and private exports. Generation,
judge import, financial scenarios and academic exports retain their existing workflows.
The standard Shiny and private-workstation launch commands remain unchanged.

## V4.6 integration and the official V4.0 generator

The [V4.6 release guide](docs/v46-generator-integration.md) covers the five-view
dashboard, current V4.0 response and diagnostics contracts, historical evidence
boundaries, and an offline experiment-readiness checklist. The existing V4.0
skill is improved in place. V1.2 remains the judge condition. The [campaign
configuration](examples/research/v4-release-campaign.json) is a plan for five
systems with four replicates each. It authorizes no generation.

Launch the private dashboard with `Rscript dashboard/run_private.R`. Use
`python -m analysis.research plan --output results/v4/round2-plan --model MODEL_ID`
from the intended release checkout to build the ignored experiment and judging
manifests. Replace `MODEL_ID` with the agreed Gemini model before freezing the
configuration. This command runs offline and makes no model request.
