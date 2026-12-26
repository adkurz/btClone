"""Editable drafts for new profiles based on existing settings."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from btclone.domain.mounts import MountProfile
from btclone.domain.transfers import TransferProfile
from btclone.ui.name_order import name_order


def copy_draft[P: (MountProfile, TransferProfile)](
    original: P, profiles: Sequence[P], _: Callable[[str], str]
) -> P:
    """Reserve room for the counter even when the source name fills the field."""
    limit = 128 if isinstance(original, MountProfile) else 120
    names = {name_order(p.name)[1] for p in profiles}
    base = _("Copy of %(name)s") % {"name": original.name}
    name = base[:limit].rstrip()
    number = 1
    while name_order(name)[1] in names:
        number += 1
        suffix = f" ({number})"
        name = base[: limit - len(suffix)].rstrip() + suffix
    return replace(original, profile_id=str(uuid4()), name=name)


def unused_folder(parent: str, label: str, targets: tuple[str, ...]) -> str:
    """Account for labels that coincide after sanitization or truncation."""
    used = {Path(target) for target in targets}
    candidate = label
    number = 1
    while Path(parent) / candidate in used:
        number += 1
        candidate = f"{label} ({number})"
    return candidate
