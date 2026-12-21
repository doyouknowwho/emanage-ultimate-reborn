---
name: "EMU AI Companion Lot 06 - UI Automation"
description: "Implement safe Windows UI automation and context extraction for eManagerII.exe."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `06` of the EMU AI companion program.

Goal:
- Implement the Windows UI automation layer for `eManagerII.exe`.

Requirements:
- detect the main window and modal dialogs
- identify current view, active selection, relevant controls, and blocking states
- expose safe navigation primitives the companion can reason about
- begin read-only, then allow only reversible navigational actions

Strict exclusions for this lot:
- no write to the box
- no destructive import/export path
- no unsafe automation that bypasses user confirmation

Document fragile legacy UI areas instead of hiding them.