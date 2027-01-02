"""The one rule for a complete profile, shared by sign-in and the profile pages."""
from typing import Any, Mapping, Optional

_REQUIRED = ("phone", "department", "gender", "language", "profile_image_path")
PROFILE_FIELDS = ("batch_year", "academic_year", *_REQUIRED)


def is_profile_complete(student: Optional[Mapping[str, Any]]) -> bool:
    if not student:
        return False

    def filled(field: str) -> bool:
        return bool(str(student.get(field) or "").strip())

    return (filled("batch_year") or filled("academic_year")) and all(filled(f) for f in _REQUIRED)
