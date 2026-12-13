# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Because curtaincall is pre-1.0 and does not yet strictly follow [SemVer](https://semver.org/), every PR must add an entry under `[Unreleased]` regardless of whether the change touches the public API. See [AGENTS.md](AGENTS.md#changelog) for details.

Breaking changes and meaningful deprecations must also add an entry to [MIGRATIONS.md](MIGRATIONS.md).

## [Unreleased]

### Added

- `toHaveStyle({ bold, dim, italic, underscore, reverse })` locator assertion in TypeScript. It waits until every matched cell has each given flag, and `false` checks that a flag is absent. `CellStyle` gains `dim`.
- `Terminal.kill({ signal })` in TypeScript sends the given signal before the usual SIGHUP, SIGCONT, SIGINT, SIGKILL sequence. `kill({ signal: "SIGKILL" })` skips a program's graceful shutdown, which saves up to a few hundred milliseconds per test.
- The TypeScript package publishes to npm as `curtaincall-cli` through the existing putitoutthere release workflow. It releases on merges that touch `packages/ts/src/**` or `packages/ts/package.json`, and its tags are `ts-v{version}`, separate from the Python `v{version}` tags.
- `to_be_highlighted()` / `not_to_be_highlighted()` locator assertions (`toBeHighlighted()` / `notToBeHighlighted()` in TypeScript). A cell counts as highlighted when it is reverse video or has a non-default background, so tests can check which menu item is selected.
- TypeScript port in `packages/ts` (published to npm as `curtaincall-cli`). It mirrors the Python API with camelCase names, an options object in place of keyword arguments, Promises for anything that waits, and timeouts in milliseconds. The `terminal` fixture is a vitest fixture exported from `curtaincall/vitest`. It runs on `node-pty` and `@xterm/headless`. Adds `ts-*` recipes to the `justfile` and a `TypeScript` CI workflow.
- `Terminal.pid` exposes the child process id, and `Terminal.signal(sig)` sends it a signal (e.g. `SIGSTOP`/`SIGCONT` to simulate suspend and resume, `SIGTERM`). Callers no longer need psutil lookups or private attributes.
- `cwd` option on `Terminal` and the `terminal` fixture sets the child process's working directory, so callers no longer need to wrap commands in `sh -c "cd <dir> && exec ..."`.
- `inherit_env` option on `Terminal` and the `terminal` fixture. Pass `inherit_env=False` to give the child only the variables in `env` (plus `TERM`, `COLUMNS`, `LINES`), so tests can drop inherited variables without wrapping the command in `env --unset`.
- `Terminal.get_by_text(..., scrollback=False)` scopes a locator to the visible viewport, so tests can assert text is on screen right now rather than anywhere in scrollback. The default (`scrollback=True`) is unchanged.
- `Terminal.screen_text()` returns the visible viewport as a string (one line per row, trailing spaces stripped, scrollback excluded). Replaces reaching for the private `_get_screen_text()`.
- Mouse click helpers: `Locator.click()` left-clicks the first match in the viewport, and `Terminal.click(row, col)` left-clicks a cell by 0-based viewport coordinates. Both send an SGR mouse press then release, converting to 1-based coordinates and (for locators) from buffer rows to viewport rows.
- `CHANGELOG.md` and `MIGRATIONS.md` at the repo root, with `MIGRATIONS.md` included in the docs site as the Migrations page.
- CI check (`.github/workflows/changelog.yml`) requiring every PR to update `CHANGELOG.md`, with a `Skip-Changelog: true` git commit trailer as the escape hatch for PRs without consumer impact.
- CI also enforces a `MIGRATIONS.md` diff when any commit in the PR carries a `Breaking-Change: true` trailer.
- `AGENTS.md` is now the single source of agent / project conventions.
- "Session handoff doc" section in `AGENTS.md`, describing the per-session handoff doc agents deliver at each stopping point.

### Changed

- **Breaking (TypeScript):** the underscore internals of `Terminal`, `Locator` and the assertion classes are now `#private`, so they can't be reached from outside the class. See `MIGRATIONS.md` for the public replacement for each one.
- PyPI releases are paused. The release workflow publishes only the npm package for now, so the Python package stays at 0.4.0 on PyPI until publishing resumes.
- Minimum supported Python lowered from 3.12 to 3.10, so projects supporting 3.10+ can add curtaincall as a dev dependency without environment markers. CI now tests 3.10 through 3.13.
- Documentation restructured into three levels with clear roles: `README.md` (concise overview that mirrors the `docs/` structure as `##` headings), `docs/` (full markdown that ships inside the installed package at `curtaincall/docs/` so agents can read it without network access), and the published mkdocs site (1:1 with `docs/`). Each `docs/` page now links to its published URL at the top, and each `README.md` section links to the corresponding `docs/` page.
- Wheel build now force-includes `docs/` under `curtaincall/docs/`; sdist now declares an explicit `include` list covering source, tests, docs, and project metadata files.
- Release orchestration migrated to [putitoutthere](https://github.com/thekevinscott/put-it-out-there). The legacy `publish.yml` / `patch-release.yml` / `minor-release.yml` workflows are replaced by a single `release.yml` driven by `putitoutthere.toml`. Releases now ship on every merge to main that touches `src/**` or `pyproject.toml` (`cadence = "immediate"`), instead of on a nightly cron. Preserved: trusted PyPI publishing, GitHub Release per tag, `v{version}` tag format. Minor/major bumps are signaled by a `release: minor|major` git commit trailer; `release: skip` suppresses an otherwise-cascading patch. The git tag is now cut only after the PyPI upload succeeds, so a failed publish leaves no tag behind.

### Deprecated

### Removed

- `CLAUDE.md` (it only pointed at `AGENTS.md`, which Claude Code now reads directly); it is also dropped from the sdist.

### Fixed

- Polling assertions stop at their timeout. They used to sleep a full poll interval (100 ms) after a failed check even when the deadline had already passed, so every timeout could run up to 100 ms over. They now cut the last sleep short, check once more at the deadline, and with a zero timeout check once before failing. Python and TypeScript.
- TypeScript locators report the right column on rows where a cell holds several code points, such as an emoji with a variation selector (🏷️) or a letter with a combining mark. Before this fix every later match on the row sat one column too far right, so `toBeHighlighted` and colour assertions read the wrong cells.
- `Terminal` now sends the emulator's replies to terminal queries back to the program, as a real terminal does. A program that asks for device attributes (`ESC[c`) or the cursor position no longer waits for an answer that never comes. Python and TypeScript.
- Intermittent `isalive() encountered condition where "terminated" is 0, but there was no child process` errors. The reader thread and the caller could both call pexpect's `isalive()` (which calls `waitpid()`) at the same time; `Terminal` now serializes every call that can reap the child.
- Output a process wrote just before exiting could be lost, so a locator for its last line failed with "Process exited". pexpect can report EOF before those bytes reach the pty; the reader now reads the pty until it is empty before stopping.
- Locator waits (`to_be_visible()`, `not_to_be_visible()`, `to_contain_text()`, and the color assertions) now fail as soon as the process under test exits, instead of polling until the timeout. The error includes the exit code (or killing signal) and the last screen. Output the process wrote before exiting is still read first, so text that appeared before exit still passes.
- Releases were not publishing: every Release run since August failed because `putitoutthere.toml` used config keys the release engine no longer accepts. The config and `release.yml` now follow putitoutthere's current reusable-workflow setup, and a new `putitoutthere-check.yml` PR check validates the config. Releases now publish a wheel alongside the sdist, with the correct version; earlier attempts published `0.3.1.dev2` / `0.3.2.dev3` sdists because hatch-vcs ignored the package-specific version override.
- Docs site header repo link (and `site_url`) pointed at the nonexistent `thekevinbot/curtaincall`; it now links to `thekevinscott/curtaincall`.

### Security
