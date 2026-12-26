# Dependencies

The plugins this catalogue installs from someone else's repository,
with the review `adopt-dependency` and `dependency-licenses` ask for,
against the commit each entry in `.claude-plugin/marketplace.json` pins.
A bump of the pin is a fresh review, written over the entry.

## security-audit

- **Source.** `cloudflare/security-audit-skill`, ref `main`,
  pinned at `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8`.
  Taken unchanged, so no submodule;
  `tests/test_upstream_pins.py` holds the pin against the remote.
- **Identity.** The repository is owned by the GitHub organisation cloudflare,
  and its merge commits are signed by GitHub's web-flow key `B5690EEEBB952194`,
  verified by the API.
  The non-merge commits are unsigned,
  so what is established is that the merges happened on GitHub under that organisation,
  not who wrote the lines.
- **License.** MIT, Copyright (c) 2025-2026 Cloudflare, Inc.
  One LICENSE file, no other license text and no SPDX headers in the skill,
  so the declared and the concluded license agree.
  Nothing is combined into this catalogue's own code;
  it is installed as its own plugin, which the notice travels with.
- **Executable content.** `validate-findings.cjs` and `validate-coverage-ledger.cjs` require only `fs`,
  `path` and `util`, take one path argument and exit with a code.
  No network, no `child_process`, no environment read.
  Every `spawnSync` and every write is in the two `.test.cjs` files,
  against temporary directories.
- **Not done.** Upstream's own test suites were not run:
  the sandbox declines to execute freshly downloaded code,
  and that was left in place.

## yomiyasu

- **Source.** The fork `ShortArrow/yomiyasu`, ref `shortarrow`,
  pinned at `e91e7ed2ffee95463d4b578466722da5cbfdaf93`,
  the commit the submodule `vendor/yomiyasu` records.
  The fork is upstream `nanaism/yomiyasu` at `c49d5f1` (its `plugin.json` says 3.2.3) plus one paragraph,
  the folder `references/local/` and two test files;
  editing upstream's `SKILL.md` instead would conflict at every upstream release.
- **License.** MIT, Copyright (c) 2026 nanaism,
  with `UNICODE-LICENSE.txt` alongside.
- **Tests.** On Windows, with line endings converted to CRLF on checkout and four workers,
  twenty of upstream's tests fail on the fork and on a clean upstream `c49d5f1` worktree alike.
  Five more fail in some runs and pass in others on both sides,
  in `test_v200_check_harden.py`, `test_v200_hook.py` and `test_v211_textsafety.py`.
  The cause of neither group was examined.
- **Not recorded.** No adoption review of identity or executable content was written when the plugin was added.

## stylelint (development only)

- **Source.** `stylelint` 17.16.0 from the npm registry,
  pinned exactly in `package.json`,
  the tree locked in `package-lock.json`.
  It runs the tests of `skills/interface-design/scripts/css/`;
  nothing under `node_modules/` is installed with a plugin,
  and a project that copies the shared configuration installs stylelint itself.
- **Age.** 17.16.0 was published on 2026-10-01,
  the last release of the 17 line.
  18.0.0 (2026-11-03) and 18.1.0 (2026-11-20) were left for a later review,
  and the tree was resolved with `npm install --before=2026-11-08`,
  so no package in it was younger than two weeks on the day it was taken.
- **Identity.** The package names `github.com/stylelint/stylelint` as its repository;
  `npm audit signatures` verified the registry signatures of the tree and found 16 attestations.
- **License.** stylelint is MIT.
  Of the 115 packages in the tree, 98 are MIT, 9 ISC, 3 BSD-3-Clause,
  3 MIT-0, 1 CC0-1.0 and 1 Python-2.0, read from each `package.json`;
  all permissive, and none is combined into code this catalogue ships.
- **Executable content.** No package in the tree declares an install script,
  and the install ran with `--ignore-scripts`.
- **Not done.** The license files themselves were not read package by package;
  the counts are the declared licenses.
