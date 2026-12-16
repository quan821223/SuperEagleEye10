"""Check the project's published GitHub releases on demand."""

import json
import logging
import re
from http.client import HTTPException
from urllib.request import Request, urlopen

LOGGER = logging.getLogger("SuperEagleEye")
REPOSITORY = "quan821223/SuperEagleEye10"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases/tag"
VERSION_PATTERN = re.compile(r"v?([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})")


def check_for_update(current_version: str) -> tuple[str, str]:
    """Return a status and the tag of a newer stable release, if found."""
    current = VERSION_PATTERN.fullmatch(current_version)
    if current is None:
        return "unavailable", ""
    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "SuperEagleEye"},
    )
    try:
        with urlopen(request, timeout=5) as response:
            release = json.loads(response.read(1024 * 1024))
    except (OSError, ValueError, HTTPException) as exc:
        LOGGER.debug("release_check_failed error=%s", exc)
        return "unavailable", ""
    if not isinstance(release, dict):
        return "unavailable", ""
    tag = release.get("tag_name")
    latest = VERSION_PATTERN.fullmatch(tag) if isinstance(tag, str) else None
    if latest is None or release.get("draft") or release.get("prerelease"):
        return "unavailable", ""
    if tuple(map(int, latest.groups())) > tuple(map(int, current.groups())):
        return "update", tag
    return "current", ""
