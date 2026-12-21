---
name: "Resume EMU AI Companion Program"
description: "Resume the AI companion build program from a previous handoff and continue with the next validated lot."
agent: "EMU AI Companion Program Runner"
argument-hint: "paste previous handoff, then set lot=auto|01|02|03|04|05|06|07|08|09"
---
Resume the EMU AI companion program from a previous handoff.

Mandatory behavior:
- start from the supplied handoff
- verify the fragile or unvalidated points first
- continue with the next recommended lot or the explicit lot requested
- preserve the product strategy:
  - companion around `eManagerII.exe`
  - `Mistral` as primary provider, not the only provider
  - agent and persona architecture
  - `FE3 Rally Engine Specialist` for engine-domain reasoning
  - `allow/deny` workflow for actions and edits
  - no automatic hardware write
- end with a fresh strict handoff and an approval question for the next lot