# Pinpoint 3D — Universal Engine Pipeline

© 2026 BabsBisi Tech · Proprietary & Source-Available · All Rights Reserved

Automated DCC-to-Unreal Engine 5 asset preparation, collision generation, and live viewport hot-reload pipeline connecting **Blender**, **Autodesk Maya**, **Unreal Engine 5**, and **Pinpoint 3D Review Hub** (`orbit-pin-review.lovable.app`).

---

## Download & Installation (Blender Add-on v0.3.2)

1. Go to the **Releases** section on the right side of this repository and download **`Pinpoint3D_addon.py`** from the latest release (**v0.3.2**).
2. Open **Blender** and go to **Edit → Preferences → Add-ons**.
3. Click **Install...** (or **Install from Disk...** in Blender 4.2+), select **`Pinpoint3D_addon.py`**, and enable the checkbox next to **Pinpoint 3D**.
4. Open the 3D Viewport sidebar (`N` key) to access the **Pinpoint 3D** panel and connect your Review Hub token.

---

## Repository Structure

* **`/blender/Pinpoint3D_addon.py`** — **v0.3.2** Blender Add-on featuring 5-step scale/pivot/naming cleanup, bright-green `UCX_` convex collision generation, `.FBX` + manifest export, `.GLB` web hub push, and device-ID token verification.
* **`/unreal/pinpoint3d_ue_receiver.py`** — **v0.1** Unreal Engine 5 Python Receiver & Hot-Reload Listener for automated asset import and viewport updates.
* **`/spec`** — Pinpoint 3D Spatial Review Pin & DCC Sync Manifest JSON Schemas.

---

## License

Proprietary & Source-Available — free to download, inspect, and install for use with Pinpoint 3D. Redistribution, rebranding, or commercial resale is prohibited. See the `LICENSE` file for full terms.
