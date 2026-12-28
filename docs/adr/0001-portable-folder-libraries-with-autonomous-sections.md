---
title: 0001 — Portable folder libraries with autonomous section sketches
owner: sclMAX
sources:
  - freecad/maxproframe/library_manager.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/custom_section_geometry.py
  - odd/tasks/portable-custom-libraries.md
  - odd/tasks/profile-library-manager.md
verified: 8c47f7fd
status: current
---

# 0001. Portable folder libraries with autonomous section sketches

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-10-16 (first implementing commit `c01434d`)
- **Deciders:** the user, in `odd/tasks/portable-custom-libraries.md` L2-L6
- **Affects:** [libraries](../features/libraries/README.md), [profiles](../features/profiles/README.md)

## Context

- User catalogs already lived in the FreeCAD user data directory, apart from the bundled stock catalogs, so that they
  survive addon updates (`odd/tasks/profile-library-manager.md` S4; `library_manager.py:get_default_user_profiles_dir`,
  `get_default_stock_profiles_dir`). Those were single JSON files with no place for drawn sections.
- The user wanted custom profiles (a door frame, a C profile) kept as editable sketches, and libraries usable on other
  computers: "Quiero Guardar las lib personalizadas en una carpeta (que contenga la lib y todos los archivos
  necesarios) que el usuraio pueda elejir ... por ejmplo podria elejir una carpeta de google drive (sincronizada)"
  (S3).
- Users' sketches may reference other objects; the user asked to accept them and make the copy autonomous:
  "convirtiendo las referencias externas en valores fijos (por ejemplo si una cota hace referencia a VarSet.Ancho=
  250 pasamos la cota a 250)" (S4). A native proof on FreeCAD 26.3 showed it could be done (L4).

## Decision

We will keep a custom library as a self-contained folder the user chooses:

- a fixed `library.json` catalog and section assets under `sections/`, referenced by relative `asset_path`
  (`section_capture.py:save_section_asset` writes `sections/sec_<hex>.FCStd`; `section_library.py:resolve_and_validate_asset_path`
  confines every reference);
- machine-specific registration kept apart from the portable content, in `<user_dir>/.registry/folders.json`
  (`library_manager.py:LibraryManager.__init__`, `register_folder_library`; L10: the registry must not sit where flat
  catalogs are scanned);
- a section stored as an editable native sketch, copied autonomous: external dimensions frozen to values, external
  geometry materialized, support detached (`section_capture.py:capture_section_sketch`; S2, S4);
- exactly one connected material region per section, holes allowed ("Solo una región conectada", S5;
  `custom_section_geometry.py:build_custom_section_face`);
- profiles in a project use a document-local copy of the section, so projects reopen without the library and library
  edits never change existing projects (S8; `section_library.py:get_or_import_section_sketch`);
- one person edits at a time; concurrent edits are the sync tool's problem (S6);
- a section file no longer referenced is deleted only when the library is saved ("Eliminar el archivo al guardar —
  recomendado", S9; `section_library.py:purge_unreferenced_assets`).

## Alternatives considered

| Option | Why not |
|---|---|
| Store a section only as a static BREP/face | The user chose an editable sketch ("EL croquis editable", L2); S2 requires that the copy can be reopened and edited |
| Accept only sketches that are already autonomous | The user asked to accept any valid sketch and freeze its references (S4) |
| Integrate with sync providers, distributed locks, remote conflict resolution | "una persona por vez, si hay concurrencia que lo maneje el sistema de sincorizacion que use el usuario no dependera de nosotros" (S6) |

## Consequences

- **Good:** a library folder can be copied, synced or zipped as a unit; projects do not depend on library files
  after a profile is placed.
- **Bad:** content in a shared folder can be changed by others at any time; the [threat model](../security/threat-model.md)
  (B2, B3) lists what that allows. Conflicts between two writers are not detected.
- **Bad:** the freeze of external references is proven for the cases in L4 (typed lengths, projections, rotated
  support), "not a generic arbitrary-curve conversion algorithm" (L4).
- **Follow-ups:** custom library creation and exchange became folder-only with ZIP exchange ([0004](0004-folder-only-custom-libraries-and-zip-exchange.md)).
