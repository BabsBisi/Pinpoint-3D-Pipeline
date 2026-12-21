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
from datetime import datetime, timezone

SYNC_DIR = os.path.join(os.path.expanduser("~"), "Pinpoint3D_Sync")
CACHE_DIR = os.path.join(unreal.Paths.project_saved_dir(), "PinpointCache")
STATE_FILE = os.path.join(CACHE_DIR, "pinpoint_ue_state.json")
CONTENT_DEST_PATH = "/Game/Pinpoint3D"
API_BASE_URL = "https://orbit-pin-review.lovable.app"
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

# Default to State A (Safe Mode) for studio workspaces; switch via set_sync_mode()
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


def get_ui_state():
    """Returns current state dict so Slate C++ UI / Editor Utility Widget can render live status."""
    return _load_state()


def set_project_code(project_code: str):
    """Sets active Project Code (e.g., PRJ-001) to isolate cloud workspace updates."""
    state = _load_state()
    clean_code = (project_code or "PRJ-001").strip() or "PRJ-001"
    state["project_code"] = clean_code
    _save_state(state)
    unreal.log(f"[Pinpoint 3D] Active Project Code -> {clean_code}")
    return clean_code


def verify_plugin_token(token: str, project_code: str = ""):
    """Calls POST /api/v1/verify-token and checks Free/Student monthly quota (30 syncs)."""
    state = _load_state()
    clean_token = (token or "").strip()
    clean_code = (project_code or state.get("project_code") or "PRJ-001").strip()
    state["token"] = clean_token
    state["project_code"] = clean_code

    if not clean_token:
        state["workspace_name"] = "Disconnected"
        _save_state(state)
        return {"ok": False, "message": "Enter a valid Plugin Token."}

    url = f"{API_BASE_URL}/api/v1/verify-token"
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
                msg = "Free/Student monthly quota (30 syncs) reached. Upgrade on Pinpoint Hub."
                unreal.log_warning(f"[Pinpoint 3D] {msg}")
                return {"ok": False, "quota_exceeded": True, "message": msg}
            workspace = data.get("workspace", "Studio Workspace")
            state["workspace_name"] = workspace
            _save_state(state)
            return {"ok": True, "message": f"Connected ({workspace} | {clean_code})"}
    except urllib.error.URLError:
        # Local beta fallback when working offline or before SaaS endpoint is live
        state["workspace_name"] = "Local Beta Workspace"
        _save_state(state)
        return {"ok": True, "message": f"Connected (Local Beta Workspace | {clean_code})"}


def set_sync_mode(safe_mode: bool):
    """Switches between State A: Safe Mode (True) and State B: Live Auto-Sync (False)."""
    global SAFE_MODE
    SAFE_MODE = bool(safe_mode)
    state = _load_state()
    state["safe_mode"] = SAFE_MODE
    _save_state(state)
    mode_label = "State A: Safe Mode (Notify & Click to Pull)" if SAFE_MODE else "State B: Live Auto-Sync (Instant Hot-Reload)"
    unreal.log(f"[Pinpoint 3D] Sync Mode -> {mode_label}")
    return SAFE_MODE


def _get_disk_uasset_path(asset_name: str) -> str:
    rel_subpath = CONTENT_DEST_PATH.replace("/Game/", "")
    return os.path.join(unreal.SystemLibrary.get_project_content_directory(), rel_subpath, f"{asset_name}.uasset")


def snapshot_uasset_before_overwrite(asset_name: str, prev_version: int) -> str:
    """Snapshots existing .uasset to Saved/PinpointCache/[Asset]/v[prev]/ before hot-reloading."""
    asset_full_path = f"{CONTENT_DEST_PATH}/{asset_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(asset_full_path):
        unreal.EditorAssetLibrary.save_asset(asset_full_path, only_if_is_dirty=False)

    disk_uasset = _get_disk_uasset_path(asset_name)
    if not os.path.exists(disk_uasset):
        return ""

    version_cache_dir = os.path.join(CACHE_DIR, asset_name, f"v{prev_version}")
    os.makedirs(version_cache_dir, exist_ok=True)
    cached_uasset = os.path.join(version_cache_dir, f"{asset_name}.uasset")
    shutil.copy2(disk_uasset, cached_uasset)
    unreal.log(f"[Pinpoint 3D] Cached .uasset snapshot -> {cached_uasset}")
    return cached_uasset


def import_or_hot_reload_fbx(asset_name: str, fbx_path: str, has_ucx: bool = True, note: str = "") -> bool:
    """Snapshots current .uasset, imports/hot-reloads 3D asset + UCX_ collision, and refreshes viewport."""
    state = _load_state()
    prev_ver = state["version_counters"].get(asset_name, 1)
    new_ver = prev_ver + 1 if unreal.EditorAssetLibrary.does_asset_exist(f"{CONTENT_DEST_PATH}/{asset_name}") else 1

    cached_uasset = ""
    if new_ver > 1:
        cached_uasset = snapshot_uasset_before_overwrite(asset_name, prev_ver)

    task = unreal.AssetImportTask()
    task.filename = fbx_path
    task.destination_path = CONTENT_DEST_PATH
    task.destination_name = asset_name
    task.replace_existing = True
    task.automated = True
    task.save = True

    options = unreal.FbxImportUI()
    options.import_mesh = True
    options.import_textures = True
    options.import_materials = True
    options.automated_import_should_detect_type = True

    # Static Mesh + UCX_ collision ingestion
    options.static_mesh_import_data.import_uniform_scale = 1.0
    options.static_mesh_import_data.combine_meshes = False
    options.static_mesh_import_data.auto_generate_collision = not has_ucx
    options.static_mesh_import_data.one_convex_hull_per_ucx = True

    task.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

    asset_full_path = f"{CONTENT_DEST_PATH}/{asset_name}"
    if unreal.EditorAssetLibrary.does_asset_exist(asset_full_path):
        unreal.EditorAssetLibrary.save_asset(asset_full_path, only_if_is_dirty=False)

        # Auto-spawn into active level if not already placed
        actors = unreal.EditorLevelLibrary.get_all_level_actors()
        already_in_level = any(a.get_actor_label() == asset_name for a in actors)
        if not already_in_level:
            mesh_obj = unreal.EditorAssetLibrary.load_asset(asset_full_path)
            spawned = unreal.EditorLevelLibrary.spawn_actor_from_object(
                mesh_obj, unreal.Vector(0.0, 0.0, 100.0)
            )
            if spawned:
                spawned.set_actor_label(asset_name)

        unreal.EditorLevelLibrary.editor_invalidate_viewports()

        now_str = datetime.now().strftime("%H:%M")
        state["version_counters"][asset_name] = new_ver
        state["last_synced"][asset_name] = {
            "prev_ver": prev_ver,
            "current_ver": new_ver,
            "timestamp": now_str,
            "note": note
        }
        if cached_uasset:
            history = state["rollback_history"].setdefault(asset_name, [])
            history.append({
                "prev_ver": prev_ver,
                "new_ver": new_ver,
                "cached_uasset": cached_uasset,
                "timestamp": now_str
            })
            state["rollback_history"][asset_name] = history[-15:]

        state["pending_updates"].pop(asset_name, None)
        _save_state(state)

        unreal.log(f"[Pinpoint 3D] Auto-Updated {asset_name} to v{new_ver} at {now_str} (UCX: {has_ucx})")
        return True

    unreal.log_warning(f"[Pinpoint 3D] Import finished but asset not found at {asset_full_path}")
    return False


def pull_pending_update(asset_name: str = "") -> bool:
    """State A Action: Pulls the queued update when user clicks [ Pull v(X) Update Now ]."""
    state = _load_state()
    pending = state.get("pending_updates", {})
    if not pending:
        unreal.log_warning("[Pinpoint 3D] No pending Safe Mode updates in queue.")
        return False

    target_name = asset_name if asset_name in pending else next(iter(pending.keys()))
    item = pending[target_name]

    success = import_or_hot_reload_fbx(
        target_name,
        item["fbx_path"],
        has_ucx=item.get("has_ucx_collision", True),
        note=item.get("note", "")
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


def rollback_previous_version(asset_name: str = "") -> bool:
    """1-Click Rollback: Restores cached .uasset from Saved/PinpointCache/, reloads package in RAM, and refreshes viewport."""
    state = _load_state()
    all_history = state.get("rollback_history", {})

    if not asset_name:
        synced = state.get("last_synced", {})
        if not synced:
            unreal.log_warning("[Pinpoint 3D Rollback] No synced assets found.")
            return False
        asset_name = list(synced.keys())[-1]

    history = all_history.get(asset_name, [])
    if not history:
        unreal.log_warning(f"[Pinpoint 3D Rollback] No cached .uasset snapshot found for {asset_name}")
        return False

    last_entry = history.pop()
    cached_uasset = last_entry["cached_uasset"]
    prev_ver = last_entry["prev_ver"]
    disk_uasset = _get_disk_uasset_path(asset_name)
    asset_full_path = f"{CONTENT_DEST_PATH}/{asset_name}"

    if not os.path.exists(cached_uasset):
        unreal.log_error(f"[Pinpoint 3D Rollback] Cached snapshot missing on disk: {cached_uasset}")
        return False

    shutil.copy2(cached_uasset, disk_uasset)
    pkg = unreal.load_package(None, asset_full_path, unreal.LOAD_None)
    if pkg:
        pkg.set_dirty_flag(False)
        unreal.EditorLoadingAndSavingUtils.reload_packages([pkg])
    unreal.EditorLevelLibrary.editor_invalidate_viewports()

    state["version_counters"][asset_name] = prev_ver
    state["rollback_history"][asset_name] = history
    _save_state(state)

    unreal.log(f"[Pinpoint 3D] 1-Click Rollback Complete: Restored {asset_name} to v{prev_ver}")
    return True


def _cloud_poll_worker(token: str, project_code: str):
    global _cloud_poll_in_flight
    try:
        query = urllib.parse.urlencode({"project_code": project_code, "target_engine": "unreal"})
        url = f"{API_BASE_URL}/api/v1/workspace-updates?{query}"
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
                note = item.get("note") or "Cloud workspace update"
                dedupe_key = f"{project_code}:{raw_asset}:v{cloud_ver}:{item.get('updated_at', '')}"

                if not raw_asset or not download_url:
                    continue
                if _processed_cloud_versions.get(raw_asset) == dedupe_key:
                    continue

                safe_code = sanitize_name(project_code)
                safe_asset = sanitize_name(raw_asset)
                local_file = os.path.join(SYNC_DIR, f"{safe_code}_{safe_asset}_cloud.{file_ext}")
                manifest_file = os.path.join(SYNC_DIR, f"{safe_code}_{safe_asset}_cloud_manifest.json")

                urllib.request.urlretrieve(download_url, local_file)

                # Write local manifest so main Slate thread ingests safely without thread conflicts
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


                _processed_cloud_versions[raw_asset] = dedupe_key
    except Exception:
        pass
    finally:
        _cloud_poll_in_flight = False


def poll_cloud_workspace_updates():
    """Spawns a non-blocking background thread to check GET /api/v1/workspace-updates."""
    global _cloud_poll_in_flight
    if _cloud_poll_in_flight:
        return

    state = _load_state()
    token = (state.get("token") or "").strip()
    project_code = (state.get("project_code") or "PRJ-001").strip()
    if not token:
        return

    _cloud_poll_in_flight = True
    t = threading.Thread(target=_cloud_poll_worker, args=(token, project_code), daemon=True)
    t.start()


def poll_sync_directory(delta_seconds):
    """Throttled main-thread editor tick listener watching ~/Pinpoint3D_Sync and triggering background cloud polls."""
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
            dedupe_id = f"{proj_code}:{asset_name}"

            if status != "READY_FOR_UE_INGEST":
                continue
            if _processed_timestamps.get(dedupe_id) == timestamp:
                continue
            if not fbx_path or not os.path.exists(fbx_path):
                continue

            _processed_timestamps[dedupe_id] = timestamp
            state = _load_state()
            current_mode_safe = state.get("safe_mode", SAFE_MODE)
            prev_ver = state["version_counters"].get(asset_name, 1)
            next_ver = prev_ver + 1 if unreal.EditorAssetLibrary.does_asset_exist(f"{CONTENT_DEST_PATH}/{asset_name}") else 1

            if current_mode_safe:
                state["pending_updates"][asset_name] = {
                    "asset_name": asset_name,
                    "fbx_path": fbx_path,
                    "manifest_path": manifest_path,
                    "has_ucx_collision": has_ucx,
                    "prev_ver": prev_ver,
                    "new_ver": next_ver,
                    "note": note,
                    "received_at": datetime.now().strftime("%H:%M")
                }
                _save_state(state)
                unreal.log(
                    f"[Pinpoint 3D] Safe Mode Ready: {asset_name} v{next_ver} is ready "
                    f"(v{prev_ver} -> v{next_ver} | Note: '{note}'). Run pull_pending_update('{asset_name}') to apply."
                )
            else:
                success = import_or_hot_reload_fbx(asset_name, fbx_path, has_ucx=has_ucx, note=note)
                if success:
                    data["status"] = "INGESTED_IN_UE"
                    with open(manifest_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)



    except Exception as e:
        unreal.log_error(f"[Pinpoint 3D] Sync listener error: {e}")


def start_pinpoint_listener():
    global _tick_handle, SAFE_MODE, _local_poll_elapsed, _cloud_poll_elapsed
    _local_poll_elapsed = 0.0
    _cloud_poll_elapsed = 0.0
    state = _load_state()
    SAFE_MODE = state.get("safe_mode", True)

    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
    _tick_handle = unreal.register_slate_post_tick_callback(poll_sync_directory)
    mode_str = "Safe Mode (Notify & Click to Pull)" if SAFE_MODE else "Live Auto-Sync (Instant Hot-Reload)"
    unreal.log(f"[Pinpoint 3D] UE5 Receiver Active [{mode_str}] — Watching {SYNC_DIR} + Cloud Workspace")


def stop_pinpoint_listener():
    global _tick_handle
    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
        _tick_handle = None
        unreal.log("[Pinpoint 3D] UE5 Receiver Stopped.")


def get_status_banner() -> str:
    state = _load_state()
    pending = state.get("pending_updates", {})
    if pending:
        asset = next(iter(pending.keys()))
        info = pending[asset]
        return f"INCOMING: {asset} (v{info['prev_ver']} -> v{info['new_ver']} Ready)\nNote: \"{info.get('note', '')}\""
    synced = state.get("last_synced", {})
    if synced:
        asset = list(synced.keys())[-1]
        info = synced[asset]
        mode = "Safe Mode" if state.get("safe_mode", True) else "Auto-Updated"
        return f"{mode}: {asset} (v{info['current_ver']}) at {info['timestamp']}\nNote: \"{info.get('note', '')}\""
    return "Status: Ready (Safe Mode)" if state.get("safe_mode", True) else "Status: Listening (Live Auto-Sync)"


if __name__ == "__main__":
    start_pinpoint_listener()


