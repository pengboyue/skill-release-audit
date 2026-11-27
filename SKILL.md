---
name: skill-release-audit
description: Audit an AgentScope/QwenPaw Skill directory or zip before publishing, covering metadata, docs, secrets, risky Python calls, symlinks, and unsafe archive paths. Use when the user asks for Skill 发布前检查、上传失败排查、打包检查、敏感信息扫描、危险代码检查 or a release-readiness report.
status: active
layer: 1
schema_version: 3.0
---

# Skill Release Audit

## Quick start

From this Skill directory:

```bash
python3 scripts/audit_skill.py /path/to/your-skill
python3 scripts/audit_skill.py /path/to/your-skill.zip --json
```

Exit codes: `0` clean, `1` warnings, `2` errors or strict warnings, `3` invalid input.

## Workflow

1. Locate the Skill directory or zip the user intends to publish.
2. Run the audit script against it. Never execute the target's scripts.
3. Report errors first, then warnings, then info.
4. For each error, give the exact file path and a concrete fix.
5. Do not publish or upload automatically; the user must review the report first.

## Interpretation

- `error`: blocks release. Examples: missing `SKILL.md`, missing name, plaintext credentials, zip path traversal.
- `warning`: review before release. Examples: missing README, risky shell call, duplicate archive names.
- `info`: optional platform metadata or a non-blocking suggestion.
- Exit code `3` means the target is missing, unreadable, or not a supported directory/zip.

For machine parsing, use `--json`. The report has stable fields:
`schema_version`, `target`, `target_type`, `status`, `summary`, `findings`.

## Safety boundary

- The audit is offline and read-only.
- It does not unpack archives to disk or follow symlinks.
- It never executes Python, shell, or executable files in the target.
- It does not print matched secret values, only paths and rule names.
- Findings are heuristic signals, not proof of safety or malware absence.

## Limits

- Frontmatter parsing supports top-level `key: value` only.
- Secret scanning reads at most the first 512 KiB of each text file.
- Risky-code checks inspect the Python AST; string-built dynamic behavior may be missed.
- Platform upload limits can change; use `--max-file-mb` and `--max-total-mb` to match current limits.

## References

See [README.md](README.md) for examples, report format, and release checks.
