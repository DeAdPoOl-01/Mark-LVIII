"""Bind file-processing requests to the file explicitly selected in the UI.

The model may choose an operation, but it must not choose an arbitrary local
path. The UI supplies the selected file and this helper overwrites any
model-provided path (including clearing it when nothing is selected).
"""

from __future__ import annotations


def bind_selected_file(arguments: dict | None, selected_file: str | None) -> dict:
    """Return copied arguments with file_path bound only to the UI selection."""
    bound = dict(arguments or {})
    bound["file_path"] = str(selected_file).strip() if selected_file else ""
    return bound
