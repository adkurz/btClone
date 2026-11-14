"""Alphabetical ordering for user-visible names."""

from unicodedata import combining, normalize


def name_order(name: str) -> tuple[str, str, str]:
    """Group accented letters with their base letters and break ties by spelling."""
    folded = normalize("NFD", name.casefold())
    base = "".join(character for character in folded if not combining(character))
    return base, folded, name
