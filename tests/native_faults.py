"""Test-only callable Win32 ABI fixtures; never load or launch external installers."""

from types import SimpleNamespace


class Api:
    def __init__(self, function):
        self.function = function

    def __call__(self, *arguments):
        return self.function(*arguments)


def library(**functions):
    return SimpleNamespace(
        **{name: Api(function) for name, function in functions.items()}
    )
