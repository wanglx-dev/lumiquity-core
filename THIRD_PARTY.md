# Third-party dependencies

Lumiquity Core declares Pydantic as its only direct runtime dependency. These tables list the Python distributions resolved in the development lockfile. Installing the package with a compatible version range may select different releases. Each dependency retains its own license.

## Runtime

| Distribution | Version | Declared license | Used for |
| --- | --- | --- | --- |
| [annotated-types](https://pypi.org/project/annotated-types/0.8.0/) | 0.8.0 | MIT | Runtime |
| [pydantic](https://pypi.org/project/pydantic/2.14.4/) | 2.14.4 | MIT | Runtime (direct) |
| [pydantic-core](https://pypi.org/project/pydantic-core/2.50.5/) | 2.50.5 | MIT | Runtime |
| [typing-extensions](https://pypi.org/project/typing-extensions/4.16.0/) | 4.16.0 | PSF-2.0 | Runtime, Type checking |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.5/) | 0.4.5 | MIT | Runtime |

## Build and development

| Distribution | Version | Declared license | Used for |
| --- | --- | --- | --- |
| [ast-serialize](https://pypi.org/project/ast-serialize/0.13.1/) | 0.13.1 | MIT | Type checking |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | BSD-3-Clause | Testing on Windows |
| [hatchling](https://pypi.org/project/hatchling/1.33.0/) | 1.33.0 | MIT | Build |
| [iniconfig](https://pypi.org/project/iniconfig/2.3.1/) | 2.3.1 | MIT | Testing |
| [librt](https://pypi.org/project/librt/0.17.0/) | 0.17.0 | MIT | Type checking |
| [mypy](https://pypi.org/project/mypy/2.5.0/) | 2.5.0 | MIT | Type checking |
| [mypy-extensions](https://pypi.org/project/mypy-extensions/1.2.0/) | 1.2.0 | MIT | Type checking |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause | Build, Testing |
| [pathspec](https://pypi.org/project/pathspec/1.1.1/) | 1.1.1 | MPL-2.0 | Build, Type checking |
| [pluggy](https://pypi.org/project/pluggy/1.7.0/) | 1.7.0 | MIT | Build, Testing |
| [pygments](https://pypi.org/project/pygments/2.21.1/) | 2.21.1 | BSD-2-Clause | Testing |
| [pytest](https://pypi.org/project/pytest/9.2.0/) | 9.2.0 | MIT | Testing |
| [ruff](https://pypi.org/project/ruff/0.17.8/) | 0.17.8 | MIT | Linting |
| [tomlkit](https://pypi.org/project/tomlkit/0.15.3/) | 0.15.3 | MIT | Build |
| [trove-classifiers](https://pypi.org/project/trove-classifiers/2026.9.21.13/) | 2026.9.21.13 | Apache-2.0 | Build |

## Scope and redistribution

The inventory uses distribution metadata and included license files for 19 installed versions. For the Windows-only test dependency, we checked the license inside the locked Colorama wheel against the [release description](https://pypi.org/project/colorama/0.4.6/#license).

The package keeps dependencies separate. Build and type-checking tools use `pathspec` under MPL-2.0. The LangGraph adapter accepts a caller-managed host and does not install LangGraph.

Before redistributing a combined environment, review the exact artifacts and retain all required license texts, notices and any required source. In particular, `mypy` includes typeshed notices. `librt`, `ast-serialize`, `ruff` and `typing-extensions` include component notices. This inventory covers Python distributions only. Native components, operating system packages and optional host integrations need separate review.

When refreshing `uv.lock`, compare the resolved versions against these tables, inspect updated metadata and bundled licenses, and update this file with the same change.
