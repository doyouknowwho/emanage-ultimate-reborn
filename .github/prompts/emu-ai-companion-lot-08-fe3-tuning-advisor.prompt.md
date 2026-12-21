---
name: "EMU AI Companion Lot 08 - FE3 Tuning Advisor"
description: "Build the engine and tuning advisory layer of the companion using FE3 Rally Engine Specialist as the domain authority."
agent: "EMU AI Companion Program Runner"
argument-hint: "mode=plan|implement"
---
Execute lot `08` of the EMU AI companion program.

Goal:
- Implement the engine and tuning advisory layer.

Mandatory behavior:
- use `FE3 Rally Engine Specialist` for engine, tuning, calibration limits, reliability, fuel, ignition, and operating-safety questions
- if direct subagent execution is not the right fit, apply its hierarchy of proof, certainty labels, and guardrails faithfully
- translate live constants and software context into workshop-usable observations, hypotheses, confidence levels, missing measurements, recommended checks, and suggested navigation targets inside the original software

Strict rule:
- active advice is required, but invention is forbidden
- if critical data is missing, ask for the right measurement instead of pretending certainty