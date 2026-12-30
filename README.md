# Pinpoint 3D — Universal DCC-to-Engine Pipeline & Spatial Review Spec

© 2026 BabsBisi Tech · Open-Source under the Apache License 2.0

Universal 3D asset preparation, automated collision/pivot normalization, live viewport hot-reload, and open spatial review specification connecting **any 3D creation tool** (**Blender, Autodesk Maya, 3ds Max, Cinema 4D, ZBrush**) to **any real-time engine** (**Unreal Engine 5, Unity, Godot**) and **Pinpoint 3D Review Hub** ([orbit-pin-review.lovable.app](https://lovable.app)).

---

## Download & Installation (Pinpoint 3D for Blender v0.3.3)

1. Go to the **Releases** section on the right side of this repository and download **`Pinpoint3D_addon.py`** from the latest release (**v0.3.3**).
2. Open **Blender** and go to **Edit → Preferences → Add-ons**.
3. Click **Install...** (or **Install from Disk...** in Blender 3.6+), select **`Pinpoint3D_addon.py`**, and enable the checkbox next to **Pinpoint 3D**.
4. Open the 3D Viewport sidebar (`N` key) to access the **Pinpoint 3D** panel and connect your Review Hub token.

## Download & Installation (Unreal Engine 5 Receiver v0.1)

1. Go to the **Releases** section on the right side of this repository and download **Pinpoint3D_ue5.zip**.
2. Extract **Pinpoint3D_ue5.zip** so you have the `Pinpoint3D_UE5` folder.
3. Copy the `Pinpoint3D_ue5` folder into **either**:

   - **All Projects (Global):** `C:\Program Files\Epic Games\ue_5.X\Engine\Plugins\Marketplace\` (Windows) or `/Users/Shared/Epic Games/ue_5.X/Engine/Plugins/Marketplace/` (macOS)
   - **Single Project:** `YourUnrealProject/Plugins/`

4. Restart Unreal Engine — the **Pinpoint 3D** menu will appear automatically in the top menu bar next to **Help**.


---

## Repository Structure

* **`/blender/Pinpoint3D_addon.py`** — **v0.3.3** Blender Add-on featuring 5-step scale/pivot/naming cleanup, convex collision hull generation (`UCX_` / engine-ready), `.FBX` + manifest export, `.GLB` web hub push, and device-ID token verification.
* **`/unreal/Pinpoint3D_ue5.py`** — **v0.1** Unreal Engine 5 Python Receiver & Safe-Mode Hot-Reload Listener (with **Unity C#** and **Godot GDScript** receivers next on the roadmap based on users request via request studio acces beta).
* **`/spec`** — Engine-agnostic JSON Schemas for surface-locked 3D spatial review pins and cross-DCC sync manifests.

---

## Roadmap

* **Live Now:** Zero-login browser 3D spatial review hub + Blender `v0.3.3` 1-click asset prep & `.GLB`/`.FBX` export
* **In Final Testing:** Unreal Engine 5 live viewport hot-reload & 1-click rollback receiver
* **Released On Demand:** Unity (C# Editor Window) & Godot (GDScript/C# EditorPlugin) receivers + Autodesk Maya, 3ds Max exporters & built-in AI Integrations based on user demands via request studio beta access at orbit-pin-review.lovable.app

---

## License & Cloud Terms

* **Open-Source Plugins & Spec:** All DCC plugins, engine receiver bridges, and JSON specifications in this repository are licensed under the **Apache License 2.0** — see the [LICENSE](./LICENSE) and [NOTICE](./NOTICE) files for details.
* **Pinpoint 3D Review Hub (Hosted Service):** The web workspace, authentication/device-ID token verification, billing, and cloud review backend at [orbit-pin-review.lovable.app](https://lovable.app) are proprietary to **BabsBisi Tech** and governed by our Terms of Service and Privacy Policy.
* **Trademarks:** "BabsBisi Tech", "Pinpoint 3D", and associated logos are trademarks of BabsBisi Tech and are not granted under the Apache License 2.0.
