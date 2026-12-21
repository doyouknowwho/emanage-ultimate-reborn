from __future__ import annotations

import re
from pathlib import Path

from .boundaries import clamp_boundary_profile, runtime_safe_tool_hints
from .errors import WorkspaceImportError
from .models import AgentDefinition, BoundaryProfile, InstructionLayer, ReusableTaskDefinition


def load_workspace_agent_definition(
    file_path: str | Path,
    *,
    identifier: str | None = None,
    version: str = "workspace-import",
    boundary_profile: BoundaryProfile | None = None,
    default_persona_id: str | None = None,
    specialization_id: str | None = None,
    default_task_ids: tuple[str, ...] = (),
) -> AgentDefinition:
    path = Path(file_path)
    raw_frontmatter, body = parse_markdown_frontmatter(path.read_text(encoding="utf-8"))
    name = raw_frontmatter.get("name")
    if not isinstance(name, str) or not name.strip():
        raise WorkspaceImportError(f"Workspace agent file '{path}' is missing a valid name field.")
    description = raw_frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise WorkspaceImportError(f"Workspace agent file '{path}' is missing a valid description field.")

    tools = raw_frontmatter.get("tools")
    safe_tool_hints = runtime_safe_tool_hints(tools if isinstance(tools, tuple) else ())
    metadata = {
        "imported_tools": tuple(tools) if isinstance(tools, tuple) else (),
        "safe_tool_hints": safe_tool_hints,
        "user_invocable": raw_frontmatter.get("user-invocable"),
        "argument_hint": raw_frontmatter.get("argument-hint"),
    }
    resolved_boundary = clamp_boundary_profile(
        boundary_profile or BoundaryProfile(metadata={"safe_tool_hints": safe_tool_hints})
    )
    resolved_identifier = identifier or slugify(name)
    return AgentDefinition(
        identifier=resolved_identifier,
        display_name=name,
        description=description,
        version=version,
        source=str(path),
        instruction_layers=(
            InstructionLayer(
                identifier=f"{resolved_identifier}_workspace_body",
                source_ref=str(path),
                priority=500,
                content=body.strip(),
            ),
        ),
        boundary_profile=resolved_boundary,
        default_persona_id=default_persona_id,
        default_task_ids=default_task_ids,
        specialization_id=specialization_id,
        metadata=metadata,
    )


def load_workspace_prompt_task(
    file_path: str | Path,
    *,
    identifier: str | None = None,
    allowed_agent_ids: tuple[str, ...] = (),
    required_capabilities=(),
) -> ReusableTaskDefinition:
    path = Path(file_path)
    raw_frontmatter, body = parse_markdown_frontmatter(path.read_text(encoding="utf-8"))
    name = raw_frontmatter.get("name")
    if not isinstance(name, str) or not name.strip():
        raise WorkspaceImportError(f"Workspace prompt file '{path}' is missing a valid name field.")
    description = raw_frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise WorkspaceImportError(f"Workspace prompt file '{path}' is missing a valid description field.")

    return ReusableTaskDefinition(
        identifier=identifier or slugify(name),
        display_name=name,
        description=description,
        template_text=body.strip(),
        allowed_agent_ids=allowed_agent_ids,
        required_capabilities=tuple(required_capabilities),
        metadata={
            "source_ref": str(path),
            "argument_hint": raw_frontmatter.get("argument-hint"),
            "agent": raw_frontmatter.get("agent"),
        },
    )


def parse_markdown_frontmatter(text: str) -> tuple[dict[str, object], str]:
    lines = text.splitlines()
    start_index = 0
    while start_index < len(lines) and not lines[start_index].strip():
        start_index += 1
    if start_index >= len(lines) or lines[start_index].strip() != "---":
        return {}, text

    end_index = start_index + 1
    while end_index < len(lines) and lines[end_index].strip() != "---":
        end_index += 1
    if end_index >= len(lines):
        raise WorkspaceImportError("Frontmatter block is not terminated with '---'.")

    frontmatter: dict[str, object] = {}
    for line in lines[start_index + 1 : end_index]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, raw_value = line.split(":", 1)
        frontmatter[key.strip()] = _parse_frontmatter_value(raw_value.strip())

    body = "\n".join(lines[end_index + 1 :]).strip()
    return frontmatter, body


def slugify(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return normalized or "workspace_definition"


def _parse_frontmatter_value(raw_value: str) -> object:
    value = raw_value.strip()
    if not value:
        return ""
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    if value.startswith("\\[") and value.endswith("\\]"):
        value = f"[{value[2:-2]}]"
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return ()
        return tuple(_parse_frontmatter_value(part.strip()) for part in inner.split(","))
    return value