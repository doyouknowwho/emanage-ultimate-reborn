---
name: "EMU AI Companion Lot 09 - Approval Gating"
description: "Implement the preview and allow/deny workflow for actions and edits proposed by the companion."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `09` of the EMU AI companion program.

Goal:
- Implement the approval workflow for actions and edits.

Requirements:
- preview before action
- readable diff or comparison when relevant
- AI justification and risk level
- explicit `allow once` / `deny`
- optional category-level allowance only if the architecture stays clean
- audit trail
- strict separation between read-only, safe navigation, proposed edit, validated edit, and hardware write paths

The result must make the companion controllable and transparent, never opaque.