# EMU AI Companion Backlog Lots 01 To 09

## Purpose

This document orders the companion work into one-lot slices that are testable, reversible, and aligned with the prompt inventory already present in the workspace.

## Sequencing Rules

- Build the narrowest reusable foundation before visible UX work.
- Reuse the working bridge and reconstructed client before inventing new runtime layers.
- Keep read-only observation ahead of action and approval features.
- Do not move hardware-write capability ahead of explicit preview and approval.

## Lot 01 - Architecture Product And Executable Backlog

Goal:

- freeze the architecture, stack choices, safety boundaries, and lot plan

Acceptance criteria:

- component map is written and approved
- transport ownership rule is explicit
- lot `01` to `09` boundaries are defined
- state and approval contract exists

Principal risks:

- runtime code starts before ownership and approval boundaries are fixed
- UI, transport, and AI responsibilities become coupled too early

## Lot 02 - AI Core And Provider Abstraction

Goal:

- implement the provider-neutral AI core with `Mistral` as default

Acceptance criteria:

- one provider interface shields the rest of the app from SDK details
- `Mistral` adapter works behind configuration-based model selection
- chat streaming works end-to-end
- structured outputs are supported where useful
- assistant presence states exist: `idle`, `thinking`, `observing-engine`, `speaking`, `awaiting-approval`, `acting`, `error`
- tests cover provider selection and the state machine contract

Principal risks:

- provider-specific conditionals leak into product layers
- streaming and structured-output support diverge across providers

## Lot 03 - Chat, Sessions, And Context Reduction

Goal:

- implement the conversation layer and resume model

Acceptance criteria:

- freeform chat works while using `eManagerII.exe`
- session history persists locally
- compact summaries and handoffs can resume a session cleanly
- context bundles can inject bridge state, legacy UI state, active persona, and engine observations
- long-running sessions stay usable through noise reduction or summarization

Principal risks:

- telemetry noise pollutes chat context
- session memory grows without control

## Lot 04 - Agents, Personas, And Prompt Composition

Goal:

- implement the companion customization layer

Acceptance criteria:

- agent registry exists
- persona activation works
- reusable prompts and task templates can be attached cleanly
- layered instruction composition exists
- capability and permission boundaries are explicit per agent
- `FE3 Rally Engine Specialist` can be called directly or emulated faithfully for engine and tuning reasoning

Principal risks:

- prompt sprawl becomes unmaintainable
- specialized agents bypass safety or certainty rules

## Lot 05 - Unified State Backbone

Goal:

- build the shared state model used by transport, UI, chat, and recommendations

Acceptance criteria:

- raw transport, interpreted protocol events, live constants, legacy UI context, AI recommendations, and pending actions are separate state domains
- the state can answer whether the box is connected, whether the original software is connected, which page is active, and which constants are available
- each observation carries evidence metadata such as provenance, freshness, and `raw` / `partial` / `reliable`
- the lot reuses the existing bridge and reconstructed runtime client instead of duplicating the live path

Principal risks:

- partial protocol knowledge looks fully trusted
- duplicated state sources drift out of sync

## Lot 06 - Safe Windows UI Observation And Navigation

Goal:

- implement the external Windows UI automation layer for `eManagerII.exe`

Acceptance criteria:

- main window and modal dialogs are detectable
- current view, active selection, relevant controls, and blocking states are exposed
- navigation primitives are limited to read-only inspection and reversible actions
- fragile legacy UI areas are documented instead of hidden
- no box writes, import/export automation, or destructive automation are introduced

Principal risks:

- owner-drawn or legacy controls resist inspection
- automation accidentally depends on unstable coordinates or side effects

## Lot 07 - Modern Companion UI

Goal:

- implement the modern companion shell

Acceptance criteria:

- the UI shows a visual assistant presence with distinct states
- the chat surface is usable during a workshop session
- live engine constants and legacy software context are visible together
- recommendation, provider, agent/persona, and approval panels are present
- the visual language feels like a serious workshop or telemetry tool, not a generic AI dashboard

Principal risks:

- the UI hides critical legacy context instead of complementing it
- visual polish arrives before operator control and clarity

## Lot 08 - FE3 Tuning Advisor

Goal:

- implement the engine and tuning advisory layer with FE3 authority

Acceptance criteria:

- engine and tuning questions use `FE3 Rally Engine Specialist` or faithfully apply its proof hierarchy and guardrails
- live constants and software context are translated into observations, hypotheses, missing measurements, and suggested checks
- confidence levels are visible to the user
- advice remains active without inventing certainty

Principal risks:

- incomplete measurements lead to overconfident advice
- the FE3 safety model is only partially applied

## Lot 09 - Approval Gating And Action Preview

Goal:

- implement the action and edit approval workflow

Acceptance criteria:

- every action beyond passive observation can show a preview first
- readable diff or comparison is shown when relevant
- the user can choose `allow once` or `deny`
- risk level and AI justification are preserved with the action record
- audit trail exists
- read-only, safe navigation, proposed edit, validated edit, and hardware write remain separate paths

Principal risks:

- opaque actions break user trust
- approval exceptions create hidden write paths

## Recommended Execution Policy

- Execute one lot at a time.
- Do not auto-start the next lot without explicit approval.
- If a lot cannot meet its acceptance criteria because a prior boundary is missing, fix the missing boundary first instead of pushing forward.