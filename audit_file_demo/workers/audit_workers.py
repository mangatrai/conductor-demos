"""Conductor workers for the Acme Software audit file process.

Each worker is a thin wrapper around workers/filestore.py; task input keys map to arguments.
"""

from conductor.client.context import get_task_context
from conductor.client.worker.exception import NonRetryableException
from conductor.client.worker.worker_task import worker_task

from workers import filestore


def _log(msg: str) -> None:
    try:
        get_task_context().add_log(msg)
    except Exception:  # noqa: BLE001  (no task context outside Conductor)
        pass
    print(msg, flush=True)


@worker_task(task_definition_name="acme_copy_to_input")
def copy_to_input(sourceFile: str) -> dict:
    try:
        out = filestore.copy_to_input(sourceFile)
    except FileNotFoundError as e:
        raise NonRetryableException(f"File not found in the shared drop: {sourceFile}") from e
    _log(f"Copied {sourceFile} to {out['input_file']}")
    return out


@worker_task(task_definition_name="acme_read_audit_file")
def read_audit_file(inputFile: str) -> dict:
    try:
        out = filestore.read_audit_file(inputFile)
    except ValueError as e:
        raise NonRetryableException(str(e)) from e
    _log(f"{inputFile}: {out['row_count']} records across {len(out['months'])} months")
    return out


@worker_task(task_definition_name="acme_filter_by_month")
def filter_by_month(inputFile: str, month: str, runId: str) -> dict:
    try:
        out = filestore.filter_by_month(inputFile, month, runId)
    except ValueError as e:
        raise NonRetryableException(str(e)) from e
    _log(f"Staged {out['staged_rows']} records for {month} in {out['staging_file']}")
    out["staging_path"] = str(filestore.resolve(out["staging_file"]))
    return out


@worker_task(task_definition_name="acme_validate_staged_file")
def validate_staged_file(stagingFile: str, expectedRows: int, month: str) -> dict:
    try:
        out = filestore.validate_staged_file(stagingFile, expectedRows, month)
    except FileNotFoundError as e:
        out = {"valid": False, "errors": [f"The file {stagingFile} is no longer in staging."],
               "checked_rows": 0}
        out["error_text"] = "• " + out["errors"][0]
    _log("Validation passed" if out["valid"] else "Validation failed:\n" + out["error_text"])
    return out


@worker_task(task_definition_name="acme_enrich_to_outbox")
def enrich_to_outbox(stagingFile: str, month: str, runId: str) -> dict:
    out = filestore.enrich_to_outbox(stagingFile, month, runId)
    _log(f"Wrote {out['rows']} records to {out['outbox_file']}")
    return out


@worker_task(task_definition_name="acme_archive_original")
def archive_original(inputFile: str) -> dict:
    out = filestore.archive_original(inputFile)
    _log(f"Archived the original file to {out['archive_file']}")
    return out
