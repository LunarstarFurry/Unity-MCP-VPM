# MCP for Unity — VPM Module

Wraps [`CoplayDev/unity-mcp` (`MCPForUnity`)](https://github.com/CoplayDev/unity-mcp.git?path=/MCPForUnity#main) as a VRChat Package Manager (VPM) module compatible with **ALCOM** and **VRChat Creator Companion (VCC)**.

## VPM Repository URL

- **Repository Listing (`index.json`)**: `https://lunarstarfurry.github.io/Unity-MCP-VPM/index.json`
- **Landing Page**: https://lunarstarfurry.github.io/Unity-MCP-VPM/
- **One-Click Add to VCC / ALCOM**: `vcc://vpm/addRepo?url=https%3A%2F%2Flunarstarfurry.github.io%2FUnity-MCP-VPM%2Findex.json`

## 1. Use Locally Right Now (ALCOM / VCC)

After running the build (already generated in `packages/com.coplaydev.unity-mcp`):

### ALCOM
1. Open **ALCOM** → **Settings** → **Packages** → **User Packages** → **Add**.
2. Select `packages/com.coplaydev.unity-mcp` inside this folder.
3. Open your VRChat project in ALCOM and add **MCP for Unity** (`com.coplaydev.unity-mcp`).

### VRChat Creator Companion (VCC)
1. Open **VCC** → **Settings** → **Packages** → **Add** (User Packages).
2. Select `packages/com.coplaydev.unity-mcp`.
3. Click **Manage Project** on your VRChat project and install **MCP for Unity**.

> Note: The package keeps its upstream `"name": "com.coplaydev.unity-mcp"` and UPM `"dependencies"` (including `com.unity.nuget.newtonsoft-json`), while adding `"vpmDependencies": {}` so it installs cleanly in both VRChat Worlds and Avatars projects.

## 2. Rebuild / Update from Upstream

Pull the latest `MCPForUnity` from `CoplayDev/unity-mcp` (`main` or a specific tag/branch) and regenerate `packages/`, `dist/*.zip`, `site/index.json`, and `site/index.html`:

```bash
python scripts/build_vpm.py
# Or pin a specific tag/branch:
python scripts/build_vpm.py --ref v10.3.0
```

## 3. Host as a Public VPM Repository (GitHub Pages)

1. Push this directory to a **public** GitHub repository.
2. On GitHub, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Run the **Sync & Publish VPM Repository** workflow (or push to `main`). It builds the zip, publishes a GitHub Release asset, and deploys `site/` (`index.json` + `index.html`) to GitHub Pages.
4. Visit `https://<your-username>.github.io/<your-repo>/` and click **Add to VCC / ALCOM**, or add `https://<your-username>.github.io/<your-repo>/index.json` manually in ALCOM/VCC.

## 4. Using MCP for Unity in VRChat Projects

1. Open your VRChat project in Unity and go to **Window → MCP for Unity**.
2. Ensure Python / `uv` is installed (used by MCP for Unity to run the local MCP server), then click **Auto-Setup** and **Start Bridge**.
