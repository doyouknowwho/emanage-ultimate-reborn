# EMU AI Companion Lot 08 FE3 Tuning Advisor

## Scope implemented

- FE3-governed advisory service layered on top of the unified companion state
- deterministic proof hierarchy and measurement gating for fueling, ignition, knock, thermal margin, and reliability discussions
- structured recommendation payloads carrying certainty labels, confidence basis, measurement gaps, navigation targets, and ranked risks
- runtime integration so the web shell recommendation panel is driven by live state instead of a hardcoded demo record

## Guardrails preserved

- active advice is present, but it never upgrades missing measurements into certainty
- FE3 certainty labels are used verbatim: `[CERTIFIE]`, `[FORTEMENT PROBABLE]`, `[HYPOTHESE]`, `[A MESURER / A VALIDER]`
- missing measurements remain explicit and continue to flatten into compatibility strings for the existing shell
- navigation suggestions stay preview-only and do not create approval items or executable actions

## Current limits

- recommendation generation is deterministic in this lot; it does not rely on remote LLM output to stay safe offline and testable
- signal mapping is keyword-based and therefore conservative; unknown live constants are ignored rather than guessed
- approval workflows, staged edit diffs, and any hardware write path remain reserved for lot 09