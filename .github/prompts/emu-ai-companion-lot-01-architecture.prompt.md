---
name: "EMU AI Companion Lot 01 - Architecture"
description: "Define the architecture and executable backlog for the AI companion integrated around eManagerII.exe."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `01` of the EMU AI companion program.

Goal:
- Define the complete product and technical architecture of the companion around `eManagerII.exe`.

Cover explicitly:
- transport observation around the EMU bridge
- understanding of the original software UI
- chat UX
- engine/tuning reasoning surface
- agent and persona system
- provider abstraction with `Mistral` as the primary provider
- `allow/deny` workflow for edits and actions
- modern companion UI states and presence

Deliverables expected:
- a clear architecture proposal
- stack choices justified for Windows 10/11
- a phased backlog ordered from foundational to visible
- acceptance criteria and risks per lot

If the first foundational slice is clearly scoped, implement it after the plan. Otherwise stop at the plan.