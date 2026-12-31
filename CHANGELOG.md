# Changelog

## [1.5.1](https://github.com/peppescaffidi/itera/compare/v1.5.0...v1.5.1) (2026-12-31)


### Refactoring

* **mcp_oauth:** remove MCP settings checks from dynamic client registration and authorization ([4b44aef](https://github.com/peppescaffidi/itera/commit/4b44aefc40b1cf0eede17a335059b18760b2e726))

## [1.5.0](https://github.com/peppescaffidi/itera/compare/v1.4.0...v1.5.0) (2026-12-29)


### Features

* **frontend:** add 5-tab goal setting framework, Step 9 focus, and AI coach draft apply ([fce1100](https://github.com/peppescaffidi/itera/commit/fce110006dc76f8fe3cfcad20f0bd279bdca39a3))
* **goals:** add 4-phase goal setting framework backend, sync, and migration ([7ac2b57](https://github.com/peppescaffidi/itera/commit/7ac2b57a71e3d323935b68b5135ae1c1e09b17b2))
* **mcp,ai:** add goal framework MCP parity and internal AI coach with draft apply ([8f101be](https://github.com/peppescaffidi/itera/commit/8f101be5521a3450072931a95c286afa3fd0beec))


### Bug Fixes

* **test:** assert OnePagerTab content after removing Learnn AI prompt section ([e522e8f](https://github.com/peppescaffidi/itera/commit/e522e8f96de746957ba5fe27c20f2773a23cab64))


### Refactoring

* **tests:** update button label in GoalsPage tests and remove unused AI prompt section ([b33a206](https://github.com/peppescaffidi/itera/commit/b33a20639d2b8d6e6084e8077d749e0105140365))

## [1.4.0](https://github.com/peppescaffidi/itera/compare/v1.3.0...v1.4.0) (2026-12-28)


### Features

* **goals:** add manual progress, markdown outcomes, partial/failed s… ([05606bc](https://github.com/peppescaffidi/itera/commit/05606bcd56ed057b8bda2e0a64fb3c118ae6b9d7))
* **goals:** add manual progress, markdown outcomes, partial/failed statuses, and detail drawer ([41f33b1](https://github.com/peppescaffidi/itera/commit/41f33b19e33956b25208ce964cdd28c2d8ced262))

## [1.3.0](https://github.com/peppescaffidi/itera/compare/v1.2.0...v1.3.0) (2026-12-28)


### Features

* **wiki:** implement autosave functionality with user preference storage ([3535bff](https://github.com/peppescaffidi/itera/commit/3535bffa29053abab7651879f16caf96457c96d6))

## [1.2.0](https://github.com/peppescaffidi/itera/compare/v1.1.2...v1.2.0) (2026-12-28)


### Features

* **weekly-review:** support past weekly reviews, editing history, an… ([a3355ff](https://github.com/peppescaffidi/itera/commit/a3355ff38cfbf39c29393f496c63e46d871e73f1))
* **weekly-review:** support past weekly reviews, editing history, and goal notes ([bd1211e](https://github.com/peppescaffidi/itera/commit/bd1211ee0950470251cedd4887c29f6b16401e4b))

## [1.1.2](https://github.com/peppescaffidi/itera/compare/v1.1.1...v1.1.2) (2026-12-24)


### Bug Fixes

* **quick-add:** support multi-word project tags and contextual view d… ([2fc729b](https://github.com/peppescaffidi/itera/commit/2fc729b63b921e97200c351a707b2bfe81ee16b4))
* **quick-add:** support multi-word project tags and contextual view defaults ([cec61bd](https://github.com/peppescaffidi/itera/commit/cec61bdf8f3e582fb353401ec9627470fd1fada0))

## [1.1.1](https://github.com/peppescaffidi/itera/compare/v1.1.0...v1.1.1) (2026-12-24)


### Bug Fixes

* **ci:** evaluate inputs.release_tag instead of workflow_call in docker-publish ([67809a9](https://github.com/peppescaffidi/itera/commit/67809a9f433df17457023ca9619f5ad04c744408))

## [1.1.0](https://github.com/peppescaffidi/itera/compare/v1.0.0...v1.1.0) (2026-12-24)


### Features

* initial Itera Community Core release ([64ed5be](https://github.com/peppescaffidi/itera/commit/64ed5be652c4e1432c8fafc1e9d1edbc85adb2f4))

## 1.0.0 (2026-12-24)

### Features

* Initial release of **Itera Community Core** — Personal Life OS & Productivity Workspace.
* GTD tasks, projects, areas, weekly reviews, goals, and annual/quarterly planning.
* Habit tracker with streaks, freezes, and adherence history.
* Apple Health, leisure library, and places / location visits tracking.
* Obsidian-style Markdown wiki with `[[wikilinks]]` and backlinks.
* BYOK AI assistant (Ollama, OpenAI, Anthropic, Gemini) and Streamable HTTP MCP server.
* Single-container all-in-one Docker image (`Dockerfile.allinone`) and Docker Compose stack.
