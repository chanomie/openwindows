# Windows.Toggle Project Context (Version 2)

## Overview
Windows.Toggle v2 is a complete rewrite of the original utility. It monitors indoor and outdoor temperatures using the **NetAtmo API** to notify the user when to open or close windows for optimal HVAC efficiency.

## Architecture (v2)
- **Status:** In development (Rewrite from scratch).
- **Core Integration:** NetAtmo API (replacing Nest and Forecast.io).
- **Goal:** A modern, streamlined approach to window state management.

## Key Changes from v1
- **API Shift:** Migrated from Nest/Forecast.io to NetAtmo.
- **Logic:** Entirely new implementation focused on NetAtmo sensors.
- **Platform:** TBD (The previous version was a Perl-based macOS app).

## Legacy Version (v1)
The original Perl implementation is archived on the `v1` branch.
