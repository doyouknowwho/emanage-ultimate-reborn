---
name: "EMU AI Companion Lot 07 - Modern Companion UI"
description: "Create the modern companion interface with chat, live engine state, software context, and visual assistant states."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `07` of the EMU AI companion program.

Goal:
- Build the companion UI.

Mandatory UI capabilities:
- a visual assistant presence with distinct states
- state cues for `thinking`, `observing-engine`, `speaking`, `awaiting-approval`, `acting`, and `error`
- a usable chat surface
- live engine constants and software-context panels
- recommendation panel
- provider selector
- agent/persona selector
- approval center for pending actions and edits

Design direction:
- workshop / telemetry / rally tool
- modern but serious
- not a generic AI dashboard

If no voice exists yet, map `speaking` to response streaming status.