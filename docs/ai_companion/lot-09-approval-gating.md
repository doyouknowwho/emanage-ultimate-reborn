# EMU AI Companion Lot 09 Approval Gating

## Scope implemented

- approval service layered on the existing pending-action domain, without introducing a second action state tree
- preview, request-approval, allow-once, deny, execute, and detail endpoints in the local web shell runtime
- SQLite audit persistence for action previews, operator decisions, expiration, and execution outcomes
- approval-center UI updates so recommendations can spawn previews and pending actions expose explicit operator controls

## Safety constraints preserved

- execution still requires an explicit allow-once decision per action
- only reversible navigation is executable in this lot, currently limited to `focus-main-window`
- structured edit proposals, validated edits, and hardware writes stay previewable or blocked rather than silently executed
- stale previews expire automatically when the observed UI primitive disappears or the executable state changes

## Current limits

- category-wide approvals and long-lived execution grants remain out of scope
- action execution stays local to the UI observer seam; there is still no automatic write path to the EMU box
- the approval-center frontend is intentionally no-build and dependency-light, so interactions remain simple and auditable