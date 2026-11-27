# -*- coding: utf-8 -*-
"""QwenPaw tool plugin for offline Skill release auditing."""

from __future__ import annotations

import json
import logging

from agentscope.message import TextBlock, ToolResultState
from agentscope.tool import ToolChunk

from audit_core import TargetError, audit_target, render_report

logger = logging.getLogger(__name__)


def _success(text: str) -> ToolChunk:
    return ToolChunk(
        state=ToolResultState.SUCCESS,
        content=[TextBlock(type="text", text=text)],
    )


def _error(text: str) -> ToolChunk:
    return ToolChunk(
        state=ToolResultState.ERROR,
        content=[TextBlock(type="text", text=f"Error: {text}")],
    )


async def audit_skill_package(target: str, as_json: bool = False) -> ToolChunk:
    """Audit a Skill directory or zip before publishing.

    This tool is read-only: it does not execute target code, follow symlinks,
    extract archives to disk, or access the network.

    Args:
        target: Local path to a Skill directory or .zip archive.
        as_json: Return the deterministic JSON report instead of text.

    Returns:
        ToolChunk: PASS/WARNING/FAIL report with file paths and findings.
    """
    try:
        report = audit_target(target)
        text = (
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
            if as_json
            else render_report(report)
        )
        return _success(text)
    except TargetError as exc:
        return _error(str(exc))
    except OSError as exc:
        return _error(f"failed to read target: {exc}")
    except Exception as exc:  # noqa: BLE001
        logger.exception("audit_skill_package failed")
        return _error(str(exc))


class SkillReleaseDoctorPlugin:
    def register(self, api) -> None:
        """Register the Skill release audit tool."""
        api.register_tool(
            tool_name="audit_skill_package",
            tool_func=audit_skill_package,
            description=(
                "Audit a local Skill directory or zip before publishing; "
                "checks metadata, docs, secrets, risky Python calls, symlinks, "
                "archive safety, and release consistency"
            ),
            icon="🩺",
            enabled=False,
            tool_type="internal",
        )
        logger.info("Skill Release Doctor plugin registered")


plugin = SkillReleaseDoctorPlugin()
