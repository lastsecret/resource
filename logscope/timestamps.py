"""Normalize RFC3339 timestamps for datetime.fromisoformat on Python 3.9+."""
import re
from datetime import datetime


def parse_timestamp(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    normalized = re.sub(
        r"\.(\d+)(?=[+-]\d\d:\d\d$)",
        lambda match: "." + match[1][:6].ljust(6, "0"),
        normalized,
    )
    return datetime.fromisoformat(normalized)
