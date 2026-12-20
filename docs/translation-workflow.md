# Translating btClone

Use this guide to improve a translation, add a language or update the catalogs
after changing English text in the application.

btClone uses GNU gettext at runtime and Babel to maintain two sets of catalogs.
Choose the file according to **who supplies the text**. A single dialog can
use both.

| What you want to translate | File | Coverage |
| --- | --- | --- |
| btClone menus, dialog titles, instructions, errors and status messages | `btclone.po` | Translate every active message in each language. English comes from the Python source. |
| Provider descriptions, option labels, help and choices supplied by rclone | `rclone_options.po` | Translate individual entries as needed. Missing translations fall back to English or the original rclone value. |

## 1. Prepare the repository

Run the PowerShell commands from the repository root on Windows x64. Use
`uv` and the CPython version in [`.python-version`](../.python-version).
The [source setup instructions](../README.md#run-from-source) cover interpreter
discovery. Install the locked dependencies, including wxPython and Babel, and
check that both translation tools are available.

```powershell
uv sync --locked
uv run --locked python scripts/translations.py --help
uv run --locked python scripts/rclone_translations.py --help
```

The [locale directory](../src/btclone/resources/locale/) contains the English
application template and the editable translation files.

```text
src/btclone/resources/locale/
├── btclone.pot
├── de/LC_MESSAGES/
│   ├── btclone.po
│   └── rclone_options.po
├── en/LC_MESSAGES/
│   └── rclone_options.po
└── rclone_options.LICENSE.txt
```

Edit UTF-8 PO files in a gettext editor such as Poedit or a text editor.
Compilation creates a binary MO file beside each PO file. btClone reads
the MO files at startup. Git ignores them.

## 2. Translate the application

### Improve an existing translation

For German, open [`de/LC_MESSAGES/btclone.po`](../src/btclone/resources/locale/de/LC_MESSAGES/btclone.po).
Find the English text and edit its `msgstr`. If only the translation changes,
skip extraction and template updates. Continue with the
[translation rules](#3-translation-rules) and [validation](#5-validate-and-test).

If the English wording needs to change, [update the Python source](#6-update-catalogs-after-source-changes)
first. Editing the English text in a PO file breaks the lookup.

### Add a language

Use a Babel locale code such as `nl` or `fr_CA`. Check that the template is
current and that the destination PO file does not already exist. Run
`pybabel init` **once** for the new language. Replace `fr_CA` with your locale.

```powershell
uv run --locked python scripts/translations.py check
$locale = "src/btclone/resources/locale"
uv run --locked pybabel init -D btclone -i "$locale/btclone.pot" -d $locale -l fr_CA
```

This creates `fr_CA/LC_MESSAGES/btclone.po` under the locale directory.
Review the header and translate every active entry. While any application
catalog is incomplete, validation stops compilation for all application
languages. The tests discover new PO files automatically. Once compiled, the
language appears in Preferences on the next launch.

## 3. Translation rules

### Read the entry in context

```po
#: ui/frame.py:98
msgid "&Preferences...\tCtrl+,"
msgstr "&Einstellungen...\tCtrl+,"
```

The `#:` line points to the source file under `src/btclone/`. Check the
surrounding code if the English text is ambiguous. Preserve source references,
comments, `msgid`, `msgid_plural` and any `msgctxt`. A context distinguishes
different uses of the same text.

Keep the tab escape (`\t`) and the shortcut after it. In wxPython, `&` marks
the following letter as a keyboard mnemonic. You can move it to a natural
letter in the translation. Check for conflicts within the same menu or among
controls available together. A literal ampersand is written as `&&`.

Follow the terminology in the [German manual](manual-de.md). For example,
*Remote* is *Verbindung*, *Remote type* is *Verbindungstyp*, *Mounts* is
*Einbindungen* and *Transfer profiles* is *Übertragungsprofile*. Keep
user-defined names, paths, command flags and technical keys unchanged.

### Preserve placeholders and fill every plural form

```po
#, python-format
msgid "Change %(path)s?"
msgstr "%(path)s ändern?"
```

btClone inserts the path after translation. You can move `%(path)s` within the
sentence. Keep the entire placeholder, including its name and type, intact.
Preserve intentional line breaks such as `\n`.

```po
msgid "Remove the selected work file and its empty operation folder?"
msgid_plural "Remove the %(count)s selected work files and their empty operation folders?"
msgstr[0] "Die ausgewählte Arbeitsdatei und ihren leeren Vorgangsordner entfernen?"
msgstr[1] "Die %(count)s ausgewählten Arbeitsdateien und ihre leeren Vorgangsordner entfernen?"
```

Here only the plural contains `%(count)s`. Fill each `msgstr[n]` according to
the target language's `Plural-Forms` header. Languages can have different
numbers of forms and assign counts to different indices. If Babel changes a
rule, review the [plural migration notes](TESTING.md#catalog-workflow).

Review any `fuzzy` suggestion against the source before clearing the flag.
In a multiline entry, `msgstr ""` followed by quoted text starts the translation.
An entry with no translated text on any line is untranslated.

## 4. Translate rclone provider text

For an existing entry, edit its `msgstr` in the language's
`rclone_options.po`. Both English and German have a catalog here because even
English users benefit from readable labels for technical keys.

```po
msgctxt "option/label"
msgid "access_key_id"
msgstr "Zugriffsschlüssel-ID"
```

This label is shared across providers. A more specific label for the backend,
option and provider variant takes precedence. Translating a choice changes its
display label only. btClone still sends the original value to rclone.

### Add entries from an installed rclone

To find a new option or changed help text, export public metadata from the
external rclone version you want to support. Use its absolute path. The example
uses the executable on `PATH`. The extractor runs `config providers` with
`--config NUL --ask-password=false`. It needs no personal configuration.

```powershell
New-Item -ItemType Directory -Force -Path target | Out-Null
$rclone = (Get-Command rclone.exe).Source
uv run --locked python scripts/rclone_translations.py extract --rclone $rclone --output target/rclone-options.pot
```

If the language has no `rclone_options.po` yet, generate a temporary catalog
to obtain the correct language header. Replace `fr_CA` with your locale.

```powershell
uv run --locked pybabel init -D rclone_options -i target/rclone-options.pot -d target -l fr_CA
```

Create `src/btclone/resources/locale/fr_CA/LC_MESSAGES/rclone_options.po`.
Copy only the header from `target/fr_CA/LC_MESSAGES/rclone_options.po` up to
the first blank line after the header fields. Include the upstream license
reference from the [German catalog](../src/btclone/resources/locale/de/LC_MESSAGES/rclone_options.po).

### Select and translate entries

Copy the entries you plan to translate from `target/rclone-options.pot` into
the language's `rclone_options.po` and fill in each `msgstr`.

Preserve the exact `msgctxt` and `msgid`, including punctuation and whitespace.
If rclone changes the English help, review the newly extracted entry. Until
it matches, btClone shows the current English help. Leave product names, URLs
and region codes unchanged. Omit entries that need no translation.

## 5. Validate and test

Check and compile both sets of catalogs before starting btClone from source.
These commands work without an installed rclone.

```powershell
uv run --locked python scripts/translations.py check
uv run --locked python scripts/translations.py compile
uv run --locked python scripts/rclone_translations.py check
uv run --locked python scripts/rclone_translations.py compile
```

The application check compares the active messages and contexts with the
Python source and template. It rejects missing translations, fuzzy entries,
invalid placeholders and incorrect plural rules. The rclone check allows
gaps but requires contextual singular entries, valid formatting and no fuzzy
translations. Both compile commands validate their catalogs before writing MO
files. After a failed check, an older MO file may still be on disk.

```powershell
uv run --locked python scripts/build_documentation.py
uv run --locked btclone
```

1. Open **Tools > Preferences...** (`Ctrl+,`). On **General**, select the
   language and save with **Apply** or **OK**.
2. When it is safe to stop active work, choose **File > Exit application**
   (`Ctrl+Q`). Closing the window can leave btClone running in the notification
   area. Run `uv run --locked btclone` again.
3. Check labels, shortcuts, mnemonics, screen reader announcements and longer
   text at higher display scaling. Try singular and plural counts. For provider
   text, check the relevant backend and variant with disposable test data.

Each catalog uses the selected locale, its parent and then English. For
example, `fr_CA` can use a French application catalog and Canadian French
provider help. Preferences marks a language as rclone-only if the application
falls back to English.

Run the quick development checks and review the changed files.

```powershell
uv run --locked python scripts/check.py --quick
git diff --check
git status --short
```

The quick checks include catalog validation, compilation and automated
translation tests. Include changed PO files and the application POT when
applicable. Leave generated MO files and temporary exports out of Git.

### Full checks and Windows builds

For a release, follow the [test prerequisites](TESTING.md#environment-and-prerequisites)
and [Windows packaging instructions](TESTING.md#real-integration-and-packaging).
The installer build requires Inno Setup 7.

```powershell
uv run --locked python scripts/check.py
uv run --locked python scripts/package.py --smoke
```

Packaging compiles both sets of catalogs automatically. Native UI and packaged
workflow tests run in English only, so check the translated interface manually.

## 6. Update catalogs after source changes

For developers changing btClone's English text, use complete English literals
with `_` or `gettext`, `ngettext` for counts and `pgettext` for distinct
contexts. Translate when presenting the message, after the language has been
selected. Insert named values afterward, for example
`_("Change %(path)s?") % {"path": path}`. Avoid f-strings inside translation
calls and never put secrets in messages. Keep stored values and rclone
arguments independent of the display language.

```powershell
uv run --locked python scripts/translations.py extract
uv run --locked python scripts/translations.py update
```

`extract` regenerates `btclone.pot`. `update` merges messages from the current
Python source into every existing `btclone.po`, preserving unchanged
translations. Review the diff, translate new entries, resolve fuzzy matches
and review obsolete entries marked `#~`. Include the German translation with
each source change. Finish with [validation and testing](#5-validate-and-test).
