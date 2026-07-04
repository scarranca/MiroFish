"""
Transparent retry for Zep Cloud 429 rate limits.

Patches zep_cloud.core.http_client.HttpClient.request so any 429 response is
retried after sleeping for the Retry-After interval. Free-tier users get a hard
5 req/window cap; without this, large reports die mid-flight.
"""

import time

from zep_cloud.core.http_client import HttpClient

from .logger import get_logger

logger = get_logger('mirofish.zep_retry')

_PATCHED = False
_MAX_RETRIES = 8
_DEFAULT_WAIT_SECS = 5.0
_MAX_WAIT_SECS = 60.0


def _wait_seconds(headers) -> float:
    retry_after = headers.get('retry-after') if headers else None
    try:
        wait = float(retry_after) if retry_after else _DEFAULT_WAIT_SECS
    except (TypeError, ValueError):
        wait = _DEFAULT_WAIT_SECS
    return min(max(wait, 1.0), _MAX_WAIT_SECS)


def install() -> None:
    global _PATCHED
    if _PATCHED:
        return

    original_request = HttpClient.request

    def request_with_retry(self, *args, **kwargs):
        for attempt in range(_MAX_RETRIES + 1):
            response = original_request(self, *args, **kwargs)
            if response.status_code != 429 or attempt == _MAX_RETRIES:
                return response
            wait = _wait_seconds(response.headers)
            logger.warning(
                f"Zep 429 (attempt {attempt + 1}/{_MAX_RETRIES}); "
                f"sleeping {wait:.1f}s before retry"
            )
            time.sleep(wait)
        return response

    HttpClient.request = request_with_retry
    _PATCHED = True
    logger.info("Zep retry-on-429 patch installed")
