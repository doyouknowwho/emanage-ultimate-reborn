# EMU AI Companion Lot 06 UI Automation

## Scope implemented

- external UI observation only, with no injection into `eManagerII.exe`
- zero-dependency seam in `companion_app/src/emu_companion/ui_observer/`
- fake backend for deterministic tests and native Win32 backend for live discovery on Windows
- projection into the lot 05 `legacy_ui` domain
- safe navigation primitives kept read-only or reversible

## Current navigation boundary

- `focus-main-window` is the only executable primitive in this lot
- page selection and `Map Tree` toggling are preview-only
- modal dialogs stay blockers, not actions
- no import/export/save dialog execution is allowed here

## Fragile areas kept explicit

- owner-drawn map grids and `Map Trace` overlays remain external blind spots
- tree item selection is not yet promoted to a reliable fact unless a standard control exposes it clearly
- generic `CMap*View` detection without corroborating labels is downgraded to ambiguous or partial
- `Parameter Setting` page identity is stronger than sub-control semantics in the current evidence base
- bridge runtime relocation means process discovery must stay PID-first or process-name-first, not path-first

## Planned next evidence lift

- capture one real `Parameter Setting` window tree
- capture one real map page window tree
- capture one real `Save confirmation` modal
- promote evidence from `partial` to `reliable` only where class, title, and runtime context line up cleanly