---
title: 0003 — Reproducible CI on pinned FreeCAD builds, no automatic releases
owner: sclMAX
sources:
  - .github/workflows/**
  - ci/*.py
  - ci/targets.json
  - odd/tasks/ci-policy.md
verified: 8c47f7fd
status: current
---

# 0003. Reproducible CI on pinned FreeCAD builds, no automatic releases

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-10-18 (commit `7b87695`, "wire pinned native checks and document validation evidence")
- **Deciders:** the user, accepting each rule in `odd/tasks/ci-policy.md` S1-S7
- **Affects:** CI and delivery: [deployment](../architecture/deployment.md),
  [deploy and rollback](../operations/deploy-and-rollback.md); the full policy text is in [docs/ci.md](../ci.md#policy-summary)

## Context

The workbench runs inside FreeCAD, so its tests need a real FreeCAD. The user accepted a CI policy rule by rule before
it was built (`odd/tasks/ci-policy.md` S1-S7, each followed by "si" or "ok").

## Decision

We will run CI as follows (quotes are the accepted rules):

- **Pinned runtime:** "Base inicial: FreeCAD 1.1.4." / "Nuevas estables: soportadas después de validarlas." / "CI
  reproducible: versión exacta fijada, no `latest`." (S1). Today every target in `ci/targets.json` has an exact URL
  and `sha256`; `stable` (FreeCAD 1.1.4) and `26.3` are `blocking`.
- **Formatting:** "Black + isort, 120 columnas y versiones fijadas, exigiéndolo solo en archivos Python nuevos o
  modificados." (S2)
- **Tests:** "Suite completa ante cambios de código, tests, recursos usados por la aplicación o configuración de
  ejecución." / "Sin tests nativos para cambios exclusivamente de documentación." (S3)
- **Failures:** "Formato y tests en jobs independientes." / "Error, test fallido o timeout ⇒ CI fallida, sin
  reintentos automáticos que oculten el problema." (S4)
- **Triggers:** "En PR hacia `main`, push a `main` y ejecución manual." (S5)
- **Security and delivery:** "Permisos mínimos: solo lectura, sin secretos para los tests." / "Sin commits,
  publicaciones ni releases automáticos." (S6; `permissions: contents: read` in `.github/workflows/ci.yml`)
- **Evidence:** "Guardar reportes pequeños cuando falle, durante 7 días." / "Esto valida Linux; no afirmaríamos
  compatibilidad comprobada con Windows/macOS todavía." (S7; `retention-days: 7`)

## Alternatives considered

| Option | Why not |
|---|---|
| Test against `latest` FreeCAD | Rejected in S1: "CI reproducible: versión exacta fijada, no `latest`" |
| Reformat the whole repository | S2 enforces only new or modified files; "no historical repository-wide formatting sweep" |
| Automatic retries of failed tests | S4: "sin reintentos automáticos que oculten el problema" |

## Consequences

- **Good:** a CI result names the exact FreeCAD build it ran on; a red build is not hidden by a retry.
- **Bad:** a new FreeCAD release is not covered until someone pins it; the weekly pin is bumped by a workflow that
  commits the new pin to a branch and opens a PR (`.github/workflows/weekly-bump.yml`), the one job with
  `contents: write` and the one exception to S6: it never merges or releases.
- **Bad:** releases are manual by rule (S6), which shaped how the release branch is built
  ([0008](0008-release-branch-built-by-a-local-tool.md)).
- **Follow-ups:** later tasks added the weekly and Windows targets (informative, non-blocking), shards, and ruff and
  bandit in the format job, and FreeCAD 26.3 (blocking); [docs/ci.md](../ci.md) keeps the current state. Two workflows also
  run on a schedule, besides the triggers of S5: `nightly.yml` and `weekly-bump.yml`.
