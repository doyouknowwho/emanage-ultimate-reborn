# EMU AI Companion Lot 01 Architecture

## Objective

Freeze the product and technical architecture for a modern AI companion around `eManagerII.exe`.

This lot defines boundaries and backlog only. It does not add runtime code, a second USB owner, or any write path to the box.

## Non-Negotiable Constraints

- The companion stays external to `eManagerII.exe` and integrates around the original software instead of replacing it in the first phase.
- The existing `bridge_emgusb/` bridge and `rebuild_client/` runtime knowledge are reused before any new transport layer is introduced.
- Windows 10/11 x64 is the primary target.
- The original software keeps ownership of the legacy workflow and screen layout.
- The companion must support chat, agents, personas, prompt customization, and multi-provider LLM usage with `Mistral` as the default provider.
- No automatic hardware write path is allowed.
- Any non-passive action must remain visible and approval-gated.

## Evidence To Reuse

- `bridge_emgusb/` already provides the validated x64 compatibility boundary for the original x86 application.
- `rebuild_client/` already contains the transport framing, runtime monitor, map-download path, log session tools, and a browser-based SSE monitor.
- `.github/prompts/emu-ai-companion-lot-02-provider-core.prompt.md` to `.github/prompts/emu-ai-companion-lot-09-approval-gating.prompt.md` already define the intended lot sequence.
- `original_software GReddy e-manage Ultimate/e-manage2US.txt` and `ghidra_exports/strings.json` expose major UI surfaces and page classes needed for later UI observation.
- `notes/` and `notes/livrables/` already distinguish read bursts, write bursts, and partial runtime knowledge, which is critical for approval and confidence handling.

## Architecture Overview

### 1. Legacy Runtime Host

Runs `eManagerII.exe` through the existing launcher and keeps the original product behavior intact.

Responsibilities:

- launch the original software in a supported Windows 10/11 x64 path
- keep the existing legacy-path compatibility behavior
- avoid modifying the original executable or embedding the companion in-process

### 2. EMGUSB Compatibility Bridge

Maintains the current x86 shim plus Python localhost broker as the only compatibility boundary between the original software and the real hardware.

Responsibilities:

- present the expected `EmgUsb.dll` surface to the legacy application
- own the real USB session
- serialize access to the box so later layers remain observers unless explicitly approved

### 3. Transport Observation And Telemetry Service

Extends the broker-side runtime to expose mirrored TX/RX frames, decoded protocol events, live samples, log chunks, and map-read artifacts.

Responsibilities:

- emit one local event stream for both the companion and diagnostics
- keep raw events and interpreted events separate
- expose read-only transport insight without creating another direct USB client

### 4. Original Software UI Observer

Adds an external Windows observer that detects the current legacy UI context without injecting into the target process.

Responsibilities:

- detect the main window and modal dialogs
- identify current view, active selection, and blocked states
- expose later navigation primitives that remain read-only or reversible by design

### 5. Unified State Store

Normalizes transport, UI, runtime, AI, and approval data into one local state graph.

Responsibilities:

- keep provenance, freshness, and evidence level on every observation
- merge live engine constants with software-context state
- provide one consistent backbone to the chat layer, UI shell, and approval center

### 6. AI Core And Provider Adapter

Provides a provider-neutral inference layer with `Mistral` as the default provider.

Responsibilities:

- chat completion and streaming
- provider/model selection
- structured outputs where useful
- assistant presence-state updates for the UI

### 7. Agent And Reasoning Layer

Separates the base EMU assistant persona from specialized reasoning agents.

Responsibilities:

- load layered instructions and reusable prompts
- enforce capability boundaries per agent
- route engine and tuning questions to `FE3 Rally Engine Specialist` or apply its proof hierarchy and guardrails faithfully

### 8. Companion Shell And Approval Center

Provides the modern companion interface as a separate application window.

Responsibilities:

- show chat, live state, software context, recommendations, and assistant presence
- surface provider and persona selection
- display pending actions, previews, and approval controls

## System Boundaries

### USB Ownership Rule

There is exactly one USB owner at a time.

- When `eManagerII.exe` runs through the bridge, the broker owns the device.
- The companion reads mirrored events from the broker instead of opening a second PyUSB session.
- Direct companion transport access is allowed only in standalone diagnostic modes that do not run the original software through the bridge.

### Safety Boundary

- Passive observation is allowed without approval.
- Reversible navigation, edits, imports, exports, or any future hardware write remain separate action classes.
- Hardware write stays disabled by default until an explicit approval workflow exists and the specific path is validated.

## Data Flow

```text
eManagerII.exe
    |
    v
EmgUsb shim (x86 compatibility surface)
    |
    v
Python broker / transport observation service
    |\
    | \__ EMU hardware over one owned USB session
    |
    \____ Unified state store
              |\
              | \__ AI core + agent layer
              | \__ Companion shell
              \____ Audit / approvals / session persistence
```

The original software UI observer feeds the unified state store in parallel to the transport observation service.

## Stack Choices

### Backend

- Python 3.13 for the companion backend and orchestration
- reuse the existing `rebuild_client/` package style and test flow

Rationale:

- the transport, live monitor, bridge broker, and map/log tooling already exist in Python
- the lowest-risk path is to extend the working runtime instead of splitting logic across languages too early

### Local API And Eventing

- localhost JSON endpoints for request/response control surfaces
- Server-Sent Events for streaming runtime and assistant state

Rationale:

- this matches the current browser monitor pattern already proven in the repo
- it avoids adding a message bus before the state model is frozen

### UI Shell

- local web UI first
- optional WebView2 host later if a native shell becomes necessary

Rationale:

- a browser-first shell accelerates iteration while the state model and approval UX are still moving
- it reuses the current SSE-driven UI path already present in `rebuild_client/`

### Windows UI Observation

- `pywinauto` with a Win32-first approach
- keep a narrow fallback seam for a helper process only if owner-drawn controls block inspection

Rationale:

- the target is a legacy 32-bit Win32/MFC application
- read-only context extraction should stay external and low-risk

### Persistence

- SQLite for sessions, summaries, approvals, and audit trail
- JSON exports for debug snapshots and context bundles

### LLM Providers

- provider-neutral interface
- `Mistral` default implementation
- later providers plug in behind the same interface

## Proposed Repository Shape For Later Lots

Lot 01 does not create runtime scaffolding, but the later implementation should fit under one companion root instead of scattering logic across the repo.

Recommended target shape for later lots:

```text
companion_app/
  README.md
  pyproject.toml
  src/
    emu_companion/
      ai/
      agents/
      approvals/
      sessions/
      state/
      ui_observer/
      web/
  tests/
docs/ai_companion/
```

`bridge_emgusb/` and `rebuild_client/` remain the transport and compatibility foundations and are not duplicated into the companion package.

## Out Of Scope For Lot 01

- no provider SDK integration yet
- no new UI shell implementation yet
- no pywinauto automation yet
- no companion database schema yet
- no FE3 tuning logic implementation yet
- no allow/deny engine implementation yet

## Exit Criteria For Lot 01

Lot 01 is complete when:

- the architecture is frozen in writing
- the lot-by-lot backlog is explicit and ordered
- the state and approval contract is explicit enough to constrain later implementation
- the repo has not introduced a premature runtime scaffold that could lock in the wrong ownership boundaries