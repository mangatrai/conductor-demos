"""Builders for the workflow tasks used by Robo Trader."""
import pathlib

from . import config

JS_DIR = pathlib.Path(__file__).parent / "js"

# Retry transient failures (Yahoo / Neon hiccups) a few times.
RETRY = {"retryCount": 3, "retryLogic": "LINEAR_BACKOFF", "retryDelaySeconds": 5,
         "timeoutSeconds": 120, "responseTimeoutSeconds": 120, "timeoutPolicy": "RETRY"}


def js(*names: str) -> str:
    """Concatenate JS files; the last one must be an expression (an IIFE)."""
    return "\n".join((JS_DIR / f"{n}.js").read_text() for n in names)


def inline(ref: str, scripts: list[str], **inputs) -> dict:
    return {"name": ref, "taskReferenceName": ref, "type": "INLINE",
            "inputParameters": {"evaluatorType": "graaljs", "expression": js(*scripts), **inputs}}


def inline_expr(ref: str, expression: str, **inputs) -> dict:
    return {"name": ref, "taskReferenceName": ref, "type": "INLINE",
            "inputParameters": {"evaluatorType": "graaljs", "expression": js("util") + "\n" + expression,
                                **inputs}}


def iso(col: str) -> str:
    """SQL: a timestamptz column as an ISO-8601 UTC string (easy to parse in JS)."""
    return f"""to_char({col} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS {col.split('.')[-1]}"""


def http_get(ref: str, uri: str, optional: bool = False) -> dict:
    return {"name": ref, "taskReferenceName": ref, "type": "HTTP", "optional": optional,
            "taskDefinition": {"name": ref, **RETRY},
            "inputParameters": {"http_request": {
                "uri": uri, "method": "GET", "headers": config.YAHOO_HEADERS,
                "accept": "application/json", "connectionTimeOut": 15000, "readTimeOut": 30000}}}


def sql(ref: str, queries, optional: bool = False) -> dict:
    """Run SQL on Neon. `queries` is a list of {query, params} (one transaction)
    or an expression like "${book.output.result.queries}"."""
    return {"name": ref, "taskReferenceName": ref, "type": "HTTP", "optional": optional,
            "taskDefinition": {"name": ref, **RETRY},
            "inputParameters": {"http_request": {
                "uri": config.NEON_SQL_URL, "method": "POST",
                "headers": {"Neon-Connection-String": "${workflow.secrets.%s}" % config.NEON_SECRET},
                "accept": "application/json", "contentType": "application/json",
                "body": {"queries": queries},
                "connectionTimeOut": 15000, "readTimeOut": 30000}}}


def q(query: str, *params) -> dict:
    return {"query": " ".join(query.split()), "params": list(params)}


def screener(ref: str, scr_id: str, count: int) -> dict:
    return http_get(ref, f"{config.YAHOO}/v1/finance/screener/predefined/saved"
                         f"?scrIds={scr_id}&count={count}", optional=True)
