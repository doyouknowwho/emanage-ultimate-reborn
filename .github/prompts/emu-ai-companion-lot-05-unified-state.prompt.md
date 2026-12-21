---
name: "EMU AI Companion Lot 05 - Unified State"
description: "Build the unified state model from EMU transport, live constants, original software context, and AI interpretation layers."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `05` of the EMU AI companion program.

Goal:
- Create the unified state model of the companion.

Requirements:
- separate raw transport, interpreted protocol events, live constants, original software context, AI recommendations, and pending actions
- know whether the box is connected, whether the original software is connected, which page is active, which live constants are available, and which values are reliable vs partial vs raw
- reuse the existing bridge and rebuilt runtime client rather than duplicating the live path
- include confidence metadata per constant and per observation where possible

The output of this lot must be suitable as the backbone for both UI and tuning advice.