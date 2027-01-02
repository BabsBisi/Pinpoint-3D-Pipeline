# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 BabsBisi Tech

bl_info = {
    "name": "Pinpoint 3D — Universal Engine Pipeline",
    "author": "BabsBisi Tech",
    "version": (0, 3, 3),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar (N) > Pinpoint 3D",
    "description": "Automated 5-step asset cleanup, UCX collision generation, and Pinpoint 3D / Unreal Engine sync",
    "category": "Import-Export",
}

import bpy
from mathutils import Vector
import os
import re
import json
import uuid
import hashlib
import platform
import webbrowser
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_BASE_URL = "https://orbit-pin-review.lovable.app"
REVIEW_URL = "https://orbit-pin-review.lovable.app"


def get_device_id():
    raw = f"{platform.node()}-{uuid.getnode()}-{platform.system()}"
    return "dev_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def get_sync_dir():
    sync_dir = os.path.join(os.path.expanduser("~"), "Pinpoint3D_Sync")
    os.makedirs(sync_dir, exist_ok=True)
    return sync_dir


def sanitize_name(raw_name):
    cleaned = re.sub(r'[^A-Za-z0-9_-]', '_', raw_name)
    cleaned = re.sub(r'_+', '_', cleaned).strip('_')
    return cleaned or "Asset"


class PINPOINT_OT_VerifyToken(bpy.types.Operator):
    bl_idname = "pinpoint.verify_token"
    bl_label = "Verify"
    bl_description = "Verify Plugin Token, Project Code, and Device ID with Pinpoint 3D Workspace"

    def execute(self, context):
        scene = context.scene
        token = (scene.pp_plugin_token or "").strip()
        project_code = (scene.pp_project_code or "PRJ-001").strip()

        if not token:
            scene.pp_workspace_status = "Disconnected"
            self.report({'ERROR'}, "Enter a valid Plugin Token first!")
            return {'CANCELLED'}

        url = f"{API_BASE_URL}/api/v1/verify-token"
        payload = json.dumps({
            "token": token,
            "project_code": project_code,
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
                    scene.pp_workspace_status = "Quota Reached (Upgrade)"
                    self.report({'WARNING'}, data.get("message", "Free/Student quota reached. Upgrade on Pinpoint Hub."))
                    return {'CANCELLED'}
                ws = data.get("workspace", "Studio Workspace")
                scene.pp_workspace_status = f"Connected ({ws})"
                self.report({'INFO'}, f"Connected to {ws} [{project_code}]")
        except urllib.error.URLError:
            scene.pp_workspace_status = "Local Beta Workspace"
            self.report({'INFO'}, f"Connected (Local Beta Mode | {project_code})")

        return {'FINISHED'}


class PINPOINT_OT_RunCleanup(bpy.types.Operator):
    bl_idname = "pinpoint.run_cleanup"
    bl_label = "Run 5-Step UE Cleanup"
    bl_description = "Execute automated scale, pivot, naming, collision, and PBR prep on selected mesh"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        obj = context.active_object

        if not obj or obj.type != 'MESH':
            self.report({'ERROR'}, "Select a Mesh object first!")
            return {'CANCELLED'}

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj

        completed_steps = []

        # Step 1: Fix Scale & Rotation Transforms
        if scene.pp_scale_axis:
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
            completed_steps.append("Scale/Axis")

        # Step 2: Snap Pivot to Bottom-Center & Place Cleanly on Floor (0, 0, 0)
        if scene.pp_pivot_origin:
            bbox_corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
            min_x = min(v.x for v in bbox_corners)
            max_x = max(v.x for v in bbox_corners)
            min_y = min(v.y for v in bbox_corners)
            max_y = max(v.y for v in bbox_corners)
            min_z = min(v.z for v in bbox_corners)

            bottom_center = Vector(((min_x + max_x) / 2.0, (min_y + max_y) / 2.0, min_z))
            context.scene.cursor.location = bottom_center
            bpy.ops.object.origin_set(type="ORIGIN_CURSOR", center="MEDIAN")
            obj.location = (0.0, 0.0, 0.0)
            context.scene.cursor.location = (0.0, 0.0, 0.0)
            completed_steps.append("Pivot(0,0,0)")

        # Step 3: Enforce UE Naming Conventions (SM_ / SK_ & M_)
        prefix = scene.pp_prefix
        base_name = obj.name
        for known in ("SM_", "SK_", "UCX_"):
            if base_name.startswith(known):
                base_name = base_name[len(known):]
        clean_base = sanitize_name(base_name)

        if scene.pp_ue_naming:
            obj.name = f"{prefix}{clean_base}"
            if obj.data:
                obj.data.name = obj.name
            for slot in obj.material_slots:
                if slot.material and not slot.material.name.startswith("M_"):
                    slot.material.name = f"M_{sanitize_name(slot.material.name)}"
            completed_steps.append(f"Named({obj.name})")

        # Step 4: Generate Lightweight UCX_ Convex Collision Hull
        if scene.pp_ucx_collision:
            ucx_name = f"UCX_{obj.name}_01"
            old_ucx = bpy.data.objects.get(ucx_name)
            if old_ucx:
                bpy.data.objects.remove(old_ucx, do_unlink=True)

            ucx_obj = obj.copy()
            ucx_obj.data = obj.data.copy()
            ucx_obj.name = ucx_name
            ucx_obj.data.name = ucx_name
            ucx_obj.data.materials.clear()
            context.collection.objects.link(ucx_obj)

            bpy.ops.object.select_all(action='DESELECT')
            ucx_obj.select_set(True)
            context.view_layer.objects.active = ucx_obj

            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.convex_hull()
            bpy.ops.object.mode_set(mode='OBJECT')

            ucx_obj.display_type = 'WIRE'
            ucx_obj.color = (0.0, 1.0, 0.25, 1.0)
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.spaces[0].shading.wireframe_color_type = 'OBJECT'

            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            context.view_layer.objects.active = obj
            completed_steps.append(f"Collision({ucx_name})")

        # Step 5: Pack External Textures for Clean Export
        if scene.pp_pbr_pack:
            try:
                bpy.ops.file.pack_all()
                completed_steps.append("PBR Packed")
            except Exception:
                completed_steps.append("PBR Ready")

        summary = " | ".join(completed_steps) if completed_steps else "No steps selected"
        self.report({'INFO'}, f"Pinpoint 3D Prep Complete: {summary}")
        return {'FINISHED'}


class PINPOINT_OT_SyncUE(bpy.types.Operator):
    bl_idname = "pinpoint.sync_ue"
    bl_label = "Direct Sync to Unreal Engine"
    bl_description = "Export UE-ready .FBX + UCX collision and write sync manifest for Unreal Receiver"

    def execute(self, context):
        scene = context.scene
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'ERROR'}, "Select a Mesh object to sync to Unreal Engine!")
            return {'CANCELLED'}

        project_code = (scene.pp_project_code or "PRJ-001").strip()
        safe_project = sanitize_name(project_code)
        user_note = (scene.pp_sync_note or "").strip() or f"Direct Blender sync ({project_code})"
        sync_dir = get_sync_dir()
        token = (scene.pp_plugin_token or "").strip()
        if token:
            url = f"{API_BASE_URL}/api/v1/verify-token"
            payload = json.dumps({
                "token": token,
                "project_code": project_code,
                "device_id": get_device_id(),
                "action": "sync"
            }).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("quota_exceeded"):
                        scene.pp_workspace_status = "Quota Reached (Upgrade)"
                        self.report({'WARNING'}, data.get("message", "Free/Student monthly quota (30 syncs) reached. Upgrade on Pinpoint Hub."))
                        return {'CANCELLED'}
            except urllib.error.URLError:
                pass

        fbx_path = os.path.join(sync_dir, f"{safe_project}_{obj.name}.fbx")
        manifest_path = os.path.join(sync_dir, f"{safe_project}_{obj.name}_manifest.json")

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        ucx_obj = bpy.data.objects.get(f"UCX_{obj.name}_01")
        if ucx_obj:
            ucx_obj.select_set(True)

        bpy.ops.export_scene.fbx(
            filepath=fbx_path,
            use_selection=True,
            global_scale=100.0,
            apply_scale_options="FBX_SCALE_NONE",
            path_mode="COPY",
            embed_textures=True,
            axis_forward="-Y",
            axis_up="Z",
            mesh_smooth_type="FACE",
            use_mesh_modifiers=True,
            add_leaf_bones=False,
        )

        manifest = {
            "project_id": project_code,
            "project_code": project_code,
            "asset_name": obj.name,
            "fbx_path": fbx_path,
            "has_ucx_collision": bool(ucx_obj),
            "note": user_note,
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": "READY_FOR_UE_INGEST",
        }
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        self.report({'INFO'}, f"Synced [{project_code}] {obj.name}.fbx + Manifest")
        return {'FINISHED'}


class PINPOINT_OT_PushHub(bpy.types.Operator):
    bl_idname = "pinpoint.push_hub"
    bl_label = "Push to Pinpoint 3D Review Hub"
    bl_description = "Export .GLB, copy path, open sync folder, and launch Pinpoint 3D web review hub"

    def execute(self, context):
        scene = context.scene
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'ERROR'}, "Select a Mesh object to export for Pinpoint 3D Review!")
            return {'CANCELLED'}

        project_code = (scene.pp_project_code or "PRJ-001").strip()
        safe_project = sanitize_name(project_code)
        sync_dir = get_sync_dir()
        glb_path = os.path.join(sync_dir, f"{safe_project}_{obj.name}.glb")

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)

        bpy.ops.export_scene.gltf(
            filepath=glb_path,
            export_format='GLB',
            use_selection=True,
            export_apply=True,
        )

        # Copy .glb path to clipboard & open sync folder so browser upload takes 1 second
        context.window_manager.clipboard = glb_path
        try:
            if platform.system() == "Windows":
                os.startfile(sync_dir)
            elif platform.system() == "Darwin":
                import subprocess
                subprocess.Popen(["open", sync_dir])
            else:
                import subprocess
                subprocess.Popen(["xdg-open", sync_dir])
        except Exception:
            pass

        webbrowser.open(REVIEW_URL)
        self.report({'INFO'}, f"Exported {obj.name}.glb (Path copied — drop into Pinpoint 3D Hub)")
        return {'FINISHED'}


class PINPOINT_PT_MainPanel(bpy.types.Panel):
    bl_label = "Pinpoint 3D — Engine Pipeline"
    bl_idname = "PINPOINT_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Pinpoint 3D'

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        banner = layout.box()
        banner.label(text="BabsBisi Tech · Pinpoint 3D", icon='WORLD')

        auth_box = layout.box()
        auth_box.label(text="0. Workspace & Project Link", icon='KEYTYPE_KEYFRAME_VEC')
        auth_box.prop(scene, "pp_plugin_token", text="Token")
        row_code = auth_box.row(align=True)
        row_code.prop(scene, "pp_project_code", text="Project")
        row_code.operator("pinpoint.verify_token", text="Verify")
        auth_box.label(text=f"Status: {scene.pp_workspace_status}")

        box = layout.box()
        box.label(text="1. Asset Prefix & Naming", icon='OUTLINER_OB_MESH')
        box.prop(scene, "pp_prefix", text="Prefix")

        steps = layout.box()
        steps.label(text="2. Automated 5-Step Prep", icon='MODIFIER')
        steps.prop(scene, "pp_scale_axis", text="Fix Scale & Axis (UE Standard)")
        steps.prop(scene, "pp_pivot_origin", text="Snap Pivot to World Origin")
        steps.prop(scene, "pp_ue_naming", text="Enforce UE Naming (SM_/SK_)")
        steps.prop(scene, "pp_ucx_collision", text="Generate UCX_ Collision Hull")
        steps.prop(scene, "pp_pbr_pack", text="Pack PBR Textures")

        row = steps.row()
        row.scale_y = 1.3
        row.operator("pinpoint.run_cleanup", icon='CHECKMARK')

        actions = layout.box()
        actions.label(text="3. One-Click Pipeline Sync", icon='EXPORT')
        actions.prop(scene, "pp_sync_note", text="Note")
        col = actions.column(align=True)
        col.scale_y = 1.4
        col.operator("pinpoint.sync_ue", text="Direct Sync to Unreal (.FBX)", icon='LINKED')
        col.operator("pinpoint.push_hub", text="Push to Pinpoint 3D (.GLB)", icon='URL')


classes = (
    PINPOINT_OT_VerifyToken,
    PINPOINT_OT_RunCleanup,
    PINPOINT_OT_SyncUE,
    PINPOINT_OT_PushHub,
    PINPOINT_PT_MainPanel,
)

SCENE_PROPS = (
    "pp_plugin_token",
    "pp_project_code",
    "pp_sync_note",
    "pp_workspace_status",
    "pp_prefix",
    "pp_scale_axis",
    "pp_pivot_origin",
    "pp_ue_naming",
    "pp_ucx_collision",
    "pp_pbr_pack",
)


def register():
    bpy.types.Scene.pp_plugin_token = bpy.props.StringProperty(
        name="Plugin Token",
        description="Paste your Pinpoint 3D Workspace Plugin Token",
        default="",
        subtype='PASSWORD'
    )
    bpy.types.Scene.pp_project_code = bpy.props.StringProperty(
        name="Project Code",
        description="Unique Project Code (e.g., PRJ-A102) to isolate assets across projects",
        default="PRJ-001"
    )
    bpy.types.Scene.pp_sync_note = bpy.props.StringProperty(
        name="Sync Note",
        description="Optional note shown in Unreal Engine Safe Mode (e.g., Fixed roughness)",
        default=""
    )
    bpy.types.Scene.pp_workspace_status = bpy.props.StringProperty(
        name="Workspace Status",
        default="Local Beta Mode"
    )
    bpy.types.Scene.pp_prefix = bpy.props.EnumProperty(
        name="Prefix",
        items=[
            ('SM_', "SM_ (Static Mesh)", ""),
            ('SK_', "SK_ (Skeletal Mesh)", ""),
        ],
        default='SM_'
    )
    bpy.types.Scene.pp_scale_axis = bpy.props.BoolProperty(default=True)
    bpy.types.Scene.pp_pivot_origin = bpy.props.BoolProperty(default=True)
    bpy.types.Scene.pp_ue_naming = bpy.props.BoolProperty(default=True)
    bpy.types.Scene.pp_ucx_collision = bpy.props.BoolProperty(default=True)
    bpy.types.Scene.pp_pbr_pack = bpy.props.BoolProperty(default=True)

    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    for prop in SCENE_PROPS:
        if hasattr(bpy.types.Scene, prop):
            delattr(bpy.types.Scene, prop)


if __name__ == "__main__":
    register()
