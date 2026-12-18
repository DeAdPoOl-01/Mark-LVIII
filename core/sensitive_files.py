"""Conservative local-file protection before content is sent to an AI model."""

from __future__ import annotations

from pathlib import Path


_SECRET_DIRECTORIES = {
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".git",
}
_SECRET_CONFIG_SUBDIRECTORIES = {"gcloud", "gh", "rclone"}
_SECRET_FILENAMES = {
    "credentials", "credential", ".netrc", ".npmrc", ".pypirc",
    ".git-credentials", "auth.json", "cookies", "cookies.sqlite",
    "login data", "web data", "local state", "logins.json", "key4.db", "cert9.db",
}


def sensitive_file_reason(path: str | Path) -> str:
    """Return why a path must not be disclosed, or an empty string if allowed.

    Fails closed if the path cannot be resolved or the protection rules cannot
    be loaded. This check is about disclosure, not ordinary local file access.
    """
    try:
        resolved = Path(path).expanduser().resolve()
        parts = [part.casefold() for part in resolved.parts]
        if any(part in _SECRET_DIRECTORIES for part in parts):
            return "the path is inside a credential store"
        for index, part in enumerate(parts[:-1]):
            if part == ".config" and parts[index + 1] in _SECRET_CONFIG_SUBDIRECTORIES:
                return "the path is inside a credential configuration store"
        if resolved.name.casefold() in _SECRET_FILENAMES:
            return "the file is a local credential store"
        from core.code_checks import Protection
        return Protection(resolved.parent).reason(resolved.name)
    except Exception:
        return "could not verify whether this file contains secrets"
