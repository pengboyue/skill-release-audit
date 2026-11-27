# skill-release-audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and validate a pure-stdlib AgentScope/QwenPaw Skill that audits a Skill directory or zip before publishing.

**Architecture:** One CLI-oriented Python module reads a directory or zip through a shared `SourceEntry` abstraction, runs metadata/document/secret/AST/archive checks, and emits deterministic text or JSON. The Skill adds instructions and a thin `SKILL.md` wrapper; tests use `unittest` and runtime-generated fixtures.

**Tech Stack:** Python 3.11+, standard library only, `unittest`, GitHub Actions.

---

## File Map

| Path | Responsibility |
|---|---|
| `SKILL.md` | AgentScope Skill entrypoint and invocation rules |
| `README.md` | Installation, usage, limits, release tutorial |
| `CHANGELOG.md` | Human-readable version history |
| `VERSION` | Platform upload version |
| `LICENSE` | MIT license |
| `scripts/audit_skill.py` | Audit implementation and CLI |
| `tests/test_audit_skill.py` | Behavior and regression tests |
| `.github/workflows/test.yml` | Python 3.11/3.12 CI |
| `docs/superpowers/specs/2026-11-27-skill-release-audit-design.md` | Approved design |
| `docs/superpowers/plans/2026-11-27-skill-release-audit.md` | This plan |

## Task 1: Scaffold and deterministic report model

**Files:**
- Create: `skill-release-audit/scripts/audit_skill.py`
- Create: `skill-release-audit/tests/test_audit_skill.py`
- Create: `skill-release-audit/tests/__init__.py`

- [ ] Write a failing test that constructs `Finding("SEC001", "error", ".env", "x")` and asserts report sorting, counts, status, and `to_dict()` fields.
- [ ] Run `python -m unittest discover -s tests -v`; expect `ImportError`.
- [ ] Implement `Finding`, `AuditReport`, severity ordering, status calculation, and deterministic `to_dict()`.
- [ ] Run tests; expect `OK`.
- [ ] Commit: `feat: add audit report model`.

Core interface:

```python
@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    message: str

@dataclass
class AuditReport:
    target: str
    target_type: str
    findings: list[Finding] = field(default_factory=list)
    def add(self, code: str, severity: str, path: str, message: str) -> None: ...
    @property
    def status(self) -> str: ...
    def to_dict(self) -> dict[str, object]: ...
```

## Task 2: Frontmatter and structure checks

**Files:**
- Modify: `skill-release-audit/scripts/audit_skill.py`
- Modify: `skill-release-audit/tests/test_audit_skill.py`

- [ ] Write failing tests for:
  - valid frontmatter returns `name`, `description`, `status`, `layer`, `schema_version`.
  - missing `SKILL.md` yields `STRUCT001`.
  - missing frontmatter yields `STRUCT002`.
  - missing `name`/`description` yields `META001`/`META002`.
  - unsafe name yields `META004`.
- [ ] Implement `parse_frontmatter(text) -> tuple[dict[str, str], str]` using only top-level `key: value`.
- [ ] Implement `check_metadata(skill_text, expected_name, report)` with exact codes from design.
- [ ] Implement `AuditTarget.read_text(rel)` for directories so metadata checks work before zip support.
- [ ] Run tests; expect `OK`.
- [ ] Commit: `feat: validate skill metadata`.

## Task 3: Source abstraction, directory traversal, secrets, and size

**Files:**
- Modify: `skill-release-audit/scripts/audit_skill.py`
- Modify: `skill-release-audit/tests/test_audit_skill.py`

- [ ] Write failing tests that generate a temp Skill directory and assert:
  - missing README/CHANGELOG/LICENSE/tests produce `DOC001`–`DOC003`, `LIC001`.
  - `.env`, private-key text, `ghp_` token and `api_key = "..."` produce `SEC001`–`SEC004`.
  - symlinks produce `FILE003` and are not followed.
  - oversized file produces `FILE001`.
- [ ] Implement `DirectorySource.iter_entries()` with `Path.iterdir()`, `entry.is_symlink()`, no `resolve()` into children, 512 KiB text detection, and `SourceEntry.read_text(limit=512*1024)`.
- [ ] Implement secret regexes without logging matched secrets.
- [ ] Implement per-file/total size checks.
- [ ] Run tests; expect `OK`.
- [ ] Commit: `feat: scan directory structure and secrets`.

## Task 4: Python AST risk checks

**Files:**
- Modify: `skill-release-audit/scripts/audit_skill.py`
- Modify: `skill-release-audit/tests/test_audit_skill.py`

- [ ] Write failing tests for `eval`, `exec`, `os.system`, `subprocess.run`, `shutil.rmtree`, `requests.get`, and a clean function.
- [ ] Implement `check_python_ast(path, text, report)` using `ast.parse` and `ast.walk`.
- [ ] Map `ast.Call` / `ast.Import` / `ast.ImportFrom` to `CODE001`–`CODE005`; syntax errors produce `CODE006` warning.
- [ ] Run tests; expect `OK`.
- [ ] Commit: `feat: flag risky Python calls`.

## Task 5: Zip inspection

**Files:**
- Modify: `skill-release-audit/scripts/audit_skill.py`
- Modify: `skill-release-audit/tests/test_audit_skill.py`

- [ ] Write failing tests that generate zips in `TemporaryDirectory` for:
  - `../evil.py` → `ZIP001` error.
  - `/abs.py` → `ZIP002` error.
  - symlink entry mode `0o120777` → `ZIP003` error.
  - `README.md` and `readme.md` → `ZIP004` warning.
  - normal zip reads `SKILL.md` and leaves no extracted files.
- [ ] Implement `ZipSource` reading `zipfile.ZipFile.infolist()` without extracting.
- [ ] Normalize paths with `purePosixPath`, reject absolute/drive/`..`, detect symlink mode and duplicate lower-case names.
- [ ] Implement compression-ratio warning `ZIP005`.
- [ ] Run tests; expect `OK`.
- [ ] Commit: `feat: inspect skill archives safely`.

## Task 6: CLI and end-to-end report

**Files:**
- Modify: `skill-release-audit/scripts/audit_skill.py`
- Modify: `skill-release-audit/tests/test_audit_skill.py`

- [ ] Write failing tests for text output, JSON output, nonexistent target exit 3, warning exit 1, error exit 2, clean exit 0, and `--strict`.
- [ ] Implement `argparse` options from design and `main(argv) -> int`.
- [ ] Implement human-readable report grouped by severity and JSON with `json.dumps(..., ensure_ascii=False, indent=2)`.
- [ ] Run tests; expect `OK`.
- [ ] Run self-audit: `python scripts/audit_skill.py .`; expect no errors.
- [ ] Commit: `feat: add audit cli`.

## Task 7: Skill wrapper, docs, license, CI, and package

**Files:**
- Create: `skill-release-audit/SKILL.md`
- Create: `skill-release-audit/README.md`
- Create: `skill-release-audit/CHANGELOG.md`
- Create: `skill-release-audit/LICENSE`
- Create: `skill-release-audit/.github/workflows/test.yml`
- Create: `skill-release-audit/.gitignore`

- [ ] Invoke `write-a-skill` before writing `SKILL.md`; follow its structure and progressive disclosure.
- [ ] Write frontmatter with `name`, `description`, `status: active`, `layer: 1`, `schema_version: 3.0`.
- [ ] Document exact commands, report schema, exit codes, and the heuristic security boundary.
- [ ] Add MIT LICENSE with “Copyright (c) 2026 skill-release-audit contributors”.
- [ ] Add initial `CHANGELOG.md` entry `1.0.0`.
- [ ] Add CI matrix for Python 3.11 and 3.12 using `python -m unittest discover -s tests -v`.
- [ ] Add `.gitignore` for `__pycache__/`, `*.pyc`, `.pytest_cache/`, `dist/`, `*.zip`.
- [ ] Run full tests and self-audit.
- [ ] Commit: `docs: package skill v1.0.0`.

## Task 8: Public release preparation

**Files:**
- Create (outside git): `dist/skill-release-audit-v1.0.0.zip`

- [ ] Build zip excluding `.git`, `docs`, `__pycache__`, `dist`, tests caches.
- [ ] Audit the zip with the tool; require exit 0 or only documented advisory findings.
- [ ] Initialize git repo, add remote only after GitHub login, tag `v1.0.0`.
- [ ] Create public GitHub repository with description and topics.
- [ ] Upload `SKILL.md`, README, license, changelog, script, tests, workflow.
- [ ] Create GitHub Release `v1.0.0` with the upload zip asset.
- [ ] Publish Skill on AgentScope Platform under `engineering development`.
- [ ] Attach GitHub repository URL to the Skill.
- [ ] Publish Chinese tutorial with real output and limitations.
- [ ] Answer one relevant community question substantively; do not post low-value replies solely for points.

## Task 9: v1.1.0 release consistency

**Files:**
- Modify: `scripts/audit_skill.py`
- Modify: `tests/test_audit_skill.py`
- Modify: `VERSION`
- Modify: `CHANGELOG.md`
- Modify: `README.md`

- [x] Add `DOC005` semantic-version validation for `VERSION`.
- [x] Add `DOC006` current-version check against `CHANGELOG.md`.
- [x] Add `META007` description-length warning above 1024 characters.
- [x] Add regression test that `TOOL_VERSION` matches `VERSION`.
- [x] Update README with platform Skill and tutorial links.
- [ ] Publish v1.1.0 GitHub Release and AgentScope Skill update.

## Self-Review

- Spec coverage: each requirement in the design maps to Tasks 1–8.
- Error/exit semantics appear in Task 1 and Task 6.
- Directory and zip share `SourceEntry` in Tasks 3 and 5.
- Security non-goals are documented in Task 7.
- No real credentials are committed; secret tests generate fixtures at runtime.
- Remaining external dependency: user login for GitHub and AgentScope Platform.
