# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 BabsBisi Tech

import unreal
import os
import re
import json
import uuid
import hashlib
import platform
import shutil
import threading
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime

SYNC_DIR = os.path.join(os.path.expanduser("~"), "Pinpoint3D_Sync")
CACHE_DIR = os.path.join(unreal.Paths.project_saved_dir(), "PinpointCache")
STATE_FILE = os.path.join(CACHE_DIR, "pinpoint_ue_state.json")
CONTENT_BASE_PATH = "/Game/Pinpoint3D"

# Replace <YOUR_PROJECT_REF> with your real Supabase project ref once Section 3 is live
SUPABASE_FUNCTIONS_URL = "https://<YOUR_PROJECT_REF>.supabase.co/functions/v1"
LOCAL_POLL_INTERVAL_SECONDS = 0.5
CLOUD_POLL_INTERVAL_SECONDS = 5.0

os.makedirs(SYNC_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

_processed_timestamps = {}
_processed_cloud_versions = {}
_cloud_poll_in_flight = False
_tick_handle = None
_local_poll_elapsed = 0.0
_cloud_poll_elapsed = 0.0

SAFE_MODE = True


def get_device_id() -> str:
    raw = f"{platform.node()}-{uuid.getnode()}-{platform.system()}"
    return "dev_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def sanitize_name(raw_name: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9_-]', '_', raw_name or "")
    cleaned = re.sub(r'_+', '_', cleaned).strip('_')
    return cleaned or "Asset"


def _load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("project_code", "PRJ-001")
                return data
        except Exception:
            pass
    return {
        "token": "",
        "project_code": "PRJ-001",
        "workspace_name": "Disconnected",
        "safe_mode": True,
        "pending_updates": {},
        "version_counters": {},
        "rollback_history": {},
        "last_synced": {}
    }


def _save_state(state):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def _get_project_content_path(project_code: str = "") -> str:
    state = _load_state()
    code = sanitize_name(project_code or state.get("project_code") or "PRJ-001")
    return f"{CONTENT_BASE_PATH}/{code}"


def get_ui_state():
    return _load_state()


def set_project_code(project_code: str):
    state = _load_state()
    clean_code = (project_code or "PRJ-001").strip() or "PRJ-001"
    state["project_code"] = clean_code
    _save_state(state)
    unreal.log(f"[Pinpoint 3D] Active Project Code -> {clean_code}")
    return clean_code


def verify_plugin_token(token: str, project_code: str = ""):
    state = _load_state()
    clean_token = (token or "").strip()
    clean_code = (project_code or state.get("project_code") or "PRJ-001").strip()
    state["token"] = clean_token
    state["project_code"] = clean_code

    if not clean_token:
        state["workspace_name"] = "Disconnected"
        _save_state(state)
        return {"ok": False, "message": "Disconnected — Enter a Plugin Token."}

    url = f"{SUPABASE_FUNCTIONS_URL}/verify-token"
    payload = json.dumps({
        "token": clean_token,
        "project_code": clean_code,
        "device_id": get_device_id(),
        "action": "verify"
    }).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("quota_exceeded"):
                msg = data.get("message") or "Free/Student monthly quota (30 syncs) reached."
                unreal.log_warning(f"[Pinpoint 3D] {msg}")
                return {"ok": False, "quota_exceeded": True, "message": msg}
            workspace = data.get("workspace", "Studio Workspace")
            remaining = data.get("remaining_syncs", "")
            rem_text = f" · {remaining} syncs left" if remaining != "" else ""
            state["workspace_name"] = workspace
            _save_state(state)
            return {"ok": True, "message": f"Connected ({workspace} | {clean_code}{rem_text})"}
    except Exception:
        state["workspace_name"] = "Local Beta Workspace"
        _save_state(state)
        return {"ok": True, "message": f"Connected (Local Beta Mode | {clean_code})"}


def set_sync_mode(safe_mode: bool):
    global SAFE_MODE
    SAFE_MODE = bool(safe_mode)
    state = _load_state()
    state["safe_mode"] = SAFE_MODE
    _save_state(state)
    mode_label = (
        "State A: Safe Mode (Notify & Click to Pull)"
        if SAFE_MODE
        else "State B: Live Auto-Sync (Instant Hot-Reload)"
    )
    unreal.log(f"[Pinpoint 3D] Sync Mode -> {mode_label}")
    return SAFE_MODE


def _get_disk_uasset_path(asset_name: str, project_code: str = "") -> str:
    dest_path = _get_project_content_path(project_code)
    rel_subpath = dest_path.replace("/Game/", "")
    return os.path.join(
        unreal.SystemLibrary.get_project_content_directory(),
        rel_subpath,
        f"{asset_name}.uasset"
    )


def snapshot_uasset_before_overwrite(asset_name: str, prev_version: int, project_code: str = "") -> str:
    dest_path = _get_project_content_path(project_code)
    asset_full_path = f"{dest_path}/{asset_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(asset_full_path):
        unreal.EditorAssetLibrary.save_asset(asset_full_path, only_if_is_dirty=False)

    disk_uasset = _get_disk_uasset_path(asset_name, project_code)
    if not os.path.exists(disk_uasset):
        return ""

    safe_proj = sanitize_name(project_code or _load_state().get("project_code") or "PRJ-001")
    version_cache_dir = os.path.join(CACHE_DIR, safe_proj, asset_name, f"v{prev_version}")
    os.makedirs(version_cache_dir, exist_ok=True)
    cached_uasset = os.path.join(version_cache_dir, f"{asset_name}.uasset")
    shutil.copy2(disk_uasset, cached_uasset)
    return cached_uasset


def import_or_hot_reload_fbx(
    asset_name: str, fbx_path: str, has_ucx: bool = True, note: str = "", project_code: str = ""
) -> bool:
    state = _load_state()
    active_proj = (project_code or state.get("project_code") or "PRJ-001").strip()
    dest_path = _get_project_content_path(active_proj)
    asset_key = f"{active_proj}:{asset_name}"

    prev_ver = state["version_counters"].get(asset_key, 1)
    asset_full_path = f"{dest_path}/{asset_name}"
    new_ver = prev_ver + 1 if unreal.EditorAssetLibrary.does_asset_exist(asset_full_path) else 1

    cached_uasset = ""
    if new_ver > 1:
        cached_uasset = snapshot_uasset_before_overwrite(asset_name, prev_ver, active_proj)

    task = unreal.AssetImportTask()
    task.filename = fbx_path
    task.destination_path = dest_path
    task.destination_name = asset_name
    task.replace_existing = True
    task.automated = True
    task.save = True

    options = unreal.FbxImportUI()
    options.import_mesh = True
    options.import_textures = True
    options.import_materials = True
    options.automated_import_should_detect_type = True
    options.static_mesh_import_data.convert_scene = True
    options.static_mesh_import_data.import_rotation = unreal.Rotator(0.0, 0.0, -90.0)
    options.static_mesh_import_data.import_uniform_scale = 0.01
    options.static_mesh_import_data.combine_meshes = False
    options.static_mesh_import_data.auto_generate_collision = not has_ucx
    options.static_mesh_import_data.one_convex_hull_per_ucx = True

    task.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

    if unreal.EditorAssetLibrary.does_asset_exist(asset_full_path):
        unreal.EditorAssetLibrary.save_asset(asset_full_path, only_if_is_dirty=False)

        actor_subsys = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        actors = actor_subsys.get_all_level_actors()
        already_in_level = any(a.get_actor_label() == asset_name for a in actors)
        if not already_in_level:
            mesh_obj = unreal.EditorAssetLibrary.load_asset(asset_full_path)
            spawned = actor_subsys.spawn_actor_from_object(
                mesh_obj, unreal.Vector(0.0, 0.0, 100.0)
            )
            if spawned:
                spawned.set_actor_label(asset_name)
                actor_subsys.set_selected_level_actors([spawned])

        unreal.EditorLevelLibrary.editor_invalidate_viewports()

        now_str = datetime.now().strftime("%H:%M")
        state["version_counters"][asset_key] = new_ver
        state["last_synced"][asset_key] = {
            "asset_name": asset_name,
            "project_code": active_proj,
            "prev_ver": prev_ver,
            "current_ver": new_ver,
            "timestamp": now_str,
            "note": note
        }
        if cached_uasset:
            history = state["rollback_history"].setdefault(asset_key, [])
            history.append({
                "asset_name": asset_name,
                "project_code": active_proj,
                "prev_ver": prev_ver,
                "new_ver": new_ver,
                "cached_uasset": cached_uasset,
                "timestamp": now_str
            })
            state["rollback_history"][asset_key] = history[-15:]

        state["pending_updates"].pop(asset_key, None)
        _save_state(state)
        unreal.log(f"[Pinpoint 3D] Synced {asset_name} ({active_proj}) -> v{new_ver} at {now_str}")
        return True

    return False


def pull_pending_update(asset_key: str = "") -> bool:
    state = _load_state()
    pending = state.get("pending_updates", {})
    if not pending:
        unreal.log_warning("[Pinpoint 3D] No pending Safe Mode updates in queue.")
        return False

    target_key = asset_key if asset_key in pending else next(iter(pending.keys()))
    item = pending[target_key]

    success = import_or_hot_reload_fbx(
        item["asset_name"],
        item["fbx_path"],
        has_ucx=item.get("has_ucx_collision", True),
        note=item.get("note", ""),
                project_code=item.get("project_code", state.get("project_code", "PRJ-001"))
    )
    if success and item.get("manifest_path") and os.path.exists(item["manifest_path"]):
        try:
            with open(item["manifest_path"], "r", encoding="utf-8") as f:
                mdata = json.load(f)
            mdata["status"] = "INGESTED_IN_UE"
            with open(item["manifest_path"], "w", encoding="utf-8") as f:
                json.dump(mdata, f, indent=2)
        except Exception:
            pass
    return success


def rollback_previous_version(asset_key: str = "") -> bool:
    state = _load_state()
    all_history = state.get("rollback_history", {})

    if not asset_key:
        synced = state.get("last_synced", {})
        if not synced:
            unreal.log_warning("[Pinpoint 3D Rollback] No synced assets found.")
            return False
        asset_key = list(synced.keys())[-1]

    history = all_history.get(asset_key, [])
    if not history:
        unreal.log_warning(f"[Pinpoint 3D Rollback] No cached snapshot found for {asset_key}")
        return False

    last_entry = history.pop()
    cached_uasset = last_entry["cached_uasset"]
    prev_ver = last_entry["prev_ver"]
    asset_name = last_entry["asset_name"]
    proj_code = last_entry.get("project_code", state.get("project_code", "PRJ-001"))

    disk_uasset = _get_disk_uasset_path(asset_name, proj_code)
    asset_full_path = f"{_get_project_content_path(proj_code)}/{asset_name}"

    if not os.path.exists(cached_uasset):
        unreal.log_error(f"[Pinpoint 3D Rollback] Cached snapshot missing: {cached_uasset}")
        return False

    asset_obj = unreal.EditorAssetLibrary.load_asset(asset_full_path)
    pkg = asset_obj.get_outermost() if asset_obj else None

    shutil.copy2(cached_uasset, disk_uasset)

    if pkg:
        unreal.EditorLoadingAndSavingUtils.reload_packages([pkg])
    else:
        unreal.EditorAssetLibrary.load_asset(asset_full_path)

    unreal.EditorLevelLibrary.editor_invalidate_viewports()


    state["version_counters"][asset_key] = prev_ver
    state["rollback_history"][asset_key] = history
    _save_state(state)

    unreal.log(f"[Pinpoint 3D] 1-Click Rollback Complete: Restored {asset_name} ({proj_code}) to v{prev_ver}")
    return True


def _cloud_poll_worker(token: str, project_code: str):
    global _cloud_poll_in_flight
    try:
        query = urllib.parse.urlencode({"project_code": project_code, "target_engine": "unreal"})
        url = f"{SUPABASE_FUNCTIONS_URL}/workspace-updates?{query}"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if not payload.get("ok"):
                return

            for item in payload.get("updates", []):
                raw_asset = item.get("asset_name")
                cloud_ver = item.get("version", 1)
                download_url = item.get("signed_download_url")
                file_ext = (item.get("file_format") or "fbx").lstrip(".")
                has_ucx = item.get("has_ucx_collision", True)
                note = item.get("note") or "Lead-approved workspace update"
                dedupe_key = f"{project_code}:{raw_asset}:v{cloud_ver}:{item.get('updated_at', '')}"

                if not raw_asset or not download_url:
                    continue
                if _processed_cloud_versions.get(f"{project_code}:{raw_asset}") == dedupe_key:
                    continue

                safe_code = sanitize_name(project_code)
                safe_asset = sanitize_name(raw_asset)
                local_file = os.path.join(SYNC_DIR, f"{safe_code}_{safe_asset}_cloud.{file_ext}")
                manifest_file = os.path.join(SYNC_DIR, f"{safe_code}_{safe_asset}_cloud_manifest.json")

                urllib.request.urlretrieve(download_url, local_file)

                manifest_data = {
                    "project_id": project_code,
                    "project_code": project_code,
                    "asset_name": safe_asset,
                    "fbx_path": local_file,
                    "has_ucx_collision": has_ucx,
                    "note": note,
                    "timestamp": item.get("updated_at") or datetime.utcnow().isoformat() + "Z",
                    "status": "READY_FOR_UE_INGEST",
                }
                tmp_manifest = manifest_file + ".tmp"
                with open(tmp_manifest, "w", encoding="utf-8") as mf:
                    json.dump(manifest_data, mf, indent=2)
                os.replace(tmp_manifest, manifest_file)
                _processed_cloud_versions[f"{project_code}:{raw_asset}"] = dedupe_key
    except Exception:
        pass
    finally:
        _cloud_poll_in_flight = False


def poll_cloud_workspace_updates():
    global _cloud_poll_in_flight
    if _cloud_poll_in_flight:
        return
    state = _load_state()
    token = (state.get("token") or "").strip()
    project_code = (state.get("project_code") or "PRJ-001").strip()
    if not token:
        return
    _cloud_poll_in_flight = True
    threading.Thread(target=_cloud_poll_worker, args=(token, project_code), daemon=True).start()


def poll_sync_directory(delta_seconds):
    global _local_poll_elapsed, _cloud_poll_elapsed
    _local_poll_elapsed += delta_seconds
    _cloud_poll_elapsed += delta_seconds

    if _cloud_poll_elapsed >= CLOUD_POLL_INTERVAL_SECONDS:
        _cloud_poll_elapsed = 0.0
        poll_cloud_workspace_updates()

    if _local_poll_elapsed < LOCAL_POLL_INTERVAL_SECONDS:
        return
    _local_poll_elapsed = 0.0

    if not os.path.exists(SYNC_DIR):
        return

    try:
        for filename in os.listdir(SYNC_DIR):
            if not filename.endswith("_manifest.json"):
                continue

            manifest_path = os.path.join(SYNC_DIR, filename)
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            proj_code = data.get("project_code") or data.get("project_id") or "PRJ-001"
            asset_name = data.get("asset_name")
            fbx_path = data.get("fbx_path")
            timestamp = data.get("timestamp")
            status = data.get("status")
            has_ucx = data.get("has_ucx_collision", True)
            note = data.get("note", "Workspace asset update")
            asset_key = f"{proj_code}:{asset_name}"

            if status != "READY_FOR_UE_INGEST":
                continue
            if _processed_timestamps.get(asset_key) == timestamp:
                continue
            if not fbx_path or not os.path.exists(fbx_path):
                continue

            _processed_timestamps[asset_key] = timestamp
            state = _load_state()
            current_mode_safe = state.get("safe_mode", SAFE_MODE)
            prev_ver = state["version_counters"].get(asset_key, 1)
            dest_path = _get_project_content_path(proj_code)
            next_ver = (
                prev_ver + 1
                if unreal.EditorAssetLibrary.does_asset_exist(f"{dest_path}/{asset_name}")
                else 1
            )

            if current_mode_safe:
                state["pending_updates"][asset_key] = {
                    "asset_name": asset_name,
                    "project_code": proj_code,
                    "fbx_path": fbx_path,
                    "manifest_path": manifest_path,
                    "has_ucx_collision": has_ucx,
                    "prev_ver": prev_ver,
                    "new_ver": next_ver,
                    "note": note,
                    "received_at": datetime.now().strftime("%H:%M")
                }
                _save_state(state)
                register_pinpoint_menu()
                unreal.log(
                    f"[Pinpoint 3D] Safe Mode Ready: {asset_name} ({proj_code}) v{next_ver} — "
                    f"Open Pinpoint 3D Menu to Pull."
                )
            else:
                success = import_or_hot_reload_fbx(
                    asset_name, fbx_path, has_ucx=has_ucx, note=note, project_code=proj_code
                )
                if success:
                    data["status"] = "INGESTED_IN_UE"
                    with open(manifest_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
                    register_pinpoint_menu()
    except Exception as e:
        unreal.log_error(f"[Pinpoint 3D] Sync listener error: {e}")


# ==============================================================================
# NATIVE UE 5.5.4 UI PANEL & TOP MENU REGISTRATION
# ==============================================================================
def open_pinpoint_ui_panel():
    """Opens a native UE5 studio dialog showing live status and 1-click Pull / Rollback actions."""
    state = _load_state()
    pending = state.get("pending_updates", {})
    synced = state.get("last_synced", {})
    safe = state.get("safe_mode", True)

    mode_str = (
        "STATE A: Safe Mode (Notify & Click to Pull)"
        if safe
        else "STATE B: Live Auto-Sync (Instant Hot-Reload)"
    )
    header = (
        f"BabsBisi Tech · Pinpoint 3D Receiver\n"
        f"Workspace: {state.get('workspace_name', 'Disconnected')}  |  Project: {state.get('project_code', 'PRJ-001')}\n"
        f"Active Mode: {mode_str}\n"
        f"------------------------------------------------------------\n"
    )

    if pending:
        key = next(iter(pending.keys()))
        info = pending[key]
        body = (
            f"INCOMING STUDIO UPDATE (LEAD APPROVED):\n"
            f"  Asset: {info['asset_name']}  (v{info['prev_ver']} -> v{info['new_ver']} Ready)\n"
            f"  Note: \"{info.get('note', '')}\"\n\n"
            f"Click YES to [ Pull v{info['new_ver']} Update Now ], or NO to keep waiting."
        )
        res = unreal.EditorDialog.show_message(
            "Pinpoint 3D Receiver — Safe Mode Update Ready",
            header + body,
            unreal.AppMsgType.YES_NO
        )
        if res == unreal.AppReturnType.YES:
            pull_pending_update(key)
        return

    if synced:
        key = list(synced.keys())[-1]
        info = synced[key]
        body = (
            f"LAST SYNCED ASSET:\n"
            f"  Asset: {info['asset_name']}  (Current: v{info['current_ver']} at {info['timestamp']})\n"
            f"  Note: \"{info.get('note', '')}\"\n\n"
            f"Click YES to [ <- 1-Click Rollback to v{info['prev_ver']} ], or NO to close."
        )
        res = unreal.EditorDialog.show_message(
            "Pinpoint 3D Receiver — Studio Sync Status",
            header + body,
            unreal.AppMsgType.YES_NO
        )
        if res == unreal.AppReturnType.YES:
            rollback_previous_version(key)
        return

    unreal.EditorDialog.show_message(
        "Pinpoint 3D Receiver — Studio Sync Status",
        header
        + "Status: Listening for Blender & Cloud Workspace pushes...\n"
        + "Use the 'Pinpoint 3D' top menu to switch modes, pull updates, or rollback.",
        unreal.AppMsgType.OK
    )


def register_pinpoint_menu():
    """Adds a native 'Pinpoint 3D' menu with live checkmarks & dynamic labels."""
    menus = unreal.ToolMenus.get()
    main_menu = menus.find_menu("LevelEditor.MainMenu")
    if not main_menu:
        return

    # Clear old entries so rebuilding updates labels & checkmarks cleanly
    menus.unregister_owner_by_name("Pinpoint3D")

    sub_menu = main_menu.add_sub_menu(
        owner="Pinpoint3D",
        section_name="Window",
        name="Pinpoint3DMenu",
        label="Pinpoint 3D",
        tool_tip="BabsBisi Tech — Pinpoint 3D Spatial Review & Live Sync Receiver",
    )

    state = _load_state()
    is_safe = state.get("safe_mode", True)
    pending = state.get("pending_updates", {})
    synced = state.get("last_synced", {})

    safe_label = f"{'✓ ' if is_safe else '    '}Mode: Safe Mode (Notify & Click to Pull)"
    live_label = f"{'✓ ' if not is_safe else '    '}Mode: Live Auto-Sync (Instant Hot-Reload)"

    if pending:
        info = next(iter(pending.values()))
        pull_label = f"Action: Pull Pending Update ({info['asset_name']} v{info['new_ver']} Ready)"
    else:
        pull_label = "Action: Pull Pending Update (Up to Date)"

    if synced:
        info = list(synced.values())[-1]
        rollback_label = f"Action: <- 1-Click Rollback Previous Version (v{info['prev_ver']})"
    else:
        rollback_label = "Action: <- 1-Click Rollback (No History)"

    entries = [
        ("OpenStatusPanel", "Open Receiver Status / Pull Update", "open_pinpoint_ui_panel()"),
        ("ModeSafe", safe_label, "set_sync_mode(True); Pinpoint3D_UE.register_pinpoint_menu()"),
        ("ModeLive", live_label, "set_sync_mode(False); Pinpoint3D_UE.register_pinpoint_menu()"),
        ("PullNow", pull_label, "pull_pending_update(); Pinpoint3D_UE.register_pinpoint_menu()"),
        ("RollbackNow", rollback_label, "rollback_previous_version(); Pinpoint3D_UE.register_pinpoint_menu()"),
    ]

    for name, label, cmd in entries:
        entry = unreal.ToolMenuEntry(
            name=name,
            type=unreal.MultiBlockType.MENU_ENTRY
        )
        entry.set_label(label)
        entry.set_string_command(
            type=unreal.ToolMenuStringCommandType.PYTHON,
            custom_type="",
            string=f"import Pinpoint3D_UE; Pinpoint3D_UE.{cmd}"
        )
        sub_menu.add_menu_entry("Pinpoint3DActions", entry)

    menus.refresh_all_widgets()


def start_pinpoint_listener():
    global _tick_handle, SAFE_MODE, _local_poll_elapsed, _cloud_poll_elapsed
    _local_poll_elapsed = 0.0
    _cloud_poll_elapsed = 0.0
    state = _load_state()
    SAFE_MODE = state.get("safe_mode", True)

    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
    _tick_handle = unreal.register_slate_post_tick_callback(poll_sync_directory)
    register_pinpoint_menu()
    mode_str = (
        "Safe Mode (Notify & Click to Pull)"
        if SAFE_MODE
        else "Live Auto-Sync (Instant Hot-Reload)"
    )
    unreal.log(f"[Pinpoint 3D] UE 5.5.4 Receiver Active [{mode_str}] — Top Menu 'Pinpoint 3D' Registered")


def stop_pinpoint_listener():
    global _tick_handle
    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
        _tick_handle = None
        unreal.log("[Pinpoint 3D] UE 5.5.4 Receiver Stopped.")


if __name__ == "__main__":
    start_pinpoint_listener()
