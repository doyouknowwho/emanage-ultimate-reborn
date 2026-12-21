# EMU AI Companion State And Approval Contract

## Purpose

This document defines the minimum state and approval model that all later lots must preserve.

The companion must remain observable, explainable, and operator-controlled even while protocol and UI knowledge are still incomplete.

## Core Rules

- Keep raw facts separate from interpretations.
- Keep transport facts separate from UI facts and AI conclusions.
- Preserve provenance on every observation.
- Preserve explicit approval on every non-passive action.
- Do not collapse read-only observation, safe navigation, edits, and hardware writes into one generic action type.

## Unified State Domains

### Transport Domain

Tracks the live bridge and hardware session.

Minimum fields:

- bridge mode and availability
- device-connected status
- original-software-connected status
- session phase
- recent TX/RX frames
- decoded protocol events
- runtime warnings and transport anomalies

### Legacy UI Domain

Tracks what the original software appears to be doing.

Minimum fields:

- main-window presence
- active modal dialog
- active view or page
- selected tree item or panel
- blocking state
- UI observation freshness

### Engine Runtime Domain

Tracks live constants and transport-derived runtime values.

Minimum fields:

- available constants set
- last known value per constant
- freshness per constant
- evidence level per constant
- whether the value is direct, derived, or unavailable

### Conversation Domain

Tracks user interaction with the companion.

Minimum fields:

- active session id
- message history
- rolling summary
- active context bundle
- selected provider and model
- active agent and persona

### Assistant Domain

Tracks the companion presence state shown to the user.

Allowed states:

- `idle`
- `thinking`
- `observing-engine`
- `speaking`
- `awaiting-approval`
- `acting`
- `error`

The UI may render these states differently later, but the semantic set must stay stable unless a future lot updates this contract explicitly.

### Recommendation Domain

Tracks AI output that has not yet become an action.

Minimum fields:

- recommendation id
- source agent or persona
- textual rationale
- linked observations
- confidence label
- missing-data requests
- suggested next steps

### Approval Domain

Tracks every pending or historical action proposal.

Minimum fields:

- action id
- action class
- preview payload
- justification
- risk label
- approval state
- audit timestamps
- execution result

## Observation Metadata Contract

Every stored observation must support the following metadata, even if some fields are temporarily `null`.

- `source_kind`: `bridge`, `transport`, `ui_observer`, `assistant`, `agent`, `user`, or `system`
- `source_ref`: concrete source identifier such as module, device path, window class, or prompt id
- `observed_at`: timestamp in UTC
- `freshness_ms`: age or staleness budget
- `evidence_level`: `raw`, `partial`, or `reliable`
- `corroborated_by`: optional list of additional source refs
- `notes`: optional short explanation when interpretation is incomplete

`evidence_level` rules:

- `raw`: directly observed but not fully decoded or not yet trusted semantically
- `partial`: interpreted with incomplete reverse-engineering closure or limited runtime validation
- `reliable`: capture-backed, runtime-validated, or cross-checked strongly enough for normal user display

AI-generated recommendations may add a separate confidence label, but that label must never overwrite the evidence level of the underlying facts.

## Action Classes

The approval system must keep these classes separate:

- `observe`: passive reads, queries, or state refreshes
- `navigate`: reversible UI navigation without changing box contents
- `propose-edit`: a staged edit proposal that is not yet applied
- `validated-edit`: an approved edit ready for execution in a controlled path
- `hardware-write`: any action that can change box contents or trigger a write-side import/export path

## Approval Rules

- `observe` does not require approval.
- `navigate` requires visible intent and must remain reversible.
- `propose-edit`, `validated-edit`, and `hardware-write` always require explicit user approval.
- No category-level auto-approval is allowed until lot `09` defines it cleanly.
- Hardware write stays disabled by default even after approval infrastructure exists, until the specific path is validated.

## Action Lifecycle

Minimum lifecycle states:

- `draft`
- `preview-ready`
- `awaiting-approval`
- `allowed-once`
- `denied`
- `executing`
- `completed`
- `failed`
- `expired`

Required transitions:

- `draft` -> `preview-ready`
- `preview-ready` -> `awaiting-approval`
- `awaiting-approval` -> `allowed-once` or `denied`
- `allowed-once` -> `executing`
- `executing` -> `completed` or `failed`

`expired` is allowed from any pending state when context changed enough that the preview is no longer trustworthy.

## Preview Requirements

Every non-passive action preview must include:

- human-readable intent
- affected target such as UI view, file, or device scope
- current context snapshot
- risk label
- AI justification
- known unknowns when evidence is partial

If a meaningful diff exists, show it. If a diff does not exist, show the state comparison that justifies the action.

## Transport Ownership Constraint

The state model assumes one USB owner.

- If the bridge is active for `eManagerII.exe`, the companion consumes mirrored data from the broker.
- The companion must not silently open a second live session to the same device during that mode.
- Any standalone diagnostic mode must declare that it is not sharing device ownership with the original software.

## Safety Defaults

- Missing data must downgrade confidence rather than be filled by guesswork.
- A blocked or ambiguous UI state must prevent automation from acting.
- A partial protocol understanding must stay visible as partial in the state store and in recommendations.
- The approval center must remain the only route from recommendation to action.

## Exit Condition For This Contract

Later lots may refine fields or add derived state, but they must not remove:

- provenance metadata
- evidence-level separation
- assistant presence states
- action-class separation
- explicit approval before any non-passive sensitive action