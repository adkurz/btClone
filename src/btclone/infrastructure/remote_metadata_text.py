"""Contextual lookup for presentation text supplied by rclone."""

import gettext

from btclone.domain.remotes import Option, Provider

DOMAIN = "rclone_options"
COMMON_LABEL = "option/label"


def option_context(
    backend: str, option: Option, kind: str, value: str | None = None
) -> str:
    context = f"{backend}/{option.name}/{kind}"
    if option.provider or value is not None:
        context += f"/{option.provider!r}"
    if value is not None:
        context += f"/{value!r}"
    return context


class RemoteMetadataText:
    """Scope display lookups to one backend; return the live source on a miss."""

    def __init__(
        self, backend: str, catalog: gettext.NullTranslations | None = None
    ) -> None:
        self.backend = backend
        # Runtime metadata belongs to the separate rclone catalog. Its source
        # messages are exported by the metadata extractor, outside Babel's
        # static extraction of application-owned text.
        self.lookup = (
            catalog if catalog is not None else gettext.NullTranslations()
        ).pgettext

    def description(self, provider: Provider) -> str:
        return self.lookup(f"{self.backend}/description", provider.description)

    def label(self, option: Option) -> str:
        label = self.lookup(option_context(self.backend, option, "label"), option.name)
        if label == option.name:
            label = self.lookup(COMMON_LABEL, option.name)
        return label

    def help(self, option: Option) -> str:
        return self.lookup(option_context(self.backend, option, "help"), option.help)

    def example_label(self, option: Option, value: str) -> str:
        if not any(example == value for example, _ in option.examples):
            return value
        return self.lookup(option_context(self.backend, option, "choice", value), value)

    def example_help(self, option: Option, value: str, source: str) -> str:
        return self.lookup(
            option_context(self.backend, option, "example", value), source
        )
