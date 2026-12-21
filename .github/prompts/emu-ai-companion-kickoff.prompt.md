---
name: "Kick Off EMU AI Companion Program"
description: "Start the EMU AI companion build program at lot 01, then stop with a handoff and ask approval for the next lot."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Start the EMU AI companion program at lot `01`.

Mandatory behavior:
- execute lot `01` only
- use the existing workspace evidence and architecture constraints
- stop after the lot is complete
- produce a strict handoff
- ask explicitly whether lot `02` should be launched next