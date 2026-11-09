"""Select runtime data in the freshly assembled PyInstaller package."""

from pathlib import Path, PurePosixPath

from babel.core import Locale, get_global


def _babel_locale_ids(languages: set[str]) -> set[str]:
    """Keep Babel's resolved locales and their CLDR inheritance data."""
    parents = get_global("parent_exceptions")
    required = {"root"}
    for language in languages:
        code = str(Locale.parse(language))
        while code not in required:
            required.add(code)
            code = parents.get(code) or code.rpartition("_")[0] or "root"
    return required


def trim_runtime_resources(internal: Path, catalogs: tuple[str, ...]) -> None:
    """Trim the checked, private build before running its packaged smoke tests."""
    languages = {"en", "de"}
    languages.update(
        PurePosixPath(name).parts[0] for name in catalogs if name.endswith(".mo")
    )
    babel_locales = _babel_locale_ids(languages)
    for data in (internal / "babel/locale-data").glob("*.dat"):
        if data.stem not in babel_locales:
            data.unlink()

    # Keep regional wx catalogs of each shipped language, since wx may use a
    # platform-specific spelling or fall back from a region to the base locale.
    wx_languages = {code.partition("_")[0] for code in languages | babel_locales}
    wx_root = internal / "wx"
    for catalog in (wx_root / "locale").glob("*/LC_MESSAGES/*.mo"):
        code = catalog.relative_to(wx_root / "locale").parts[0]
        if code.replace("@", "_").partition("_")[0] not in wx_languages:
            catalog.unlink()
    for pattern in ("*.pyi", "include/**/*.h", "py/**/*", "lib/agw/data/**/*"):
        for path in wx_root.glob(pattern):
            if path.is_file():
                path.unlink()
