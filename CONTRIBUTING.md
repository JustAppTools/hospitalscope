# Contributing to HospitalScope

Start with the [roadmap](docs/ROADMAP.md), [progress log](docs/PROGRESS.md), and proposed change scope. Use an issue to discuss a new dataset, analytical method, or model claim before implementing it. Provide reproducible steps and the fixture version in bug reports. Keep patient-level or proprietary records out of issues, commits, fixtures, and screenshots.

1. Install the pinned versions of Node and npm and run `npm ci`.
2. Create a focused branch and follow the [repository instructions](AGENTS.md).
3. Use validated synthetic examples and independent numerical references for analytical tests. Check meaningful missing-data and unreachable cases.
4. Run the quality commands in the [README](README.md). For visible changes, exercise desktop and mobile workflows and review keyboard focus, status announcements, link text, and the map’s non-map equivalents.
5. Update documentation with changed definitions, assumptions, source terms, or steps. Open a pull request describing the behavior, evidence, and remaining limitations.

By contributing, you agree to release your contributions under the project’s [MIT license](LICENSE). Record licenses separately for any data or third-party assets.
