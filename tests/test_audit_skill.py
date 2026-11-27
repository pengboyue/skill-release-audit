"""Behavior tests for the skill release auditor."""

from __future__ import annotations

import io
import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_skill  # noqa: E402


SKILL_TEMPLATE = """---
name: {name}
description: Audits a skill package before release with clear evidence and fixes.
status: active
layer: 1
schema_version: 3.0
---

# Sample Skill

Run the audit script.
"""


def make_skill(
    root: Path,
    name: str = "sample-skill",
    *,
    include_readme: bool = True,
    include_changelog: bool = True,
    include_license: bool = True,
    include_tests: bool = True,
) -> Path:
    skill = root / name
    (skill / "scripts").mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL_TEMPLATE.format(name=name), encoding="utf-8")
    (skill / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    (skill / "scripts" / "run.py").write_text("print('ok')\n", encoding="utf-8")
    if include_readme:
        (skill / "README.md").write_text("# Sample\n", encoding="utf-8")
    if include_changelog:
        (skill / "CHANGELOG.md").write_text("# Changelog\n\n## 1.0.0\n", encoding="utf-8")
    if include_license:
        (skill / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    if include_tests:
        (skill / "tests").mkdir()
        (skill / "tests" / "test_smoke.py").write_text(
            "def test_smoke():\n    assert True\n", encoding="utf-8"
        )
    return skill


def zip_directory(source: Path, destination: Path) -> Path:
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(source).as_posix())
    return destination


def codes(report: audit_skill.AuditReport) -> set[str]:
    return {finding.code for finding in report.findings}


class ReportTests(unittest.TestCase):
    def test_report_is_sorted_and_counted(self) -> None:
        report = audit_skill.AuditReport("sample", "directory")
        report.add("Z-INFO", "info", "z.md", "info")
        report.add("B-WARN", "warning", "b.md", "warn")
        report.add("A-ERROR", "error", "a.md", "error")

        data = report.to_dict()

        self.assertEqual(report.status, "fail")
        self.assertEqual(data["summary"], {"errors": 1, "warnings": 1, "infos": 1})
        self.assertEqual(
            [finding["code"] for finding in data["findings"]],
            ["A-ERROR", "B-WARN", "Z-INFO"],
        )


class MetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_valid_skill_passes(self) -> None:
        skill = make_skill(self.root)

        report = audit_skill.audit_target(skill)

        self.assertEqual(report.status, "pass", report.to_dict())

    def test_missing_skill_file_is_error(self) -> None:
        skill = make_skill(self.root)
        (skill / "SKILL.md").unlink()

        report = audit_skill.audit_target(skill)

        self.assertIn("STRUCT001", codes(report))
        self.assertEqual(report.status, "fail")

    def test_missing_frontmatter_is_error(self) -> None:
        skill = make_skill(self.root)
        (skill / "SKILL.md").write_text("# No metadata\n", encoding="utf-8")

        report = audit_skill.audit_target(skill)

        self.assertIn("STRUCT002", codes(report))

    def test_empty_skill_file_is_error_without_crashing(self) -> None:
        skill = make_skill(self.root)
        (skill / "SKILL.md").write_text("", encoding="utf-8")

        report = audit_skill.audit_target(skill)

        self.assertIn("STRUCT002", codes(report))

    def test_missing_name_and_description_are_errors(self) -> None:
        skill = make_skill(self.root)
        (skill / "SKILL.md").write_text("---\nstatus: active\n---\n# Sample\n", encoding="utf-8")

        report = audit_skill.audit_target(skill)

        self.assertIn("META001", codes(report))
        self.assertIn("META002", codes(report))

    def test_name_mismatch_and_bad_slug_are_flagged(self) -> None:
        skill = make_skill(self.root)
        (skill / "SKILL.md").write_text(
            SKILL_TEMPLATE.format(name="Other_Name"),
            encoding="utf-8",
        )

        report = audit_skill.audit_target(skill)

        self.assertIn("META003", codes(report))
        self.assertIn("META004", codes(report))

    def test_missing_docs_are_warnings(self) -> None:
        skill = make_skill(
            self.root,
            include_readme=False,
            include_changelog=False,
            include_license=False,
            include_tests=False,
        )
        (skill / "VERSION").unlink()

        report = audit_skill.audit_target(skill)

        self.assertTrue(
            {"DOC001", "DOC002", "DOC003", "DOC004", "LIC001"} <= codes(report)
        )
        self.assertEqual(report.status, "warning")

    def test_invalid_version_is_warning(self) -> None:
        skill = make_skill(self.root)
        (skill / "VERSION").write_text("release-one\n", encoding="utf-8")

        report = audit_skill.audit_target(skill)

        self.assertIn("DOC005", codes(report))

    def test_version_missing_from_changelog_is_warning(self) -> None:
        skill = make_skill(self.root)
        (skill / "VERSION").write_text("2.0.0\n", encoding="utf-8")

        report = audit_skill.audit_target(skill)

        self.assertIn("DOC006", codes(report))

    def test_overlong_description_is_warning(self) -> None:
        skill = make_skill(self.root)
        long_description = "x" * 1025
        (skill / "SKILL.md").write_text(
            "---\n"
            "name: sample-skill\n"
            f"description: {long_description}\n"
            "status: active\n"
            "layer: 1\n"
            "schema_version: 3.0\n"
            "---\n# Sample\n",
            encoding="utf-8",
        )

        report = audit_skill.audit_target(skill)

        self.assertIn("META007", codes(report))


class DirectorySecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_secret_files_and_patterns_are_errors(self) -> None:
        skill = make_skill(self.root)
        (skill / ".env").write_text("TOKEN=placeholder\n", encoding="utf-8")

        private_key = "-----BEGIN " + "PRIVATE KEY-----"
        github_token = "ghp_" + "A" * 36
        credential_value = "not-a-real-secret-12345"
        leak = skill / "scripts" / "leak.py"
        leak.write_text(
            f"KEY = {private_key!r}\n"
            f"TOKEN = {github_token!r}\n"
            f"api_key = {credential_value!r}\n",
            encoding="utf-8",
        )

        report = audit_skill.audit_target(skill)

        self.assertTrue({"SEC001", "SEC002", "SEC003", "SEC004"} <= codes(report))
        self.assertEqual(report.status, "fail")

    def test_risky_ast_calls_are_warnings(self) -> None:
        skill = make_skill(self.root)
        risky = skill / "scripts" / "risky.py"
        risky.write_text(
            "import os\n"
            "import shutil\n"
            "import requests\n\n"
            "def run():\n"
            "    eval('1 + 1')\n"
            "    exec('x = 1')\n"
            "    os.system('echo hi')\n"
            "    shutil.rmtree('temporary')\n"
            "    requests.get('https://example.invalid')\n",
            encoding="utf-8",
        )

        report = audit_skill.audit_target(skill)

        self.assertTrue({"CODE001", "CODE002", "CODE003", "CODE004"} <= codes(report))

    def test_clean_python_is_not_flagged(self) -> None:
        skill = make_skill(self.root)

        report = audit_skill.audit_target(skill)

        code_findings = {item.code for item in report.findings if item.code.startswith("CODE")}
        self.assertEqual(code_findings, set())

    def test_symlink_is_reported_and_not_followed(self) -> None:
        skill = make_skill(self.root)
        link = skill / "linked.md"
        try:
            os.symlink(skill / "README.md", link)
        except OSError as exc:
            self.skipTest(f"symlink unavailable: {exc}")

        report = audit_skill.audit_target(skill)

        self.assertIn("FILE003", codes(report))

    def test_large_file_is_warned(self) -> None:
        skill = make_skill(self.root)
        (skill / "scripts" / "large.bin").write_bytes(b"x" * (1024 * 1024 + 1))

        report = audit_skill.audit_target(skill, max_file_mb=1)

        self.assertIn("FILE001", codes(report))


class ZipTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_normal_zip_is_audited(self) -> None:
        skill = make_skill(self.root)
        archive = zip_directory(skill, self.root / "sample-skill.zip")

        report = audit_skill.audit_target(archive)

        self.assertEqual(report.target_type, "zip")
        self.assertEqual(report.status, "pass", report.to_dict())

    def test_parent_traversal_is_error(self) -> None:
        archive = self.root / "evil.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("../evil.py", "print('x')\n")

        report = audit_skill.audit_target(archive)

        self.assertIn("ZIP001", codes(report))
        self.assertEqual(report.status, "fail")

    def test_absolute_path_is_error(self) -> None:
        archive = self.root / "evil.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("C:/evil.py", "print('x')\n")

        report = audit_skill.audit_target(archive)

        self.assertIn("ZIP002", codes(report))

    def test_symlink_entry_is_error(self) -> None:
        archive = self.root / "evil.zip"
        info = zipfile.ZipInfo("link.md")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr(info, "README.md")

        report = audit_skill.audit_target(archive)

        self.assertIn("ZIP003", codes(report))

    def test_case_duplicate_is_warning(self) -> None:
        archive = self.root / "duplicate.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("README.md", "one\n")
            handle.writestr("readme.md", "two\n")

        report = audit_skill.audit_target(archive)

        self.assertIn("ZIP004", codes(report))


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = audit_skill.main(list(args))
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_missing_target_returns_three(self) -> None:
        exit_code, _, stderr = self.run_cli(str(self.root / "missing"))

        self.assertEqual(exit_code, 3)
        self.assertIn("not found", stderr.lower())

    def test_pass_warning_error_and_strict_exit_codes(self) -> None:
        passing = make_skill(self.root, "passing-skill")
        warning = make_skill(self.root, "warning-skill", include_readme=False)
        failing = make_skill(self.root, "failing-skill")
        (failing / "SKILL.md").unlink()

        self.assertEqual(self.run_cli(str(passing))[0], 0)
        self.assertEqual(self.run_cli(str(warning))[0], 1)
        self.assertEqual(self.run_cli(str(warning), "--strict")[0], 2)
        self.assertEqual(self.run_cli(str(failing))[0], 2)

    def test_json_output_is_machine_readable(self) -> None:
        skill = make_skill(self.root, include_readme=False)

        exit_code, stdout, _ = self.run_cli(str(skill), "--json")

        payload = json.loads(stdout)
        self.assertEqual(exit_code, 1)
        self.assertEqual(payload["schema_version"], "1.0")
        self.assertEqual(payload["status"], "warning")
        self.assertTrue(any(item["code"] == "DOC001" for item in payload["findings"]))

    def test_dot_target_uses_current_directory_name(self) -> None:
        previous = Path.cwd()
        os.chdir(ROOT)
        try:
            exit_code, stdout, _ = self.run_cli(".")
        finally:
            os.chdir(previous)

        self.assertEqual(exit_code, 0)
        self.assertIn("skill-release-audit", stdout)


class SelfAuditTests(unittest.TestCase):
    def test_project_audits_itself_cleanly(self) -> None:
        report = audit_skill.audit_target(ROOT)

        self.assertEqual(report.status, "pass", report.to_dict())

    def test_version_file_matches_cli_version(self) -> None:
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()

        self.assertEqual(version, audit_skill.TOOL_VERSION)


if __name__ == "__main__":
    unittest.main(verbosity=2)
