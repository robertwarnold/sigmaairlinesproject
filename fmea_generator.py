"""Generate FMEA CSV files with the official Google Gen AI Python SDK."""
import argparse
import csv
import json
import os
import re
import time
from pathlib import Path
from src.sigma_fmea.execution_metadata import file_hash, utc_now, write_receipt, failure_metadata, automatic_report, campaign_identity

ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemini-2.5-flash"
PROMPT_VERSION = "v2.0"
FIELDS = ["component", "function", "failure_mode", "cause", "local_effect",
          "system_effect", "recommended_action", "severity", "occurrence",
          "detection", "rating_rationale", "evidence", "review_flag"]
SKILL_FILES = {"v2.0": ROOT / "skill/fmea_instructions.md", "v3.0": ROOT / "skill/fmea_instructions_v3_remote.md", "v3.0-audit": ROOT / "skill/fmea_instructions_v3.md", "v4.0": ROOT / "skill/fmea_instructions_v4.md", "v5.0": ROOT / "skill/fmea_instructions_v5.md", "v4.0-inventory": ROOT / "skill/fmea_instructions_v4_inventory.md"}

RATINGS = ("severity", "occurrence", "detection")
# Timing belongs in a per-attempt sidecar rather than being repeated in every row.
CSV_FIELDS = ["case_id", "version", "run", "model"] + FIELDS + ["RPN"]


def v4_csv_fields():
    from standalone_v4 import RELEASE_FIELDS
    return CSV_FIELDS+["row_id","unit_id","operating_state","existing_detection","assumptions",
                      *RELEASE_FIELDS,"scoring_profile","review_status"]
RESPONSE_SCHEMA = {
    "type": "ARRAY",
    "min_items": 1,
    "items": {
        "type": "OBJECT",
        "required": FIELDS.copy(),
        "properties": {
            field: ({"type": "INTEGER", "minimum": 1, "maximum": 10}
                    if field in RATINGS else {"type": "STRING"})
            for field in FIELDS
        },
    },
}


def git_commit():
    import subprocess
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def v4_schema():
    from standalone_v4 import response_schema
    return response_schema(RESPONSE_SCHEMA)


def parse_v4(raw, inventory, require_release=False):
    from standalone_v4 import validate
    return validate(raw, inventory, parse_fmea,require_release=require_release)


def v3_schema():
    from standalone_v3 import response_schema
    return response_schema(RESPONSE_SCHEMA)


def parse_v3(raw):
    from standalone_v3 import validate
    return validate(raw, parse_fmea)


def load_local_env(path=None):
    """Read optional .env without overriding environment variables already set."""
    path = Path(path) if path else ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_fmea(raw, *, allow_unrated=False):
    """Validate model response and calculate RPN locally, never trust AI arithmetic."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    items = json.loads(cleaned)
    if not isinstance(items, list) or not items:
        raise ValueError("Expected a nonempty JSON array of FMEA rows")
    output = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Row {index}: expected a JSON object")
        missing = [field for field in FIELDS if field not in item]
        if missing:
            raise ValueError(f"Row {index}: missing fields: {', '.join(missing)}")
        row = {}
        for field in FIELDS:
            value = item[field]
            if field in RATINGS:
                if not (allow_unrated and value is None) and (type(value) is not int or not 1 <= value <= 10):
                    raise ValueError(f"Row {index}: {field} must be an integer 1–10")
            elif not isinstance(value, str):
                raise ValueError(f"Row {index}: {field} must be text")
            elif not value.strip():
                raise ValueError(f"Row {index}: {field} is empty; the skill requires text such as \"Not provided\"")
            row[field] = value
        row["RPN"] = None if any(row[field] is None for field in RATINGS) else row["severity"] * row["occurrence"] * row["detection"]
        output.append(row)
    return output


def call_gemini(system_text, model=None, execution=None, before_request=None, version=PROMPT_VERSION):
    """Return the raw text, finish reason and output cap; the caller saves raw text before judging it."""
    load_local_env()
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY missing. Set it in the environment or local .env; "
                           "on GitHub Actions, configure the GEMINI_API_KEY repository secret.")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("Install dependencies: python -m pip install -r requirements.txt") from exc
    model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    instructions = SKILL_FILES[version].read_text(encoding="utf-8")
    # The SDK otherwise retries transient failures, which can exceed an approved budget.
    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=1)))
    try:
        # Use the selected model's own maximum; long one-row-per-unit sheets exceed fixed caps.
        max_output_tokens = client.models.get(model=model).output_token_limit
        if not max_output_tokens:
            raise RuntimeError(f"Could not read the output token limit for {model}; no generation request made")
        if execution is not None:
            expected = execution.get("expected_max_output_tokens", max_output_tokens)
            if expected != max_output_tokens:
                raise RuntimeError("Model output limit changed since preflight; no generation request made")
            execution["max_output_tokens"] = max_output_tokens
        if before_request is not None:
            before_request()
        request_start = time.perf_counter()
        if execution is not None:
            execution["request_invocations"] = 1
        try:
            response = client.models.generate_content(
                model=model,
                contents="SYSTEM DESCRIPTION:\n" + system_text,
                config=types.GenerateContentConfig(
                    system_instruction=instructions,
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=RESPONSE_SCHEMA if version in ("v2.0", "v3.0", "v4.0", "v5.0") else v4_schema() if version == "v4.0-inventory" else v3_schema(),
                    max_output_tokens=max_output_tokens,
                ),
            )
        finally:
            # A disconnected/failed request still consumed elapsed time; record it.
            if execution is not None:
                execution["generation_seconds"] = max(0, time.perf_counter() - request_start)
        candidates = response.candidates or []
        finish = candidates[0].finish_reason if candidates else None
        if execution is not None:
            usage = getattr(response, "usage_metadata", None)
            execution.update({
                "model_version": getattr(response, "model_version", None),
                "response_id": getattr(response, "response_id", None),
                "usage_metadata": usage.model_dump(mode="json", exclude_none=True) if usage else None,
                "finish_reason": str(getattr(finish, "value", finish)),
            })
        return {"text": response.text or "", "finish_reason": str(getattr(finish, "value", finish)),
                "max_output_tokens": max_output_tokens}
    finally:
        client.close()


def generate_fmea(system_file, case_id, version=PROMPT_VERSION, run=1,
                  output_dir=None, model=None, execution=None, before_request=None, inventory_file=None):
    if version not in SKILL_FILES:
        raise ValueError(f"Unsupported skill version: {version}")
    v4_inventory = None
    if version == "v4.0-inventory":
        from standalone_v4 import load_inventory
        v4_inventory = load_inventory(inventory_file, system_file)
    if isinstance(run, bool) or not isinstance(run, int) or run < 1:
        raise ValueError("Run must be a positive integer")
    system_file = Path(system_file)
    if not system_file.is_file():
        raise FileNotFoundError(f"Missing system description: {system_file}")
    system_text = system_file.read_text(encoding="utf-8").strip()
    if not system_text:
        raise ValueError("System description is empty")
    if v4_inventory is not None:
        system_text += "\nINDEPENDENT INPUT INVENTORY (binding IDs and applicability):\n" + json.dumps(v4_inventory)
    output_dir = Path(output_dir) if output_dir else ROOT / "results"
    safe_case = re.sub(r"[^a-zA-Z0-9_-]", "_", case_id)
    safe_version = re.sub(r"[^a-zA-Z0-9._-]", "_", version)
    prefix = f"{safe_case}_{safe_version}_run{run:02d}"
    raw_path = output_dir / f"{prefix}_raw.txt"
    csv_path = output_dir / f"{prefix}.csv"
    metadata_path = output_dir / f"{prefix}_execution.json"
    diagnostics_path = output_dir / f"{prefix}_diagnostics.json" if version=="v4.0-inventory" else None
    output_paths=(csv_path,raw_path,metadata_path)+((diagnostics_path,) if diagnostics_path else ())
    for path in output_paths:
        if os.path.lexists(path):
            raise FileExistsError(f"Run output already exists: {path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    # Initialize a receipt for every new attempt before credentials or a provider are used.
    execution = execution if execution is not None else {}
    execution.setdefault("experiment_id", campaign_identity(execution.get("experiment_id")))
    record = {"experiment_id": execution["experiment_id"],
              "attempt_id": execution.get("attempt_id", prefix), "source_attempt_id": prefix,
              "retry_number": execution.get("retry_number", 0),
              "system_id": case_id, "system_sha256": file_hash(system_file),
              "prompt_version": version, "skill_sha256": file_hash(SKILL_FILES[version]),
              "workflow": "standalone_gemini", "model": model, "run_number": run,
              "git_commit": git_commit(),
              "inventory_sha256": file_hash(inventory_file) if inventory_file else None,
              "supersedes_attempt_id": execution.get("supersedes_attempt_id"),
              "configuration": {"temperature": 0, "response_mime_type": "application/json",
                                "response_schema": RESPONSE_SCHEMA if version in ("v2.0", "v3.0", "v4.0", "v5.0") else v4_schema() if version == "v4.0-inventory" else v3_schema(), "retry_attempts": 1},
              "started_at": utc_now(), "api_request_seconds": None,
              "parsing_validation_seconds": None, "status": "running", "failure_classification": None,
              "usage_metadata": None, "estimated_cost": None,
              "completeness": {"status": "not_required_by_v2"} if version in ("v2.0", "v3.0", "v4.0", "v5.0") else {"status": "awaiting_validation"},
              "execution": execution}
    if diagnostics_path:
        from standalone_v4 import DIAGNOSTICS_VERSION, RESPONSE_VERSION, SCORING_PROFILE
        record.update(response_contract=RESPONSE_VERSION,scoring_profile=SCORING_PROFILE,provider="Gemini")
        record["generator_source_sha256"]=file_hash(ROOT/"fmea_generator.py")
        record["validator_source_sha256"]=file_hash(ROOT/"standalone_v4.py")
    total_start = time.perf_counter()
    # Claim the receipt exclusively too, so a concurrent loser cannot publish our metadata.
    receipt_stream = metadata_path.open("x", encoding="utf-8", newline="\n")
    # An abrupt interruption still leaves the initial identity and uncertain running state.
    write_receipt(metadata_path, record, (), stream=receipt_stream)
    # Reserve the raw path before any request, so concurrent identical runs cannot
    # both call Gemini. A failed request leaves this marker for manual inspection.
    try:
        with raw_path.open("x", encoding="utf-8") as raw_file:
            if os.path.lexists(csv_path):
                raise FileExistsError(f"Run output already exists: {csv_path}")
            result = call_gemini(system_text, model=model, execution=execution,
                                 before_request=before_request, **({"version": version} if version != "v2.0" else {}))
            raw_file.write(result["text"])
        execution.setdefault("finish_reason", result["finish_reason"])
        if result["finish_reason"] == "MAX_TOKENS":
            raise ValueError(f"Gemini response truncated at the {result['max_output_tokens']}-token limit; "
                             f"partial output saved to {raw_path.name}, no CSV written")
        if result["finish_reason"] != "STOP":
            raise ValueError(f"Gemini stopped with finish reason {result['finish_reason']}; "
                             f"output saved to {raw_path.name}, no CSV written")
        if not result["text"].strip():
            raise ValueError("Gemini returned no text (possibly blocked)")
        parse_start = time.perf_counter()
        try:
            # Reuse the unchanged v2 schema/rating validation and local RPN arithmetic.
            if version == "v4.0-inventory":
                rows, record["completeness"] = parse_v4(result["text"], v4_inventory,require_release=True)
            elif version == "v3.0-audit":
                rows, record["completeness"] = parse_v3(result["text"])
            else:
                rows = parse_fmea(result["text"])
        finally:
            record["parsing_validation_seconds"] = max(0, time.perf_counter() - parse_start)
        csv_fields=v4_csv_fields() if diagnostics_path else CSV_FIELDS
        with csv_path.open("x", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=csv_fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({"case_id": case_id, "version": version, "run": run, "model": model, **row})
        record.update(status="success", row_count=len(rows))
        print(f"Saved {len(rows)} FMEA rows to {csv_path}")
        return rows
    except BaseException as error:
        # Record the error class, not arbitrary provider text that might contain a key.
        finish = execution.get("finish_reason")
        classification = ("interrupted" if not isinstance(error, Exception) else
                          "truncation" if finish == "MAX_TOKENS" else "blocked" if finish and finish != "STOP"
                          else "validation_failure" if isinstance(error, ValueError) else "provider_or_local_failure")
        if hasattr(error, "coverage_report"):
            record["completeness"] = error.coverage_report
        record.update(status="failed", failure_classification=classification, error_type=type(error).__name__)
        record.update(failure_metadata(error))
        raise
    finally:
        # Keep monotonic durations, UTC endpoints and usage available even on exceptions.
        record.update(finished_at=utc_now(), total_elapsed_seconds=max(0, time.perf_counter() - total_start),
                      api_request_seconds=execution.get("generation_seconds"),
                      usage_metadata=execution.get("usage_metadata"))
        record["configuration"]["max_output_tokens"] = execution.get("max_output_tokens")
        try:
            artifacts=[csv_path,raw_path]
            if diagnostics_path:
                try:
                    report=record["completeness"]
                    diagnostic=dict(report.get("diagnostics",{"schema":DIAGNOSTICS_VERSION,"review_passes":0}))
                    diagnostic.update(generation_id=record["generation_id"],system_id=case_id,
                                      generation_status=record["status"],structural_status=report.get("structural_status"),
                                      failure_classification=record["failure_classification"],
                                      inventory_sha256=record["inventory_sha256"])
                    with diagnostics_path.open("x",encoding="utf-8") as diagnostic_file:
                        json.dump(diagnostic,diagnostic_file,indent=2,allow_nan=False)
                    artifacts.append(diagnostics_path)
                except (OSError,ValueError) as diagnostic_error:
                    record["diagnostic_export_error"]=type(diagnostic_error).__name__
            write_receipt(metadata_path, record, artifacts, stream=receipt_stream)
        finally:
            receipt_stream.close()
        # Reporting is offline and occurs after timing/outcome preservation; it never changes the Gemini call.
        try:
            automatic_report(metadata_path)
        except Exception as reporting_error:
            print(f"[REPORTING] {type(reporting_error).__name__}; generation outcome preserved", flush=True)
        if version == "v4.0-inventory" and not os.getenv("SIGMA_RESEARCH_DATABASE"):
            try:
                from analysis.research.__main__ import register
                register(metadata_path, ROOT / "results/research/current.json")
            except Exception as registry_error:
                print(f"[REGISTRY] {type(registry_error).__name__}; receipt preserved", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Generate an FMEA using Gemini")
    parser.add_argument("--system", default=str(ROOT / "system_descriptions" / "system_1.txt"))
    parser.add_argument("--case-id", default="system_1")
    parser.add_argument("--version", default=PROMPT_VERSION)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--model", default=None)
    parser.add_argument("--inventory", default=None, help="V4 independent input inventory JSON (required)")
    parser.add_argument("--campaign-id", default=None, help="Metadata only; generation settings are unchanged")
    args = parser.parse_args()
    generate_fmea(args.system, args.case_id, args.version, args.run, model=args.model, inventory_file=args.inventory, execution={"experiment_id": args.campaign_id} if args.campaign_id else None)


if __name__ == "__main__":
    main()
