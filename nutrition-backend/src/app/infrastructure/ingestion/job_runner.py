"""
Background-task wrapper for dataset imports.

The ingestion endpoints return "accepted" immediately and run the importer
in a FastAPI BackgroundTask, so before this wrapper a crashing import left
no trace except a raw ASGI traceback in the server log — the caller was
told "accepted" and nothing ever said it had failed or how many rows
loaded. This logs a one-line outcome for every job (and the first errors
when rows failed) under the `app.ingestion` logger, and logs + re-raises
on a crash so the request-scoped session still rolls back (the importer's
writes are all-or-nothing on an unexpected exception).

Per-run row counts and status are also persisted on KnowledgeImportBatch
for the tracked importers — see GET /knowledge-ingestion/batches.
"""
import logging
from typing import Any

logger = logging.getLogger("app.ingestion")

_MAX_LOGGED_ERRORS = 5


def run_import_job(importer: Any, *args: Any, **kwargs: Any) -> Any:
    name = getattr(importer, "dataset_name", type(importer).__name__)
    try:
        summary = importer.run(*args, **kwargs)
    except Exception:
        logger.exception("Import job '%s' crashed; its transaction will be rolled back", name)
        raise

    failed = getattr(summary, "records_failed", 0)
    errors = getattr(summary, "errors", [])
    message = "Import job '%s' finished: extracted=%s loaded=%s failed=%s"
    values = (name, getattr(summary, "records_extracted", "?"), getattr(summary, "records_loaded", "?"), failed)
    if failed or errors:
        logger.warning(message + " | first errors: %s", *values, errors[:_MAX_LOGGED_ERRORS])
    else:
        logger.info(message, *values)
    return summary
