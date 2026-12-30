#!/usr/bin/env python3
"""Check organization policy docs; never execute documented commands."""
import posixpath
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\s]+)\)")
FENCE = re.compile(r"(?ms)^[ \t]*\x60\x60\x60([\w+-]*)[ \t]*\n(.*?)^[ \t]*\x60\x60\x60[ \t]*$")

def check_links(path, doc, files):
    errors = []
    for raw in LINK.findall(doc):
        url = urlsplit(raw)
        if url.scheme in {"http", "https"} and url.netloc:
            continue
        if not url.scheme and not url.netloc and not raw.startswith("/"):
            if not url.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(url.path)))
            if target in files and not target.startswith("../"):
                continue
        errors.append(f"{path}: invalid local link")
    return errors

def check_shell(path, body):
    # Parse only; -n does not execute commands in documentation.
    proc = subprocess.run(["bash", "--noprofile", "--norc", "-n"], input=body,
                          text=True, capture_output=True, timeout=5, env={"PATH": "/usr/bin:/bin"})
    return [] if proc.returncode == 0 else [f"{path}: invalid shell example"]

def read_files(root):
    result = {}
    for entry in root.rglob("*"):
        if ".git" in entry.relative_to(root).parts:
            continue
        if entry.is_symlink():
            raise ValueError("Symlinks not supported by this validator")
        if entry.is_file() and entry.suffix in {".md", ".py", ".yaml", ".yml", ".json"}:
            if not entry.resolve().is_relative_to(root):
                raise ValueError("Unsafe filesystem entry")
            result[entry.relative_to(root).as_posix()] = entry.read_text(encoding="utf-8")
    return result

def validate(files):
    errors = []
    readme = files.get("README.md", "")
    policy = files.get("CONTRIBUTING.md", "")
    if not readme.strip() or not policy.strip():
        errors.append("README.md and CONTRIBUTING.md must be present and nonempty")
    if LINK.findall(readme).count("CONTRIBUTING.md") != 1:
        errors.append("README.md: expected one canonical CONTRIBUTING.md link")
    for title in ("## Выбор ветки", "## От задачи до слияния"):
        if title not in policy:
            errors.append("CONTRIBUTING.md: missing required section")
    required = ("только через pull request", "feature/", "hotfix/",
                "Автор и ревьюер работают независимо",
                "положительного независимого ревью", "устранения блокирующих замечаний",
                "прохождения обязательных проверок проекта")
    for statement in required:
        if statement not in policy:
            errors.append("CONTRIBUTING.md: missing organization workflow requirement")
    if policy.count("```bash") != 1:
        errors.append("CONTRIBUTING.md: expected branch example")
    for path, doc in files.items():
        if path.endswith(".md"):
            errors.extend(check_links(path, doc, files))
            for lang, block in FENCE.findall(doc):
                if lang in {"bash", "sh", "shell"}:
                    errors.extend(check_shell(path, block))
    return errors

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "README.md": "[Instructions](CONTRIBUTING.md)",
            "CONTRIBUTING.md": """## Выбор ветки
только через pull request; feature/; hotfix/
## От задачи до слияния
Автор и ревьюер работают независимо
положительного независимого ревью
устранения блокирующих замечаний
прохождения обязательных проверок проекта
```bash
git fetch origin
```
""",
        }
    def test_valid(self):
        self.assertEqual(validate(self.files), [])
    def test_missing_policy(self):
        del self.files["CONTRIBUTING.md"]
        self.assertTrue(validate(self.files))
    def test_broken_link(self):
        self.files["README.md"] = "[Instructions](../outside.md)"
        self.assertTrue(validate(self.files))
    def test_missing_independent_review(self):
        self.files["CONTRIBUTING.md"] = self.files["CONTRIBUTING.md"].replace("Автор и ревьюер работают независимо", "")
        self.assertTrue(validate(self.files))
    def test_bad_shell_syntax(self):
        self.files["CONTRIBUTING.md"] = self.files["CONTRIBUTING.md"].replace("git fetch origin", "if then")
        self.assertTrue(validate(self.files))

def main():
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PolicyTests)).wasSuccessful():
        return 1
    errors = validate(read_files(Path(__file__).resolve().parents[1]))
    for error in errors:
        print(error)
    if errors:
        return 1
    print("Organization policy docs validated")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
