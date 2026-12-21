---
name: "EMU AI Companion Lot 02 - Provider Core"
description: "Build the LLM provider abstraction and AI core with Mistral as the primary provider."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `02` of the EMU AI companion program.

Goal:
- Implement the AI core and provider abstraction layer.

Requirements:
- `Mistral` is the default provider.
- Other providers must be swappable without rewriting the app.
- The rest of the application must not depend on provider SDK details.
- Support text chat, streaming, configuration-based provider/model selection, and structured outputs when useful.
- Model the assistant state for the UI: `idle`, `thinking`, `observing-engine`, `speaking`, `awaiting-approval`, `acting`, `error`.

Avoid:
- a provider-specific architecture
- scattered provider conditionals through the product layers

Add the tests and validation needed for a clean foundation.