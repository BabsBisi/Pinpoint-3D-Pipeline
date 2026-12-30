# Pinpoint 3D — Slate C++ to Python Bridge Cheat Sheet

`Pinpoint3D_UE.py` already handles all FBX/UCX imports, `.uasset` snapshotting, token verification, and `~/Pinpoint3D_Sync` polling. The C++ Editor plugin only needs to render the Slate UI, show `FSlateNotificationManager` toasts, and invoke these existing Python functions via `IPythonScriptPlugin::Get()->ExecPythonCommand(...)`.

## 1. Startup & Shutdown
* **On Editor Startup (`StartupModule`):**
  ```python
  import Pinpoint3D_UE
  Pinpoint3D_UE.start_pinpoint_listener()
  ```
* **On Editor Shutdown (`ShutdownModule`):**
  ```python
  import Pinpoint3D_UE
  Pinpoint3D_UE.stop_pinpoint_listener()
  ```

## 2. UI Button -> Python Function Mapping

| UI Element in Wireframe | Python Command to Execute | Expected Behavior |
| :--- | :--- | :--- |
| **[ Save / Verify ]** button | `Pinpoint3D_UE.verify_plugin_token("<TOKEN>", "<PROJECT_CODE>") | Calls `POST /api/v1/verify-token` (30 monthly syncs on Free/Student tier) and updates `workspace_name` in state. |
| **(o) Safe Mode** radio button | `Pinpoint3D_UE.set_sync_mode(True)` | Queues incoming FBX updates in `pending_updates` and waits for manual pull. |
| **(o) Live Auto-Sync** radio button | `Pinpoint3D_UE.set_sync_mode(False)` | Immediately snapshots `.uasset` and hot-reloads incoming FBX updates. |
| **[ Pull v(X) Update Now ]** button | `Pinpoint3D_UE.pull_pending_update()` | Imports queued FBX + `UCX_` collision, updates viewport, and clears pending queue. |
| **[ <- 1-Click Rollback to v(prev) ]** button | `Pinpoint3D_UE.rollback_previous_version()` | Restores cached `.uasset` from `Saved/PinpointCache/` and calls `reload_packages()`. |

## 3. Reading Live UI State & Triggering Toast Notifications
Poll `Pinpoint3D_UE.get_ui_state()` (every ~0.5s while the panel is open, or on timer) to keep the Slate panel synced:
* **`state["workspace_name"]`** -> Renders `Status: Connected (...)`
* **state["project_code"]** -> Renders the active Project ID (e.g., PRJ-001) in the Project input box and status header.
* **`state["safe_mode"]`** -> Sets active radio button (`True` = State A, `False` = State B)
* **`state["pending_updates"]`** -> When a new key appears here in Safe Mode, fire `FSlateNotificationManager` toast (`"Pinpoint 3D: [Asset] v[X] is ready"`) and reveal `[ Pull v(X) Update Now ]`.
* **`state["last_synced"]`** -> Renders `Last Synced` / `Auto-Updated to v(X)` label and timestamp.
* **`state["rollback_history"]`** -> Enables/disables `[ <- 1-Click Rollback ]` when history is non-empty.
