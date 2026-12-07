import unreal
import os
import json
import shutil
from datetime import datetime

SYNC_DIR = os.path.join(os.path.expanduser("~"), "Pinpoint3D_Sync")
BACKUP_DIR = os.path.join(unreal.Paths.project_saved_dir(), "PinpointBackup")
CONTENT_DEST_PATH = "/Game/Pinpoint3D"

os.makedirs(SYNC_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

_processed_timestamps = {}
_tick_handle = None
SAFE_MODE = False  # False = Auto Hot-Reload; True = Notify & Pull manually


def backup_existing_asset(asset_name, fbx_path):
    """Caches previous version before hot-reloading so 1-Click Rollback is always safe."""
    asset_backup_dir = os.path.join(BACKUP_DIR, asset_name)
    os.makedirs(asset_backup_dir, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_file = os.path.join(asset_backup_dir, f"{asset_name}_{stamp}.fbx")
    if os.path.exists(fbx_path):
        shutil.copy2(fbx_path, backup_file)
        unreal.log(f"[Pinpoint 3D] Cached rollback backup: {backup_file}")


def import_or_hot_reload_fbx(asset_name, fbx_path, has_ucx=True):
    """Imports or live hot-reloads FBX + UCX_ collision mesh into /Game/Pinpoint3D."""
    backup_existing_asset(asset_name, fbx_path)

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

    # Configure Static Mesh + UCX_ collision ingestion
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
            spawned = unreal.EditorLevelLibrary.spawn_actor_from_object(mesh_obj, unreal.Vector(0.0, 0.0, 100.0))
            if spawned:
                spawned.set_actor_label(asset_name)

        unreal.log(f"[Pinpoint 3D] Hot-Reload Complete: {asset_full_path} (UCX Collision: {has_ucx})")
        return True
    else:
        unreal.log_warning(f"[Pinpoint 3D] Import finished but asset not found at {asset_full_path}")
        return False


def rollback_previous_version(asset_name):
    """Restores the most recent cached backup version for an asset."""
    asset_backup_dir = os.path.join(BACKUP_DIR, asset_name)
    if not os.path.exists(asset_backup_dir):
        unreal.log_warning(f"[Pinpoint 3D] No rollback backup found for {asset_name}")
        return False

    backups = sorted(
        [os.path.join(asset_backup_dir, f) for f in os.listdir(asset_backup_dir) if f.endswith(".fbx")]
    )
    if len(backups) < 2:
        unreal.log_warning(f"[Pinpoint 3D] Need at least 2 versions cached to roll back {asset_name}")
        return False

    previous_fbx = backups[-2]
    unreal.log(f"[Pinpoint 3D] Rolling back {asset_name} to {previous_fbx}...")
    return import_or_hot_reload_fbx(asset_name, previous_fbx, has_ucx=True)


def poll_sync_directory(delta_seconds):
    """Background editor tick listener watching ~/Pinpoint3D_Sync for new manifests."""
    try:
        for filename in os.listdir(SYNC_DIR):
            if not filename.endswith("_manifest.json"):
                continue

            manifest_path = os.path.join(SYNC_DIR, filename)
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            asset_name = data.get("asset_name")
            fbx_path = data.get("fbx_path")
            timestamp = data.get("timestamp")
            status = data.get("status")
            has_ucx = data.get("has_ucx_collision", True)

            if status != "READY_FOR_UE_INGEST":
                continue
            if _processed_timestamps.get(asset_name) == timestamp:
                continue
            if not fbx_path or not os.path.exists(fbx_path):
                continue

            _processed_timestamps[asset_name] = timestamp

            if SAFE_MODE:
                unreal.log(
                    f"[Pinpoint 3D Safe Mode] Update ready for {asset_name}. "
                    f"Run import_or_hot_reload_fbx('{asset_name}', r'{fbx_path}', {has_ucx}) to pull."
                )
            else:
                success = import_or_hot_reload_fbx(asset_name, fbx_path, has_ucx)
                if success:
                    data["status"] = "INGESTED_IN_UE"
                    with open(manifest_path, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)

    except Exception as e:
        unreal.log_error(f"[Pinpoint 3D] Sync listener error: {e}")


def start_pinpoint_listener():
    global _tick_handle
    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
    _tick_handle = unreal.register_slate_post_tick_callback(poll_sync_directory)
    unreal.log(f"[Pinpoint 3D] UE5 Receiver & Hot-Reload Active — Watching {SYNC_DIR}")


def stop_pinpoint_listener():
    global _tick_handle
    if _tick_handle is not None:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
        _tick_handle = None
        unreal.log("[Pinpoint 3D] UE5 Receiver Stopped.")


if __name__ == "__main__":
    start_pinpoint_listener()
