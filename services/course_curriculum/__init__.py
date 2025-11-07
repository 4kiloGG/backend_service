"""High-level interface for the redesigned course curriculum domain."""

from .reader import get_offering_curriculum, get_week_with_sessions, get_current_session_window
from .writer import (
    create_offering,
    update_offering,
    create_week,
    toggle_week_publish,
    create_chapter,
    list_chapters,
    create_chapter_session,
    list_sessions_for_week,
    create_session_block,
    attach_resource_to_block,
    update_chapter_session,
    delete_chapter_session,
    update_session_block,
    delete_session_block,
    update_session_resource,
    delete_session_resource,
)

__all__ = [
    "get_offering_curriculum",
    "get_week_with_sessions",
    "get_current_session_window",
    "create_offering",
    "update_offering",
    "create_week",
    "toggle_week_publish",
    "create_chapter",
    "list_chapters",
    "create_chapter_session",
    "list_sessions_for_week",
    "create_session_block",
    "attach_resource_to_block",
    "update_chapter_session",
    "delete_chapter_session",
    "update_session_block",
    "delete_session_block",
    "update_session_resource",
    "delete_session_resource",
]
