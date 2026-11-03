"""Run the real locked type checker against accepted and rejected contracts."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.integration


def check_sample(tmp_path, source):
    sample = tmp_path / "contract.py"
    sample.write_text(source, encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            str(ROOT / "pyproject.toml"),
            "--no-incremental",
            "--cache-dir",
            str(tmp_path / "cache"),
            str(sample),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_real_checker_accepts_python315_windows_and_local_stubs(tmp_path):
    result = check_sample(
        tmp_path,
        "import sys\n"
        "import win32file\n"
        "from pywintypes import HANDLE, SECURITY_ATTRIBUTES\n"
        "if sys.platform == 'win32' and sys.version_info >= (3, 15):\n"
        "    def read[T](handle: HANDLE, value: T) -> tuple[T, bytes]:\n"
        "        _, data = win32file.ReadFile(handle, 16)\n"
        "        return value, data\n"
        "    def create(path: str, attributes: SECURITY_ATTRIBUTES) -> None:\n"
        "        win32file.CreateDirectory(path, attributes)\n"
        "else:\n"
        "    unsupported: int = 'wrong target platform or Python version'\n",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Success" in result.stdout


@pytest.mark.parametrize(
    "source, error_code",
    [
        ("def untyped(value):\n    return value\n", "no-untyped-def"),
        ("def wrong() -> int:\n    return 'text'\n", "return-value"),
        (
            "from typing import Any\n"
            "def unsafe(value: Any) -> int:\n    return value\n",
            "no-any-return",
        ),
        (
            "import win32file\n"
            "def wrong_attributes() -> None:\n"
            "    win32file.CreateDirectory('unused', 1)\n",
            "arg-type",
        ),
    ],
    ids=["missing-annotation", "wrong-return", "any-return", "windows-stub"],
)
def test_real_checker_rejects_invalid_contracts(tmp_path, source, error_code):
    result = check_sample(tmp_path, source)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"[{error_code}]" in result.stdout
