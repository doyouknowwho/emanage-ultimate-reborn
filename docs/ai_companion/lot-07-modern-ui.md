# EMU AI Companion Lot 07 Modern UI

## Scope implemented

- local web shell served from the companion package over localhost
- JSON plus SSE contract aligned with the rebuild_client browser monitor pattern
- workshop-oriented layout with presence rail, chat bay, telemetry stack, and approval bench
- provider, agent, and persona selectors backed by the existing config and customization registry
- read-only recommendation and approval surfaces fed from the unified state model

## Streaming behavior

- `speaking` is mapped to streamed text responses because no voice layer exists yet
- assistant state changes are emitted over SSE and reflected visually in the shell
- chat deltas stream into the active transcript before the final snapshot refresh

## Intentional limits

- approval execution remains out of scope for lot 07
- recommendation production is still fixture-backed or empty when the state has no records
- selector changes are safe control-surface updates only; they do not bypass later approval gates
- the shell is dependency-light and no-build by design in this lot