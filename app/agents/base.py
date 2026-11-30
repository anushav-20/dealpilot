import time
from dataclasses import dataclass, field


@dataclass
class AgentResult:
    output: dict
    input_tokens: int = 0
    output_tokens: int = 0
    meta: dict = field(default_factory=dict)


class TransientAgentError(Exception):
    """Raised by an agent for failures worth retrying (rate limits, timeouts)."""


def run_with_retry(fn, *args, attempts: int = 3, backoff: float = 0.0):
    """Returns (AgentResult | None, attempts_used, duration_ms, error)."""
    start, last = time.perf_counter(), None
    for i in range(1, attempts + 1):
        try:
            res = fn(*args)
            return res, i, int((time.perf_counter() - start) * 1000), None
        except TransientAgentError as e:
            last = str(e)
            if backoff:
                time.sleep(backoff * 2 ** (i - 1))
        except Exception as e:  # non-retryable
            return None, i, int((time.perf_counter() - start) * 1000), f"{type(e).__name__}: {e}"
    return None, attempts, int((time.perf_counter() - start) * 1000), f"gave up after {attempts} attempts: {last}"
