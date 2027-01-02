"""One JSON completion call that survives free-tier limits and bad JSON."""
import logging
import re
import time

import litellm

logger = logging.getLogger(__name__)

MAX_TRIES = 8


def _retry_delay(message: str) -> float:
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", message)
    if not m:
        return 20.0
    return int(m.group(1) or 0) * 60 + float(m.group(2)) + 1.0


def complete_json(model: str, prompt: str) -> str:
    """Return the JSON object text. Raises if the model cannot be reached."""
    kwargs = {"response_format": {"type": "json_object"}}
    if "gpt-oss" in model:
        kwargs["reasoning_effort"] = "low"
        kwargs["allowed_openai_params"] = ["reasoning_effort"]
    last = None
    for attempt in range(MAX_TRIES):
        try:
            response = litellm.completion(
                model=model, messages=[{"role": "user", "content": prompt}], **kwargs)
            raw = response.choices[0].message.content or ""
            start, end = raw.find("{"), raw.rfind("}")
            if start == -1 or end <= start:
                last = ValueError("reply had no JSON object")
                continue
            return raw[start:end + 1]
        except litellm.RateLimitError as e:
            last = e
            if "per day" in str(e) or "PerDay" in str(e):
                raise RuntimeError(f"Daily token limit reached for {model}: {e}") from e
            delay = _retry_delay(str(e))
            logger.info(f"Rate limit, waiting {delay:.0f}s")
            time.sleep(delay)
        except (litellm.ServiceUnavailableError, litellm.InternalServerError,
                litellm.Timeout, litellm.APIConnectionError) as e:
            # Temporary provider trouble: wait longer each time, then try again.
            last = e
            delay = min(10 * 2 ** attempt, 60)
            logger.info(f"Model unavailable, waiting {delay}s")
            time.sleep(delay)
        except litellm.BadRequestError as e:
            last = e
            if "json_validate_failed" not in str(e):
                raise
            # Groq's strict JSON mode rejected the reply: ask again without it.
            kwargs.pop("response_format", None)
    raise RuntimeError(f"LLM call failed after {MAX_TRIES} tries: {last}")
