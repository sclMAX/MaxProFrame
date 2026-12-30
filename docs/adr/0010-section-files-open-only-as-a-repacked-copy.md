---
title: 0010 — Section files open only as a repacked copy
owner: sclMAX
sources:
  - freecad/maxproframe/section_asset_guard.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/custom_profile_cards.py
  - freecad/maxproframe/safe_xml.py
  - freecad/maxproframe/library_archive.py
  - odd/tasks/library-security.md
verified: cf3546cf
status: current
---

# 0010. Section files open only as a repacked copy

- **Status:** accepted (confirmed by sclMAX, 2026-12-30)
- **Date:** 2026-12-11 (commit `14ea841b`; released in 1.17.2)
- **Deciders:** the user asked to close every gap ("ok ataquemos todas", `odd/tasks/library-security.md` S1); the
  development session chose how (S4, L7)
- **Affects:** [libraries](../features/libraries/README.md), [threat model](../security/threat-model.md)

## Context

A library section is an `.FCStd` that may come from anyone, in a shared folder library. `App.openDocument` restores every
object the file declares, and a Python object or proxy runs code of installed modules (`section_asset_guard.py`,
CVE-2026-34789).

The first version checked the file and then opened it. An independent check got past it on FreeCAD 1.1.4 (L7), since
FreeCAD and Python read a ZIP in different ways: FreeCAD takes the first entry as the document whatever its name, names
in the local headers can differ from those in the directory, a namespace hides an object from the check, and an
`App::PropertyXLink` opens another file by itself.

## Decision

We will never give FreeCAD the file of a library section. The guard reads it without FreeCAD, and FreeCAD opens a copy that
MaxProFrame writes in a private temporary folder, with only the members it validated and `Document.xml` first.

- Allowed: `Sketcher::SketchObject` objects. Refused: Python elements, properties and extensions, links to other
  documents, namespaces, and ambiguous archives. `GuiDocument.xml` is not copied.
- A refused file is not opened, and the user sees which one and why.
- New code that opens a section asset goes through `repacked_section_asset` or `write_section_asset`.
- A document the user already has open is used as it is.

## Alternatives considered

| Option | Why not |
|---|---|
| Check the file, then open that same file | The bypasses above were reproduced, and the file can change between the check and the opening (L7) |

## Consequences

- **Good:** what FreeCAD reads is what was checked; a new difference between the two ZIP readers does not reach it.
- **Bad:** a section with anything besides sketches is refused, even when it is harmless.
- **Bad:** each opening writes a temporary copy.
- **Follow-ups:** none decided. The risks that remain are in the [threat model](../security/threat-model.md).
