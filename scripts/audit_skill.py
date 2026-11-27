"""Offline release audit for AgentScope/QwenPaw Skill packages."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import stat
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

SCHEMA_VERSION = "1.0"
TOOL_VERSION = "1.1.0"
MAX_TEXT_BYTES = 512 * 1024
TEXT_SAMPLE_BYTES = 4096
SKIP_DIRECTORIES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "venv",
}
TEXT_EXTENSIONS = {
    ".cfg",
    ".css",
    ".csv",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".ps1",
    ".py",
    ".rst",
    ".sh",
    ".sql",
    ".toml",
    ".ts",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
BINARY_EXTENSIONS = {
    ".7z",
    ".avi",
    ".bin",
    ".bmp",
    ".class",
    ".dll",
    ".doc",
    ".docx",
    ".exe",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".mov",
    ".mp3",
    ".mp4",
    ".o",
    ".otf",
    ".pdf",
    ".png",
    ".pyc",
    ".so",
    ".tar",
    ".ttf",
    ".wav",
    ".webm",
    ".webp",
    ".woff",
    ".woff2",
    ".xls",
    ".xlsx",
    ".zip",
}
SENSITIVE_EXTENSIONS = {".key", ".p12", ".pem", ".pfx"}
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
MAX_DESCRIPTION_CHARS = 1024
SECRET_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "SEC002",
        "疑似私钥",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
            re.MULTILINE,
        ),
    ),
    (
        "SEC003",
        "疑似 GitHub Token",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    ),
    (
        "SEC003",
        "疑似 AWS Access Key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "SEC003",
        "疑似模型 API Key",
        re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    ),
)
CREDENTIAL_ASSIGNMENT_RE = re.compile(
    r"(?im)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)"
    r"\b\s*[:=]\s*[\"']([^\"'\r\n]{8,})[\"']"
)
NETWORK_IMPORTS = {"aiohttp", "httpx", "requests", "socket", "urllib", "urllib3"}
SENSITIVE_HOME_TEXT = (".ssh", ".aws", ".gnupg", ".config")


class TargetError(Exception):
    """The target cannot be audited."""


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    message: str

    def __post_init__(self) -> None:
        if self.severity not in SEVERITY_ORDER:
            raise ValueError(f"invalid severity: {self.severity}")

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "message": self.message,
        }


@dataclass
class AuditReport:
    target: str
    target_type: str
    findings: list[Finding] = field(default_factory=list)

    def add(self, code: str, severity: str, path: str, message: str) -> None:
        finding = Finding(code, severity, path, message)
        if finding not in self.findings:
            self.findings.append(finding)

    @property
    def status(self) -> str:
        if any(item.severity == "error" for item in self.findings):
            return "fail"
        if any(item.severity == "warning" for item in self.findings):
            return "warning"
        return "pass"

    def summary(self) -> dict[str, int]:
        return {
            "errors": sum(item.severity == "error" for item in self.findings),
            "warnings": sum(item.severity == "warning" for item in self.findings),
            "infos": sum(item.severity == "info" for item in self.findings),
        }

    def sorted_findings(self) -> list[Finding]:
        return sorted(
            self.findings,
            key=lambda item: (
                SEVERITY_ORDER[item.severity],
                item.code,
                item.path,
                item.message,
            ),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": SCHEMA_VERSION,
            "target": self.target,
            "target_type": self.target_type,
            "status": self.status,
            "summary": self.summary(),
            "findings": [item.to_dict() for item in self.sorted_findings()],
        }


@dataclass(frozen=True)
class SourceEntry:
    path: str
    size: int
    is_text: bool
    _reader: Callable[[int], bytes] | None = field(
        default=None, repr=False, compare=False
    )

    def read_bytes(self, limit: int = MAX_TEXT_BYTES) -> bytes:
        if self._reader is None:
            return b""
        return self._reader(limit)

    def read_text(self, limit: int = MAX_TEXT_BYTES) -> str:
        return self.read_bytes(limit).decode("utf-8-sig", errors="replace")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Parse the top-level key/value pairs in a leading Markdown frontmatter."""
    normalized = text.lstrip("\ufeff")
    lines = normalized.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, normalized

    try:
        closing_index = next(
            index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"
        )
    except StopIteration:
        return {}, normalized

    metadata: dict[str, str] = {}
    for line in lines[1:closing_index]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        metadata[key.strip()] = value

    body = "\n".join(lines[closing_index + 1 :])
    return metadata, body


def _looks_text(path: str, sample: bytes) -> bool:
    if b"\x00" in sample:
        return False
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in TEXT_EXTENSIONS:
        return True
    if suffix in BINARY_EXTENSIONS:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _directory_reader(path: Path) -> Callable[[int], bytes]:
    def read(limit: int) -> bytes:
        with path.open("rb") as handle:
            return handle.read(limit)

    return read


def _directory_entries(root: Path, report: AuditReport) -> Iterable[SourceEntry]:
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        kept_directories: list[str] = []
        for directory in directories:
            candidate = current_path / directory
            relative = candidate.relative_to(root).as_posix()
            if candidate.is_symlink():
                report.add("FILE003", "warning", relative, "符号链接不会被跟随")
                continue
            if directory in SKIP_DIRECTORIES:
                continue
            kept_directories.append(directory)
        directories[:] = kept_directories

        for filename in filenames:
            path = current_path / filename
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                report.add("FILE003", "warning", relative, "符号链接不会被跟随")
                continue
            try:
                size = path.stat().st_size
                with path.open("rb") as handle:
                    sample = handle.read(TEXT_SAMPLE_BYTES)
            except OSError as exc:
                report.add("FILE004", "warning", relative, f"无法读取文件: {exc}")
                continue
            yield SourceEntry(
                path=relative,
                size=size,
                is_text=_looks_text(relative, sample),
                _reader=_directory_reader(path),
            )


def _zip_entry_reader(data: bytes) -> Callable[[int], bytes]:
    def read(limit: int) -> bytes:
        return data[:limit]

    return read


def _zip_entries(
    archive_path: Path,
    report: AuditReport,
    max_file_mb: float,
    max_total_mb: float,
) -> Iterable[SourceEntry]:
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            total_size = sum(info.file_size for info in infos)
            if total_size > max_total_mb * 1024 * 1024:
                report.add(
                    "FILE002",
                    "warning",
                    archive_path.name,
                    f"解压后总大小 {total_size / 1024 / 1024:.1f} MiB，"
                    f"超过 {max_total_mb:g} MiB",
                )

            seen_names: dict[str, str] = {}
            for info in infos:
                raw_name = info.filename.replace("\\", "/")
                if not raw_name or raw_name.endswith("/") or info.is_dir():
                    continue
                path = PurePosixPath(raw_name)
                safe = True
                if ".." in path.parts:
                    report.add("ZIP001", "error", raw_name, "zip 条目包含路径穿越")
                    safe = False
                if path.is_absolute() or re.match(r"^[A-Za-z]:", raw_name):
                    report.add("ZIP002", "error", raw_name, "zip 条目使用绝对路径")
                    safe = False

                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    report.add("ZIP003", "error", raw_name, "zip 条目是符号链接")
                    safe = False

                folded = raw_name.casefold()
                if folded in seen_names:
                    report.add(
                        "ZIP004",
                        "warning",
                        raw_name,
                        f"zip 内存在重名条目: {seen_names[folded]} 与 {raw_name}",
                    )
                else:
                    seen_names[folded] = raw_name

                if info.file_size > max_file_mb * 1024 * 1024:
                    report.add(
                        "FILE001",
                        "warning",
                        raw_name,
                        f"文件大小 {info.file_size / 1024 / 1024:.1f} MiB，"
                        f"超过 {max_file_mb:g} MiB",
                    )
                if (
                    info.compress_size > 0
                    and info.file_size > 10 * 1024 * 1024
                    and info.file_size / info.compress_size > 100
                ):
                    report.add("ZIP005", "warning", raw_name, "zip 压缩比异常，请检查压缩包")

                if not safe:
                    continue
                try:
                    with archive.open(info) as handle:
                        sample = handle.read(TEXT_SAMPLE_BYTES)
                    is_text = _looks_text(raw_name, sample)
                    data = b""
                    if is_text:
                        with archive.open(info) as handle:
                            data = handle.read(MAX_TEXT_BYTES)
                except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                    report.add("ZIP006", "warning", raw_name, f"无法读取 zip 条目: {exc}")
                    continue
                yield SourceEntry(
                    path=raw_name,
                    size=info.file_size,
                    is_text=is_text,
                    _reader=_zip_entry_reader(data),
                )
    except zipfile.BadZipFile as exc:
        raise TargetError(f"invalid zip archive: {exc}") from exc


def _entry_map(entries: list[SourceEntry]) -> dict[str, SourceEntry]:
    return {entry.path: entry for entry in entries}


def _check_metadata(
    entries: dict[str, SourceEntry], expected_name: str, report: AuditReport
) -> None:
    skill_entry = entries.get("SKILL.md")
    if skill_entry is None:
        report.add("STRUCT001", "error", "SKILL.md", "根目录缺少 SKILL.md")
        return

    text = skill_entry.read_text()
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        report.add("STRUCT002", "error", "SKILL.md", "SKILL.md 缺少 frontmatter")
        return

    metadata, _ = parse_frontmatter(text)
    if not metadata:
        report.add("STRUCT003", "warning", "SKILL.md", "frontmatter 为空或未闭合")
        return

    name = metadata.get("name", "").strip()
    description = metadata.get("description", "").strip()
    if not name:
        report.add("META001", "error", "SKILL.md", "frontmatter 缺少 name")
    else:
        if name != expected_name:
            report.add(
                "META003",
                "warning",
                "SKILL.md",
                f"name 为 {name!r}，与目标名 {expected_name!r} 不一致",
            )
        if not SKILL_NAME_RE.fullmatch(name):
            report.add(
                "META004",
                "error",
                "SKILL.md",
                "name 必须为小写字母、数字和连字符，长度 2–64",
            )
    if not description:
        report.add("META002", "error", "SKILL.md", "frontmatter 缺少 description")
    elif len(description) < 20:
        report.add("META005", "warning", "SKILL.md", "description 少于 20 个字符")
    if len(description) > MAX_DESCRIPTION_CHARS:
        report.add(
            "META007",
            "warning",
            "SKILL.md",
            f"description 超过 {MAX_DESCRIPTION_CHARS} 个字符",
        )

    missing = [
        field_name
        for field_name in ("status", "layer", "schema_version")
        if not metadata.get(field_name)
    ]
    if missing:
        report.add(
            "META006",
            "info",
            "SKILL.md",
            f"建议补充平台元数据: {', '.join(missing)}",
        )


def _check_docs(entries: dict[str, SourceEntry], report: AuditReport) -> None:
    top_level = {
        PurePosixPath(path).parts[0].casefold()
        for path in entries
        if PurePosixPath(path).parts
    }
    if "readme.md" not in top_level:
        report.add("DOC001", "warning", "README.md", "缺少 README.md")
    if "changelog.md" not in top_level:
        report.add("DOC002", "warning", "CHANGELOG.md", "缺少 CHANGELOG.md")
    version_entry = entries.get("VERSION")
    if version_entry is None:
        report.add("DOC004", "warning", "VERSION", "缺少 VERSION 文件")
    else:
        version = version_entry.read_text().strip()
        if not VERSION_RE.fullmatch(version):
            report.add(
                "DOC005",
                "warning",
                "VERSION",
                "VERSION 必须使用语义化格式，例如 1.1.0",
            )
        else:
            changelog_entry = entries.get("CHANGELOG.md")
            if changelog_entry is not None and version not in changelog_entry.read_text():
                report.add(
                    "DOC006",
                    "warning",
                    "CHANGELOG.md",
                    f"CHANGELOG.md 未记录当前版本 {version}",
                )
    if not any(
        PurePosixPath(path).parts[:1] == ("tests",) and path.endswith(".py")
        for path in entries
    ):
        report.add("DOC003", "warning", "tests/", "缺少 Python 测试")
    if not ({"license", "license.md"} & top_level):
        report.add("LIC001", "warning", "LICENSE", "缺少 LICENSE 或 LICENSE.md")


def _check_secrets(path: str, text: str, report: AuditReport) -> None:
    basename = PurePosixPath(path).name
    if basename == ".env" or basename.startswith(".env."):
        report.add("SEC001", "error", path, "包内包含 .env 文件")
        return

    for code, message, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            report.add(code, "error", path, message)

    for match in CREDENTIAL_ASSIGNMENT_RE.finditer(text):
        value = match.group(1).strip().lower()
        if value.startswith(("your", "example", "replace", "<", "${", "$(")):
            continue
        if value in {"changeme", "change-me", "placeholder", "redacted"}:
            continue
        report.add("SEC004", "error", path, "疑似明文凭据赋值")
        break


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _check_python_ast(path: str, text: str, report: AuditReport) -> None:
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as exc:
        report.add("CODE006", "warning", path, f"Python 语法解析失败: {exc.msg}")
        return

    seen: set[str] = set()

    def flag(code: str, message: str) -> None:
        if code not in seen:
            report.add(code, "warning", path, message)
            seen.add(code)

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif node.module:
                modules.append(node.module)
            for module in modules:
                if module.split(".", 1)[0] in NETWORK_IMPORTS:
                    flag("CODE004", f"代码导入网络模块 {module}")
        elif isinstance(node, ast.Call):
            name = _dotted_name(node.func)
            if name in {"eval", "exec", "compile"}:
                flag("CODE001", f"代码调用动态执行函数 {name}")
            if name == "os.system" or name.startswith("subprocess."):
                flag("CODE002", f"代码调用 shell/子进程 {name}")
            if name in {"os.remove", "os.unlink", "os.rmdir", "shutil.rmtree"}:
                flag("CODE003", f"代码包含删除操作 {name}")
            for argument in node.args:
                for child in ast.walk(argument):
                    if (
                        isinstance(child, ast.Constant)
                        and isinstance(child.value, str)
                        and any(token in child.value for token in SENSITIVE_HOME_TEXT)
                    ):
                        flag("CODE005", "代码引用用户敏感目录")
                        break


def _audit_entries(
    entries: list[SourceEntry],
    expected_name: str,
    report: AuditReport,
    max_file_mb: float,
    max_total_mb: float,
) -> None:
    entry_map = _entry_map(entries)
    _check_metadata(entry_map, expected_name, report)
    _check_docs(entry_map, report)

    total_size = 0
    for entry in entries:
        total_size += entry.size
        basename = PurePosixPath(entry.path).name
        suffix = PurePosixPath(entry.path).suffix.lower()

        if basename == ".env" or basename.startswith(".env."):
            report.add("SEC001", "error", entry.path, "包内包含 .env 文件")
        if entry.size > max_file_mb * 1024 * 1024:
            report.add(
                "FILE001",
                "warning",
                entry.path,
                f"文件大小 {entry.size / 1024 / 1024:.1f} MiB，超过 {max_file_mb:g} MiB",
            )
        if suffix in SENSITIVE_EXTENSIONS:
            report.add("SEC005", "warning", entry.path, "包内包含密钥容器文件")

        if not entry.is_text:
            continue
        text = entry.read_text()
        _check_secrets(entry.path, text, report)
        if suffix == ".py":
            _check_python_ast(entry.path, text, report)

    if total_size > max_total_mb * 1024 * 1024:
        report.add(
            "FILE002",
            "warning",
            report.target,
            f"总大小 {total_size / 1024 / 1024:.1f} MiB，超过 {max_total_mb:g} MiB",
        )


def audit_target(
    target: str | Path,
    max_file_mb: float = 10,
    max_total_mb: float = 50,
) -> AuditReport:
    path = Path(target)
    if not path.exists():
        raise TargetError(f"target not found: {path}")

    if path.is_dir():
        name = path.resolve().name or str(path.resolve())
        report = AuditReport(name, "directory")
        entries = list(_directory_entries(path, report))
        _audit_entries(entries, name, report, max_file_mb, max_total_mb)
        return report

    if path.is_file() and path.suffix.lower() == ".zip":
        report = AuditReport(path.stem, "zip")
        entries = list(
            _zip_entries(path, report, max_file_mb=max_file_mb, max_total_mb=max_total_mb)
        )
        _audit_entries(entries, path.stem, report, max_file_mb, max_total_mb)
        return report

    raise TargetError("target must be a Skill directory or .zip archive")


def render_report(report: AuditReport) -> str:
    summary = report.summary()
    lines = [
        f"Skill release audit: {report.target}",
        f"Status: {report.status.upper()} "
        f"({summary['errors']} errors, {summary['warnings']} warnings, "
        f"{summary['infos']} infos)",
        "",
    ]
    for finding in report.sorted_findings():
        lines.append(
            f"[{finding.severity.upper()}] {finding.code} "
            f"{finding.path}: {finding.message}"
        )
    if not report.findings:
        lines.append("No issues found.")
    lines.extend(
        [
            "",
            {
                "pass": "Result: ready to package and publish.",
                "warning": "Result: warnings found; review before publishing.",
                "fail": "Result: fix errors before publishing.",
            }[report.status],
        ]
    )
    return "\n".join(lines)


def _positive_float(value: str) -> float:
    number = float(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skill-release-audit",
        description="Offline release audit for AgentScope/QwenPaw Skill packages",
    )
    parser.add_argument("target", help="Skill directory or .zip archive")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    parser.add_argument("--strict", action="store_true", help="warnings produce exit code 2")
    parser.add_argument("--max-file-mb", type=_positive_float, default=10)
    parser.add_argument("--max-total-mb", type=_positive_float, default=50)
    parser.add_argument(
        "--version", action="version", version=f"skill-release-audit {TOOL_VERSION}"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = audit_target(
            args.target,
            max_file_mb=args.max_file_mb,
            max_total_mb=args.max_total_mb,
        )
    except TargetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_report(report))

    summary = report.summary()
    if summary["errors"]:
        return 2
    if summary["warnings"] and args.strict:
        return 2
    if summary["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
