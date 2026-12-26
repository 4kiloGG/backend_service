"""Shared account-related schemas and enums."""

from enum import Enum


class AccountStatus(str, Enum):
    """Lifecycle states that control account access."""

    PENDING = "pending"
    ACTIVE = "active"
    REJECTED = "rejected"
    DISABLED = "disabled"
    GRADUATED = "graduated"
