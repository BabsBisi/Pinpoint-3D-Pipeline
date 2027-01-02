# Pinpoint 3D — Universal DCC-to-Engine Pipeline & Spatial Review Spec

© 2026 BabsBisi Tech · Open-Source under the Apache License 2.0

Universal 3D asset preparation, automated collision/pivot normalization, live viewport hot-reload, and open spatial review specification connecting **any 3D creation tool** (**Blender, Autodesk Maya, 3ds Max, Cinema 4D, ZBrush**) to **any real-time engine** (**Unreal Engine 5, Unity, Godot**) and **Pinpoint 3D Review Hub** ([orbit-pin-review.lovable.app](https://lovable.app)).

---

## Download & Installation (Pinpoint 3D for Blender v0.3.3)

1. Go to the **Releases** section on the right side of this repository and download **`Pinpoint3D_addon.py`** from the latest release (**v0.3.3**).
2. Open **Blender** and go to **Edit → Preferences → Add-ons**.
3. Click **Install...** (or **Install from Disk...** in Blender 3.6+), select **`Pinpoint3D_addon.py`**, and enable the checkbox next to **Pinpoint 3D**.
4. Open the 3D Viewport sidebar (`N` key) to access the **Pinpoint 3D** panel and connect your Review Hub token.

## Download & Installation (Unreal Engine Receiver v0.2.0)

1. Open the **Releases** panel on the right and download **Pinpoint3D_UE.zip**.
2. Unzip the archive to extract the `Pinpoint3D_UE` folder.
3. Place `Pinpoint3D_UE` inside your engine's global `Plugins/Marketplace/` directory or a specific project's `Plugins/` folder.
4. Launch Unreal Engine — the **Pinpoint 3D** menu loads automatically in the top bar.

---

## Repository Structure

* **`/blender/Pinpoint3D_addon.py`** — **v0.3.3** Blender Add-on featuring 5-step scale/pivot/naming cleanup, convex collision hull generation (`UCX_` / engine-ready), `.FBX` + manifest export, `.GLB` web hub push, and device-ID token verification.
* **`/unreal/Pinpoint3D_UE.py`** — **v0.2.0** Unreal Engine 5 Python Receiver & Safe-Mode Hot-Reload Listener (with **Unity C#** and **Godot GDScript** receivers next on the roadmap based on users request via request studio beta acess).
* **`/spec`** — Engine-agnostic JSON Schemas for surface-locked 3D spatial review pins and cross-DCC sync manifests.

---

## Roadmap

- **Live Now:** Browser spatial review hub, Blender add-on (`v0.3.3`), and Unreal Engine hot-reload & 1-click rollback plugin (v0.2.0) (`Pinpoint3D_UE.zip`).
- **On Demand:** Unity (`Pinpoint3D_UN`), Godot (`Pinpoint3D_GD`), and Maya/3ds Max bridges via Studio Beta requests.

---

## License & Cloud Terms

* **Open-Source Plugins & Spec:** All DCC plugins, engine receiver bridges, and JSON specifications in this repository are licensed under the **Apache License 2.0** — see the [LICENSE](./LICENSE) and [NOTICE](./NOTICE) files for details.
* **Pinpoint 3D Review Hub (Hosted Service):** The web workspace, authentication/device-ID token verification, billing, and cloud review backend at [orbit-pin-review.lovable.app](https://lovable.app) are proprietary to **BabsBisi Tech** and governed by our Terms of Service and Privacy Policy.
* **Trademarks:** "BabsBisi Tech", "Pinpoint 3D", and associated logos are trademarks of BabsBisi Tech and are not granted under the Apache License 2.0.
