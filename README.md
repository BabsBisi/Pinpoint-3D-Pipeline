# Pinpoint 3D — Universal Engine Pipeline (Phase 2)
**© 2026 BabsBisi Tech · Proprietary & Confidential**

Automated DCC-to-Unreal Engine 5 asset preparation, collision generation, and live viewport hot-reload pipeline connecting **Blender**, **Autodesk Maya**, **Unreal Engine 5**, and **Pinpoint 3D Review Hub**.

## Repository Structure
- `/blender/pinpoint3d_addon.py` — Working v0.2 Blender Add-on (5-step scale/pivot/naming cleanup, bright-green `UCX_` convex collision generation, `.FBX` + manifest export, and `.GLB` web hub push).
- `/unreal/pinpoint3d_ue_receiver.py` — Working v0.1 Unreal Engine 5 Python Receiver & Hot-Reload listener with local rollback cache.

## Phase 2 Production Roadmap (Contractor Scope)
1. **Milestone 1:** Port UE5 Python receiver into compiled native C++ `.uplugin` (UE 5.3–5.6) with Studio Safe-Mode UI & PBR ORM material auto-wiring.
2. **Milestone 2:** Replace local sync directory with multi-tenant cloud WebSocket/REST sync (`Workspace_ID -> Project_ID -> Asset_ID` + optimistic version locking).
3. **Milestone 3:** Finalize Autodesk Maya (`PySide` + OpenMaya) adapter and package signed Windows & macOS installers.
4. **Milestone 4:** Beta studio hardening & 60-day post-launch technical support.

