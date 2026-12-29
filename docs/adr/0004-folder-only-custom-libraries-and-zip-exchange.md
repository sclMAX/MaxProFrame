---
title: 0004 — Custom libraries always in their own folder, shared as ZIP
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/library_archive.py
  - odd/tasks/folder-libraries-zip.md
verified: c87fbb4f
status: current
---

# 0004. Custom libraries always in their own folder, shared as ZIP

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-10-22 (commits `8351357` and `85862c3`)
- **Deciders:** the user, in `odd/tasks/folder-libraries-zip.md` L1-L3
- **Affects:** [libraries](../features/libraries/README.md)

## Context

After [0001](0001-portable-folder-libraries-with-autonomous-sections.md) the manager offered both legacy JSON user
libraries and a separate "new library in folder" button, and duplicating a system library still wrote loose JSON
(L4). The user asked: "Todas las bibliotecas personalizadas viviran dentro de su propia carpeta" (S2) and for a way
to "exporta una libreria personalizada (por ejemplo para poder compartirla con un amigo o compañero)" (S3). The addon
had no release yet: "aun no lanzamos la release asi que no necesitamos compatibilidad antigua" (L2).

## Decision

We will:

- create every new custom library as a folder library: the `+` action asks name, material and destination, defaulting
  to `<user_dir>/<slug>` (`library_manager.py:LibraryManager.get_default_library_folder`, `create_folder_library`;
  `library_manager_dialog.py` calls `create_folder_library`);
- duplicate any library (stock, legacy or folder) into its own new folder (`LibraryManager.duplicate_library`);
- exchange libraries as a self-contained ZIP holding `library.json` and exactly its declared section assets
  (`library_archive.py:export_library_zip`, `import_library_zip`), validated before anything is published or
  registered, and keep registering an existing folder in place (S4, L3);
- add no compatibility layer or automatic migration for older libraries, and delete no user data (S4).

## Alternatives considered

None recorded. L2 accepts ZIP ("Si me sirve ZIP") in reply to a proposal whose other options are not in the log.

## Consequences

- **Good:** one storage model for new custom libraries; a library travels as one file; an invalid or conflicting
  archive leaves the destination and registry untouched ([library ZIP guide](../library-zip.md)).
- **Bad:** ZIP import is an untrusted-input path; its checks and residual risks are in the
  [threat model](../security/threat-model.md) (B1). Export had to drop the machine-local `_metadata.cloned_from`
  (L9-L11).
- **Bad:** legacy `[User]` JSON libraries remain readable and editable but can no longer be created from the
  manager; whether to retire them is open ([libraries open questions](../features/libraries/README.md#open-questions)).
- **Follow-ups:** cloud and FUSE folders refuse hard links, so export falls back to an exclusive streamed copy
  (T2b, `export_library_zip`).
