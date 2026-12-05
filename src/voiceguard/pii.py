"""PII detection and masking. Digits spoken as words are NOT detected."""
import re

_DIGIT_RUN = re.compile(r"(?<![A-Za-z0-9])\d(?:[ -]?\d)+(?![A-Za-z0-9])")
_PAN = re.compile(r"\b[A-Z]{5}[ -]?\d{4}[ -]?[A-Z]\b", re.I)
_OTP = re.compile(
    r"\b(?:otp|one[ -]time password|cvv|pin)\b\D{0,20}\b\d{3,8}\b"
    r"|\b(?:share|tell|send|batao|bataiye|bataye|bhejo)\b.{0,25}\b(?:otp|cvv|pin number)\b"
    r"|\b(?:otp|cvv)\b.{0,25}\b(?:batao|bataiye|bataye|bhejo|share kar\w*)\b",
    re.I,
)
_NEGATED = re.compile(r"\b(?:never|do not|don't|will not|won't|mat|kabhi nahi)\b", re.I)


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def detect(text: str) -> list[str]:
    kinds = set()
    for match in _DIGIT_RUN.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if len(digits) == 12:
            kinds.add("PII_AADHAAR")
        elif 13 <= len(digits) <= 19 and _luhn(digits):
            kinds.add("PII_CARD")
    if _PAN.search(text):
        kinds.add("PII_PAN")
    for sentence in re.split(r"[.!?]", text):
        if _OTP.search(sentence) and not _NEGATED.search(sentence):
            kinds.add("PII_OTP")
    return sorted(kinds)


def mask(text: str) -> str:
    """Remove identifiers before evidence is stored or displayed."""
    text = _PAN.sub("[PAN]", text)
    return re.sub(r"\d(?:[ -]?\d){2,}", "[NUM]", text)
