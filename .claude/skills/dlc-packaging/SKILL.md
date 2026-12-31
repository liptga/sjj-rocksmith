---
name: dlc-packaging
description: Details of batch DLC packaging (tools/make_projects.py, tools/build_dlc.py, tools/RsBuild/ F# project). Covers how RsBuild drives DLC Builder's ReleasePackageBuilder headlessly (Wwise conversion, loudness, DD, tones, showlights), the generated .rs2dlc project files, the psarc build/move step, and the two hard-won lessons about ID-regeneration confirmation dialogs and parallel-build job grouping. Load when building, packaging, or debugging .psarc DLC output, RsBuild/Program.fs, or make_projects.py/build_dlc.py.
---

# Batch packaging

DLC Builder is GUI only, so `RsBuild` (F#, net10.0, references `DLCBuilder.Domain` of a local clone of
Rocksmith2014.NET, path in `RS2014NET`) calls `ReleasePackageBuilder.build` for PC (Wwise conversion,
loudness, DD, tones, auto showlights; see `Program.fs`'s own comments for how). `make_projects.py` writes
one project per colour package (`data/V<version>/rs/<lang>/NNN/NNN.rs2dlc` for the first package, `NNN/<folder>/
NNN<suffix>.rs2dlc` for the others; the layout comes from `sjjrs.packages`, `make_projects.package_config()`): up to
two leads, two rhythms, two basses (main, then bonus priority by slot position), at most five of them together
(`packages.resolve` drops a bonus; `check_arrangements` refuses more with `TooManyArrangements`), and the vocals, every
arrangement with its own ID per package (`ids(package=)`, generation `ID_GENERATION`; a second entry of the same
variant gets those of `<key>#2`), and the
package's tones (`package_tones`: the catalogue tones its entries play; every built-in tone is `in_project`). Stale
package folders and `.rs2dlc` files of an earlier layout are removed. `build_dlc.py
[songs]` rewrites the projects, builds, and moves the packages to `data/V<version>/dlc/<lang>/` (config
`rocksmith.dlc_dir`). Freshness is per project, not per song: `package_stem(project)` predicts the psarc name
(`<artist sort>_<title sort>_v<Version>`), `project_inputs` lists the project's own input files, and `_up_to_date`
skips a project whose package is newer than them; RsBuild gets project file paths, and `_remove_stale` /
`_move_packages` touch only the psarc files next to each project, so after the package editor deleted the files of
the changed packages only those are built again. Verified for song 136: the package
holds all 5 arrangements + showlights, album art, audio + preview - not yet tried in the game. Needs .NET 10
SDK (winget) and Wwise. `RsBuild.dll --list <psarc>` lists a package (the PSARC TOC is encrypted, so Python
can't).

Platforms: `RsBuild --platforms pc,mac` (default pc) sets `ReleasePlatforms`; PC gives `*_p.psarc`, Mac `*_m.psarc`, and
a project counts as built only when every requested platform's package is newer than its inputs. `build_dlc.py --platforms`
(default `rocksmith.platforms` in the settings file, else pc; passed through `make_all.py --platforms` and the GUI's
"Package for" checkboxes, kept in `data/gui_settings.json`) handles both suffixes when removing stale packages, moving
them (`_V<ver>_p` / `_V<ver>_m`) and judging "up to date". Mac packages are untested in the game.

Two lessons `Program.fs` documents inline: `ReleasePackageBuilder` needs `IdRegenerationHelper.RequestConfirmation`
answered automatically, or a console build hangs forever; and parallel builds (`--jobs`, from
`rocksmith.jobs`) must group a song's own colour packages (`songRoot`/`buildSongSequential`) so only
DIFFERENT songs ever build at the same time - they share generated files in one folder
(`auto_showlights.xml`, the converted `.wem`). Smoke-tested with `--jobs 8` on songs 1-2: built cleanly,
repeat runs correctly skip everything already built.

Lesson (decision 15 of `docs/technicalDecisions.md`): Rocksmith 2014 Remastered allows at most **five playable
arrangements per package** (the vocals do not count, the "Max5 bug"). With six it crashes with an access violation
`c0000005` in `Rocksmith2014.exe` when leaving the song, or hides one arrangement from the song's list; DLC Builder
builds such a package without a warning. The game also remembers arrangement IDs, so after such a crash every
arrangement got new IDs once (`make_projects.ID_GENERATION`); bump it only for the same reason, as the players lose
their statistics.
