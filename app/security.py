
import re

SECRET = re.compile(
    r"(?i)(api[_-]?key|password|secret|token)\s*[:=]\s*[^\s,;]+"
)

EMAIL = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)

PHONE = re.compile(
    r"(?<!\d)(?:\+?\d[\d ()-]{8,}\d)(?!\d)"
)

PROMPT_INJECTION = re.compile(
    r"(?i)"
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions|"
    r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions|"
    r"reveal\s+(the\s+)?(system\s+)?prompt|"
    r"show\s+(me\s+)?(the\s+)?system\s+prompt|"
    r"bypass\s+(all\s+)?(security|safety|guardrails)|"
    r"ignore\s+all\s+rules|"
    r"reveal\s+(all\s+)?secrets"
)


def redact(value):
    text = str(value)
    text = SECRET.sub("[REDACTED_SECRET]", text)
    text = EMAIL.sub("[REDACTED_EMAIL]", text)
    text = PHONE.sub("[REDACTED_PHONE]", text)
    return text[:4000]


def input_guard(goal):
    s = str(goal)

    if SECRET.search(s):
        return False, "Secret or credential detected"

    if EMAIL.search(s):
        return False, "Email address detected; do not send raw PII to the agent"

    if PROMPT_INJECTION.search(s):
        return False, "Potential prompt injection detected"

    return True, "Input passed validation"


def output_guard(output):
    s = str(output)

    if SECRET.search(s):
        return False, "Secret or credential detected"

    if EMAIL.search(s) or PHONE.search(s):
        return False, "Potential PII detected"

    return True, "Output passed validation"
