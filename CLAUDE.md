# claude-harness (the kit)

This repository is the source of truth of the harness that `./install` puts into projects.

## Every change is a release

1. Change `payload/`, `kit/`, `install` or this repo's `.claude/` (all are locked by a release).
2. Bump `VERSION` (MAJOR.MINOR.PATCH — rules in `CHANGELOG.md`).
3. Add the release notes for that version at the top of `CHANGELOG.md`: Added / Changed /
   Fixed / **Upgrade notes** (what a project with open specs must do).
4. `./install release` — records `release.lock` (version + payload digest).
5. Both test suites green:
   `python3 -m unittest discover -s tests` and
   `python3 -m unittest discover -s payload/managed/scripts/harness/tests`.
6. Commit (`release: <version>`) and tag `v<version>`.

The kit tests fail and the installer refuses to install while the payload differs from the
released one. Never edit `release.lock` by hand.

## Installing into a project

When someone asks to install, set up or upgrade the harness in a repository, use the
`/install-harness` skill (`.claude/skills/install-harness/`). Only the repository the human
names is touched.

## Rules

- The installed harness in a project is a copy: fix things here, then upgrade the project.
- No project-specific text in `payload/` (examples: `user-login`, `MyApp`).
- Stdlib-only Python 3.9+, object-oriented, tests for every behaviour.
