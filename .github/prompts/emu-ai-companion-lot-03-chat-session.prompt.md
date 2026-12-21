---
name: "EMU AI Companion Lot 03 - Chat And Session Layer"
description: "Implement the chat surface, session history, context reduction, and handoff-friendly conversation model for the companion."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `03` of the EMU AI companion program.

Goal:
- Build the conversation layer of the companion.

Requirements:
- freeform user chat during use of `eManagerII.exe`
- streaming responses
- session history and resume support
- compact session summaries and handoffs
- context bundles injected from bridge state, original-software UI state, active agent/persona, and engine observations
- noise reduction so long-running conversations stay useful

Bias toward robustness and continuity over novelty.