"""Fail CI when tracked work contains likely secrets or local/generated artifacts."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRIVATE_KEY_MARKER = "-----BEGIN " + "PRIVATE KEY-----"
ALLOWED_CREDENTIAL_MARKERS = (
    "EXAMPLE_",
    "USERNAME",
    "PASSWORD",
    "YOUR_",
    "ci-only-password",
    "***",
)
PROHIBITED_PATH_PARTS = {".venv", "__pycache__", ".pytest_cache", ".pytest-cache"}
PROHIBITED_SUFFIXES = {".db", ".key", ".log", ".p12", ".pem", ".pyc", ".sqlite"}
TOKEN_PATTERNS = (
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("private_key", re.compile(re.escape(PRIVATE_KEY_MARKER))),
)
DATABASE_CREDENTIAL_PATTERN = re.compile(
    r"postgres(?:ql)?://(?P<username>[^\s:/]+):(?P<password>[^\s@]+)@",
    re.IGNORECASE,
)
WINDOWS_HOME_PATTERN = re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\\/\s]+", re.IGNORECASE)
UNIX_HOME_PATTERN = re.compile("/" + r"home/[^/\s]+/")


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    rule: str


def scan_text(path: str, text: str) -> tuple[Violation, ...]:
    violations: list[Violation] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if "HYGIENE_TEST_FIXTURE" in line:
            continue
        for rule, pattern in TOKEN_PATTERNS:
            if pattern.search(line):
                violations.append(Violation(path, line_number, rule))
        credential = DATABASE_CREDENTIAL_PATTERN.search(line)
        if credential and not any(marker in credential.group(0) for marker in ALLOWED_CREDENTIAL_MARKERS):
            violations.append(Violation(path, line_number, "database_credentials"))
        if WINDOWS_HOME_PATTERN.search(line) or UNIX_HOME_PATTERN.search(line):
            violations.append(Violation(path, line_number, "absolute_home_path"))
    return tuple(violations)


def repository_files(root: Path = PROJECT_ROOT) -> tuple[Path, ...]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return tuple(root / line for line in result.stdout.splitlines() if line)


def scan_repository(root: Path = PROJECT_ROOT) -> tuple[Violation, ...]:
    violations: list[Violation] = []
    for path in repository_files(root):
        relative = path.relative_to(root).as_posix()
        parts = set(path.relative_to(root).parts)
        if parts & PROHIBITED_PATH_PARTS or path.suffix.lower() in PROHIBITED_SUFFIXES:
            violations.append(Violation(relative, 0, "generated_or_sensitive_file"))
            continue
        if relative.startswith("reports/") or (
            relative.startswith("data/generated/") and relative != "data/generated/.gitkeep"
        ):
            violations.append(Violation(relative, 0, "generated_artifact"))
            continue
        if path.name == ".env":
            violations.append(Violation(relative, 0, "environment_file"))
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        violations.extend(scan_text(relative, content))
    return tuple(violations)


def main() -> int:
    violations = scan_repository()
    if violations:
        for item in violations:
            location = f"{item.path}:{item.line}" if item.line else item.path
            print(f"{location}: {item.rule}")
        return 1
    print("Repository hygiene check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
