# Changelog

All notable changes to this project are documented in this file.

## 1.1.0 - 2026-11-27

### Added

- VERSION semantic-version validation (`DOC005`).
- Current-version presence check in `CHANGELOG.md` (`DOC006`).
- Frontmatter description length warning above 1024 characters (`META007`).
- Regression test ensuring the CLI version and `VERSION` file stay synchronized.

### Changed

- CLI `--version` now uses the shared `TOOL_VERSION` constant.

## 1.0.0 - 2026-11-27

### Added

- Offline audit for Skill directories and zip archives.
- Frontmatter and `SKILL.md` metadata validation.
- README, CHANGELOG, VERSION, LICENSE, and test presence checks.
- Secret, private-key, token, and credential-assignment scanning.
- Python AST checks for dynamic execution, shell calls, destructive operations, network imports, and sensitive home-directory references.
- Zip traversal, absolute path, symlink, duplicate-name, compression-ratio, and size checks.
- Deterministic text and JSON reports with exit codes.
- Unit tests, self-audit, and GitHub Actions for Python 3.11 and 3.12.
