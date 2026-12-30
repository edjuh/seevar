# Contributing to SeeVar

Objective: Defines the technical standards, workflow rules, and header requirements for SeeVar contributors.

Version: 1.3.0

## 1. Garmt Header Standard
Every Python file (`.py`) must begin with a PEP 257 docstring.

Required fields:
- Filename
- Version
- Objective

## 2. Architectural Pillars
All new logic must fall into one of these pillars:
1. PREFLIGHT: data harvesting, vetting, horizon logic, scheduling
2. FLIGHT: hardware orchestration and acquisition via Alpaca-native control
3. POSTFLIGHT: solved astrometry, dark-calibrated photometry, and reporting

## 3. Hardware interfaces

Use the endpoints documented in [the hardware protocol](logic/API_PROTOCOL.MD). Keep firmware-specific behavior behind the device interface.

## 4. Core Logic Constraints
- Never hardcode install-specific paths when a project-root-relative or config-based path will do.
- Current production photometry is raw Bayer-green, untransformed `TG`.
- Production photometry should not depend on naive debayering.
- If a frame is not proven by calibration/WCS/QC, it must not be accepted.

## 5. Pull Request Protocol
Before merging:
1. Verify the logic docs still reflect the real architecture.
2. Run the repository checks and verify the affected workflow.
3. Keep changes scoped and scientifically honest.
