# Contributing to Pinpoint 3D

Thank you for your interest in contributing to **Pinpoint 3D** by **BabsBisi Tech**! We welcome bug reports, schema refinements, and pull requests across our DCC add-ons, engine receivers, and open spatial review specifications.

---

## Repository Layout

* **`/blender/Pinpoint3D_addon.py`** — Blender 3D add-on for automated asset cleanup, collision generation, and Review Hub export.
* **`/unreal/Pinpoint3D_ue_receiver.py`** — Unreal Engine 5 Python receiver and safe-mode viewport hot-reload listener.
* **`/spec/pinpoint-spatial-schema.json`** — Open JSON Schema for surface-locked 3D spatial review pins.
* **`/spec/sync_manifest.schema.json`** — Open JSON Schema for cross-DCC to engine sync manifests.

---

## How to Contribute

### 1. Reporting Bugs
Before opening a new issue, please check existing issues to avoid duplicates. When submitting a bug report, include:
* **Tool & Version:** (e.g., Blender 4.2, Unreal Engine 5.4, OS)
* **Plugin Version:** (e.g., `Pinpoint3D_addon.py` v0.3.2)
* **Steps to Reproduce:** Clear steps and any console/log error output.

### 2. Submitting Pull Requests
1. Fork the repository and create a new branch from `main` (e.g., `fix/blender-uv-export` or `feat/godot-receiver`).
2. Keep pull requests focused on a single bug fix, schema update, or feature.
3. **Code Guidelines:**
   * Keep DCC plugins and engine receivers self-contained with minimal external dependencies so artists can install them with one click.
   * Do not hardcode API keys, authentication tokens, or private endpoints.
   * Ensure any changes to `/spec` remain valid JSON Schema and maintain backward compatibility where possible.
   * Include the SPDX license header at the top of any new source files:
     ```python
     # SPDX-License-Identifier: Apache-2.0
     # Copyright (c) 2026 BabsBisi Tech
     ```
4. Test your changes locally in the target DCC or game engine before submitting.

---

## Contributor License Agreement (CLA)

By submitting a pull request or code contribution to this repository, you confirm and agree that:
1. **Original Work:** You are the original author of the contribution and have the legal right to submit it.
2. **License Grant:** Your contribution is licensed under the **Apache License 2.0**, and you additionally grant **BabsBisi Tech** a perpetual, worldwide, non-exclusive, royalty-free right to use, modify, distribute, and sublicense your contribution across both open-source releases and proprietary Pinpoint 3D services.
3. **No Confidential Information:** Your submission does not contain proprietary or confidential code belonging to any third party or employer.

---

## Scope Note

This repository covers open-source plugins, engine receivers, and specifications only. For feature requests or support related to the hosted **Pinpoint 3D Review Hub** web workspace (`orbit-pin-review.lovable.app`), please use the feedback options on the website.
