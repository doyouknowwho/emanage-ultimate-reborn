# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.customization import (  # noqa: E402
    BoundaryProfile,
    load_workspace_agent_definition,
    load_workspace_prompt_task,
    parse_markdown_frontmatter,
)


class CustomizationWorkspaceImportTests(unittest.TestCase):
    def test_parse_frontmatter_handles_blank_lines_quotes_booleans_and_lists(self) -> None:
        raw_text = """

---
name: "Sample Agent"
description: "Imported description"
user-invocable: true
    tools: \\[read, search, edit, execute\\]
agents: [One, Two]
---
Body text here.
"""

        frontmatter, body = parse_markdown_frontmatter(raw_text)

        self.assertEqual(frontmatter["name"], "Sample Agent")
        self.assertEqual(frontmatter["description"], "Imported description")
        self.assertEqual(frontmatter["user-invocable"], True)
        self.assertEqual(frontmatter["tools"], ("read", "search", "edit", "execute"))
        self.assertEqual(frontmatter["agents"], ("One", "Two"))
        self.assertEqual(body, "Body text here.")

    def test_load_workspace_agent_and_prompt_task(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            agent_path = Path(temp_dir) / "sample.agent.md"
            agent_path.write_text(
                """
---
name: "Sample Agent"
description: "Imported description"
tools: [read, search]
user-invocable: false
---
Act carefully.
""",
                encoding="utf-8",
            )
            prompt_path = Path(temp_dir) / "sample.prompt.md"
            prompt_path.write_text(
                """
---
name: "Prompt Task"
description: "Prompt description"
agent: "EMU"
argument-hint: "focus_topic"
---
Focus on $focus_topic.
""",
                encoding="utf-8",
            )

            agent = load_workspace_agent_definition(agent_path, boundary_profile=BoundaryProfile())
            task = load_workspace_prompt_task(prompt_path)

        self.assertEqual(agent.display_name, "Sample Agent")
        self.assertEqual(agent.metadata["safe_tool_hints"], ("read", "search"))
        self.assertEqual(task.display_name, "Prompt Task")
        self.assertEqual(task.template_text, "Focus on $focus_topic.")