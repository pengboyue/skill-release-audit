"""Build the Skill Release Doctor QwenPaw plugin package."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugin" / "skill-release-doctor"
CORE = ROOT / "scripts" / "audit_skill.py"


def build_plugin(destination: Path | None = None) -> Path:
    metadata = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    version = metadata["version"]
    plugin_id = metadata["id"]
    destination = destination or ROOT / "dist" / f"{plugin_id}-{version}.zip"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()

    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        archive.writestr(f"{plugin_id}/audit_core.py", CORE.read_bytes())
        for filename in ("plugin.json", "plugin_entry.py", "README.md"):
            archive.write(PLUGIN_DIR / filename, f"{plugin_id}/{filename}")
    return destination


if __name__ == "__main__":
    package = build_plugin()
    print(package)
