# Changelog

User-visible changes are recorded here, newest version first. Version numbers
use `MAJOR.MINOR.PATCH`. `Unreleased` means the version is still being prepared;
it does not imply that a release or tag has been published.

## [0.1.0] - Unreleased

### Added

- Add a preview-first integration entry point for parent bootstraps on Windows
  and Mac. Reuse installed tools, require existing GitHub authentication, clone
  through SSH, preserve saved personal layers/configuration and stop on failures.
  Install missing wsg in an isolated environment compatible with Homebrew Python
  and expose global npm commands on Windows after installation.
- Include Herdr desktop alongside terminal-based Herdr on Windows and Mac.
  Windows bootstrap and tool updates use the official installer; Mac uses the
  Homebrew cask (Apple Silicon). Existing workspaces and mods are not migrated.
- Add `wesports-pr-review` for guided PR review in Claude and Codex: select projects,
  review oldest first, choose comments or fixes plus merge, and see fresh progress
  after every PR. Each PR uses an isolated worktree and independent review, shared
  cross-machine claims, current head/base checks and resumable run state.
- Add a preview-first tool updater for the declared Windows/Mac package channels,
  including existing Codex and wsg installations. Preserve project-compatible
  Python and pnpm channels rather than claiming every tool moves to the newest major.

- Configure global Git ignores for local environment secret files on Windows
  and Mac, plus `.hidden`, while preserving existing excludes-file contents.
- Add the `make-change` skill to guide people without programming experience
  through clarifying, implementing and trying a change, then opening a PR and
  working through review and CI feedback until it is ready to merge. Ask
  focused questions only when needed; merging requires its own authorization.
- Ignore local environment secret files and document safe project-level setup.
- Install Codex CLI alongside Claude Code on Windows and Mac.
- Distribute shared `AGENTS.WeSports.md` instructions to both coding agents
  while preserving personal instructions and backing up changed files.
- Install all shared and personal skill bundles, including the wsg-cli skill,
  for both Claude Code and Codex. Configure skill destinations in the package
  list and synchronize them separately with `sync-skills.py`.
- Include Ghostty in the Mac setup.
- Track version changes in this changelog and generate the latest-version
  summary at the top of the README, with automated consistency checks.

### Changed

- Update the TODO list to reflect the completed guided PR workflow, shared
  agent setup and version history, and clarify the remaining secrets and
  global Git configuration work.
- Refresh all seven bundled Cloudflare skills from the official upstream snapshot
  `cbf893b95422` and record the full source revision for reproducible updates.
- Document how non-developers update ws-dev-env, synchronize both coding agents,
  start PR review and resume a previous run.

- Write repository documentation and agent instructions in English.
- Focus shared agent guidance on helping non-developers build useful products,
  making safe changes, choosing clear UX patterns and verifying results.
- Keep computer setup and migration details in the setup guides, and follow
  each project's database migration conventions.

### Fixed

- Report skill name conflicts instead of silently leaving coding agents with
  different skill installations or overwriting personal skills.
- Refresh the wsg-cli skill for every configured coding agent on repeat setup.

This is the first documented version, covering the existing setup and the
changes currently being prepared. Earlier work is recorded in Git history.
