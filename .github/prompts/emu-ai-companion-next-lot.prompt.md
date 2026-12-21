---
name: "Run EMU AI Companion Next Lot"
description: "Run exactly one next lot of the EMU AI companion program, then stop and ask for approval before the following lot."
agent: "EMU AI Companion Program Runner"
argument-hint: "lot=auto|01|02|03|04|05|06|07|08|09 ; mode=plan|implement ; resume=yes|no"
---
Execute exactly one lot of the EMU AI companion program.

Parameters:
- `lot`: `auto` by default. If `auto`, infer the next pending lot from the latest handoff provided in chat. If ambiguous, ask first.
- `mode`: `implement` by default when the lot is clearly scoped, otherwise `plan`.
- `resume`: `yes` if a handoff from the previous lot is provided in this chat; otherwise `no`.

Mandatory behavior:
- Execute only one lot.
- Reuse the existing bridge, rebuilt client, UI/runtime mapping, and FE3 agent definition.
- Use `EMU Reverse Orchestrator` for non-trivial decomposition.
- Use `FE3 Rally Engine Specialist` when the lot touches engine understanding, tuning advice, operating limits, or safety of recommendations.
- End with a strict handoff and a direct approval question for the next lot.