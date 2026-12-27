---
title: Portable Windows Release
description: Build self-contained, relocatable Windows x64 ZIP releases with Script_portable.ps1 and Script_zip.ps1.
---

# Portable Windows Release

Two PowerShell scripts at the repository root build a self-contained, relocatable **Windows x64** release of SovereignAI Edge:

| Script | Purpose | Output |
| :--- | :--- | :--- |
| `Script_portable.ps1` | Builds and stages a complete portable app | `build_zip\portable\` |
| `Script_zip.ps1` | Packages staging into a versioned, checksum-verified ZIP | `build_zip\*.zip`, `SHA256SUMS.txt`, `build-report.txt` |

All generated artifacts stay under `build_zip\`. Source files, `workspace\`, `releases\`, and `build_exe\` are never modified or deleted by these scripts.

---

## Quick Start

```powershell
# Build + stage + package in one command
.\Script_zip.ps1

# Or run separately:
.\Script_portable.ps1
.\Script_zip.ps1 -SkipBuild
```

Extract the resulting ZIP anywhere (folder, USB drive, external SSD) and run `SovereignAI.bat`. No installer, no admin rights, no Python/Node install required on the target machine.

---

## Script Parameters

### `Script_portable.ps1`
```powershell
.\Script_portable.ps1 [-Configuration Release|Debug] [-Clean] [-SkipBuild] [-Architecture x64]
```
- `-SkipBuild`: Reuse an existing `build_exe\win-unpacked` produced by `build_windows.ps1`.
- `-Clean`: Clear generated staging and reports before rebuilding (never touches user data).

### `Script_zip.ps1`
```powershell
.\Script_zip.ps1 [-Configuration Release|Debug] [-Clean] [-SkipBuild] [-Force] [-Architecture x64]
```
- `-Force`: Overwrite an existing ZIP of the same version. Without `-Force`, collisions write a timestamped filename (`SovereignAI-Portable-Windows-x64-v<version>-<UTCstamp>.zip`).

---

## Output Layout

```text
build_zip\
├── portable\
│   ├── SovereignAI.exe                           Electron 28 shell
│   ├── SovereignAI.bat                           Relative-path launcher
│   ├── README_PORTABLE.txt
│   ├── LICENSES\
│   ├── resources\
│   │   ├── backend\SovereignAIBackend.exe        Frozen CPython backend (+ _internal\)
│   │   └── frontend\                             Next.js static export
│   └── data\                                     Portable writable workspace
├── SovereignAI-Portable-Windows-x64-v<version>.zip
├── SHA256SUMS.txt
└── build-report.txt
```

---

## What Is Bundled vs. External

- **Bundled:** Electron 28 runtime, frozen CPython backend (`SovereignAIBackend.exe` with CPU `torch`), Next.js static export (`app://`), licenses, and empty `data\`.
- **External:** Model weights (download/import into `data\workspace\models\`), GPU/CUDA torch (`build_exe\extras\enable-gpu.ps1` restores GPU inference after a local build), and network access for HF downloads, CloudAPI, or first-time RAG embeddings.
