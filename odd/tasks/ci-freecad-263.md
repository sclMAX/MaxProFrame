# CI: false red of the runner, shard limits and FreeCAD 26.3

Three deliveries, in order: a small PR for the runner and the limits, FreeCAD 26.3 as a CI target, and a bounded look at one SIGSEGV.
Worktree `MaxProFrame-ci`. Policy tests: `python3 -m unittest discover -s ci/tests -p 'test_*.py'`. Single tests in FreeCAD: `<main checkout>/.freecad-test/tests-turn.sh stable|weekly <reports> --test <module>`.

## Specs

- S1. "Popen lee en UTF-8 estricto; launch_options() ya pasa encoding="utf-8" y errors="replace" en Windows y falta en Linux. Test primero: un hijo que escriba un 0xc3 suelto y termine bien. Un fallo de verdad tiene que seguir dando rojo."
- S2. "Refrescá ci/slow_tests.json con el comando de docs/ci.md y el último run completo de main; subí el límite de stable y weekly a 720 s, sin sumar partes. Pasame los tiempos por parte de antes y después."
- S3. "Sumar FreeCAD 26.3 al CI. [...] Corre en los PR listos y en main, no en borradores. Usá la 26.3.0 final publicada por FreeCAD en GitHub: url oficial y sha256 del archivo, contrastado con el que publique la release si existe."
- S4. "Primero informativo: pasame las fallas, separando las del test de las del programa. En verde, pasalo a bloqueante. No cambies los nombres requeridos en main."
- S5. "Las partes mínimas para quedar con margen (tope: 20 jobs a la vez) y contame cuántos jobs usa un PR listo."
- S6. "Actualizá docs/ci.md, docs/local-freecad-testing.md, tools/freecad-test.py si corresponde, los tests de política, y revisá si nightly o weekly-bump asumen dos destinos."
- S7. "Buscá si el filtro puede quedar vivo cuando su ventana u objeto ya se borró. Si hay causa demostrable, corregila con un test que la fuerce, en su PR; si no, sin parches a ciegas: anotá qué viste y qué diagnóstico haría falta." Limit: about 45 minutes.
- S8. Merge: "estable, weekly y formato en verde sobre el mismo commit, y revisión nativa si corresponde. Una falla solo en Windows no frena, pero tiene que tener dueño. Mirá los shards, no la conclusión del run". "No publiques versiones ni toques release."

## Tasks

- T1. [S1, S2] Runner decoding, slow_tests.json, 720 s — route: inline — commit: c2ba029, 1e3cc35 (PR #260, merged as 15368c4)
- T2. [S3, S5, S6] FreeCAD 26.3 target, informative — route: inline — commit: cab0ba5, f152026 (PR #261, merged)
- T3. [S4] Failures on 26.3 sorted and reported; target blocking once green — route: inline — commit: fe6617e (PR #262, merged as aaf7f80)
- T4. [S7] SIGSEGV in help_viewer.py eventFilter — route: inline, 45 minutes at most — closed without a change, no cause shown (L4)

## Log

- L1. Original request (Orquestador, 2026-12-27), verbatim:

  > 1) PR chico y prioritario:
  >  a. Rojo falso intermitente: en el run 52148505886, weekly 4/5 falló con sus 655 tests bien: UnicodeDecodeError, byte 0xc3 en la posición 4095, en proc.communicate (ci/run_tests.py:519). Popen lee en UTF-8 estricto; launch_options() ya pasa encoding="utf-8" y errors="replace" en Windows y falta en Linux. Test primero: un hijo que escriba un 0xc3 suelto y termine bien. Un fallo de verdad tiene que seguir dando rojo.
  >  b. Refrescá ci/slow_tests.json con el comando de docs/ci.md y el último run completo de main; subí el límite de stable y weekly a 720 s, sin sumar partes. Pasame los tiempos por parte de antes y después.
  >
  > 2) Sumar FreeCAD 26.3 al CI. Lo aprobó Max: es la versión que usa, y el #257 mostró una falla que dependía de la versión. Corre en los PR listos y en main, no en borradores. Usá la 26.3.0 final publicada por FreeCAD en GitHub: url oficial y sha256 del archivo, contrastado con el que publique la release si existe. Hay una copia para comparar en /home/max/AppImages/freecad.appimage, y una extraída, con Python 3.13, en /home/max/Documentos/Desarrollo/FreeCAD/MaxFCAgent/.freecad-test/26.3/squashfs-root. Primero informativo: pasame las fallas, separando las del test de las del programa. En verde, pasalo a bloqueante. No cambies los nombres requeridos en main. Las partes mínimas para quedar con margen (tope: 20 jobs a la vez) y contame cuántos jobs usa un PR listo. Actualizá docs/ci.md, docs/local-freecad-testing.md, tools/freecad-test.py si corresponde, los tests de política, y revisá si nightly o weekly-bump asumen dos destinos.
  >
  > 3) Después, con tope de unos 45 minutos: un SIGSEGV visto una vez en help_viewer.py:92 (eventFilter), al entregar un cambio de idioma (run 52142604631, stable 5/6). E2 no lo reprodujo y no volvió. Buscá si el filtro puede quedar vivo cuando su ventana u objeto ya se borró. Si hay causa demostrable, corregila con un test que la fuerce, en su PR; si no, sin parches a ciegas: anotá qué viste y qué diagnóstico haría falta.
  >
  > Merge con el OK general de Max: estable, weekly y formato en verde sobre el mismo commit, y revisión nativa si corresponde. Una falla solo en Windows no frena, pero tiene que tener dueño. Mirá los shards, no la conclusión del run: weekly y Windows no la cambian. Los PR en borrador corren solo la estable. Tests puntuales con FreeCAD: /home/max/Documentos/Desarrollo/FreeCAD/MaxProFrame/.freecad-test/tests-turn.sh stable|weekly <dir reportes> --test <módulo>. No publiques versiones ni toques release.
- L2. The native review of T1 left two notes on docs: the example of the nightly dispatch asked for 5 repetitions with a maximum of 3 (fixed in 1e3cc35), and, fixed with T2, the local commands ran the whole suite in one process with the timeout of a shard.
- L3. 26.3: the digest GitHub publishes, the sha256 in `ci/targets.json` and that of the user's copy are the same (`e2028091...`); it reports 26.3.0 and Python 3.13. `nightly.yml` reads only `stable` and `ci/bump_weekly.py` only `weekly`: neither assumes two targets. A draft ran "the blocking targets"; it is now `stable` by name, so that a blocking 26.3 stays out of drafts.
- L4. SIGSEGV of run 52142604631 (stable 5/6, FreeCAD 1.1.4), no cause shown, nothing changed.
  - Seen: the crash is in Python, at `event.type()` of `_HelpKeyFilter.eventFilter`, while `sendPostedEvents` delivers a LanguageChange. Python was not collecting garbage at that moment (3.11 says so in its dump, and this one does not). The gdb rerun of that one test passed, so there is no native stack.
  - Tried in FreeCAD 1.1.4, also with the debug allocators of Python and glibc: the filter deleted before the delivery, the window deleted (`shiboken6.delete`, `deleteLater`, with its parent) with the event posted, windows dropped by Python and still open, and the collector at every allocation during 114,000 calls of the filter; the real library dialog, dropped and closed. No crash, and no call of the filter after its window was deleted. Qt deletes the filter with its window, as its child.
  - Found on the way: `QApplication.topLevelWidgets()` of PySide crashes when the collector deletes a dropped window during the call. It is the fault `qt_lifetime.py` already guards the dialogs of the add-on against; it crashes in another place, and nothing links it to this one.
  - Needed if it comes back: the native stack of the first crash (a core dump of the shard, read with gdb), because the rerun does not have the windows that the tests before it left open; and the type of the event and of the watched window.
  - Later (2026-12-28): it came back in run 52337042806, and a cause that gives the same crash was reproduced and fixed: `ci-native-stability.md`, L23.
- L5. First run of 26.3 (52166824111, PR #261): its 3245 tests ran without a failure, so there is nothing to sort between tests and program. Test step of the four shards: 651, 522, 455 and 510 s of 720. Too thin for a blocking target: five shards.
