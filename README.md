# markcom

Shared code for my projects: `markcom` for Python, `@markcom/i18n` and `@markcom/web-config` for TypeScript, `markcom-c` for embedded C, plus the release tool and CI workflows my other repositories call.

## Requirements

- Python 3.13 or later, with uv, for `markcom` and `release-tools`
- Node.js 24 or later, with pnpm 10.16 or later, for `@markcom/i18n` and `@markcom/web-config`
- On Linux, a D-Bus session with a notification service, for `markcom[desktop]` notifications
- pre-commit, Semgrep, CMake, a C compiler, clang-tidy, gcovr, `dbus-run-session` and Playwright's Chromium (`pnpm exec playwright install chromium` in `markcom-i18n/`), to run the checks

## Quick start

Python, pinned by release tag, with uv:

```toml
[project]
dependencies = ["markcom"]

[tool.uv.sources]
markcom = { git = "https://github.com/MarkIsMyNames/markcom", subdirectory = "markcom", tag = "markcom-v<version>" }
```

TypeScript, from the npm registry, with pnpm:

```sh
pnpm add @markcom/i18n
pnpm add --save-dev @markcom/web-config
```

## Usage

### markcom

Import from each module, such as `from markcom.runner import run`. The package imports nothing, so the window process starts without pydantic.

| Module | Function or class | Extra | What it does | Example |
|---|---|---|---|---|
| `markcom.runner` | `run` | none | Loads `config.json` and secrets, sets up logging, then calls `main(config, secrets)`. A config error goes to stderr and exits with `os.EX_CONFIG`. | `run(main, Path("config.json"), AppConfig, AppSecrets)` |
| `markcom.logs` | `configure_logging` | none | Sets the log level and markcom's log format, replacing any earlier set-up. `run` calls it. | `configure_logging("INFO")` |
| `markcom.config` | `BaseAppConfig`, `ExternalModel` | none | Base for an app's `config.json` model, with `log_level`. Every field is required, unknown keys are rejected, and the model is immutable. `ExternalModel` is the base for JSON another program writes, such as an API response: unknown fields are ignored and the parsed model is immutable. | `class AppConfig(BaseAppConfig): poll_sec: int` |
| `markcom.settings` | `SettingsStore` | none | Loads and saves settings the user changes, kept apart from `config.json`. Ship the file with its starting values: `load` raises `ConfigError` when it is missing or invalid. `save` validates first, then replaces the file in one step, so a crash never leaves it half-written. Don't put secrets in it: pydantic masks them when saving. | `SettingsStore(Path("settings.json"), Settings)` |
| `markcom.config` | `LocalServerConfig`, `Port` | none | Address of a server on this computer. `Port` allows 1024 to 65535, as lower ones need root. | `server: LocalServerConfig` |
| `markcom.secrets` | `BaseSecrets`, `NoSecrets` | none | Base for secrets. Each field comes from its upper-case variable: the environment first, then the `.env` beside `config.json`. `NoSecrets` reads none and ignores `.env`. | `class AppSecrets(BaseSecrets): api_token: SecretStr` |
| `markcom.kconfig` | `render_kconfig_defaults`, `write_kconfig_defaults`, `KconfigNameClashError`, `UnprintableValueError` | none | Turns loaded config and secrets models into ESP-IDF Kconfig defaults, `CONFIG_<prefix><FIELD>=<value>` per field. Nested models flatten with `_`; `int` is written bare, `bool` as `=y` or `# CONFIG_… is not set`, `str`, `SecretStr` and string enums quoted. Leaves out `BaseAppConfig` keys such as `log_level`. Raises `TypeError` for other types `UnprintableValueError` for an unprintable character in a string (never showing the value), and `KconfigNameClashError` for two fields with one name; both are `ValueError`s. The file is written only once every value has passed. | `write_kconfig_defaults(Path("sdkconfig.defaults.local"), "ROCKET_", [config, secrets])` |
| `markcom.commands` | `CommandRunner`, `SubprocessRunner`, `CommandResult`, `CommandFailedError`, `RunnerFactory` | none | Runs programs from argument lists, never through a shell. Starts only the programs it was built with (else `PermissionError`), finds them on its given environment's `PATH`, and passes the child only that environment. `run` returns the `CompletedProcess` with stdout and stderr and never raises on a non-zero exit; call `check_returncode()` for that, which raises `CommandFailedError` (`subprocess.CalledProcessError`). `CommandResult` and `CommandFailedError` let callers type results and catch failures without importing `subprocess`; `RunnerFactory` types a function that builds a runner for a set of programs. `run_in_background` runs a program for a `with` block, then terminates it, killing it after `stop_timeout`. | `SubprocessRunner(frozenset({"pnpm"}), {"PATH": os.environ["PATH"]}).run(["pnpm", "install", "--frozen-lockfile"])` |
| `markcom.notifier` | `FreedesktopNotifier`, `Notifier`, `Urgency` | `desktop` | Sends Linux desktop notifications over D-Bus from any thread. `send` returns at once; a failed send is logged, never raised. Give it the app's `.desktop` file ID so KDE Plasma keeps expired notifications in its history. | `FreedesktopNotifier("App", icon, "org.example.App")` |
| `markcom.tray` | `Tray`, `TrayAction`, `TrayNotifications` | `window` | Tray icon. Left click opens or closes its target; right click shows its actions and Quit. While entered, ERROR log records become notifications for `error_display_sec`, CRITICAL ones stay until dismissed, and each adds to the badge. | `with Tray(app, icon, TrayNotifications(notifier, 8), window, [TrayAction("Sync", sync)]): app.exec()` |
| `markcom.window` | `WebWindow` | `window` | Shows a web frontend in its own QtWebEngine window, as the tray's target. Each open starts a new process and shows the window once the page loads or fails; each close ends it, freeing its memory. Keeps size and maximised state in `~/.config/markcom/<title>.conf`; keeps no cookies or site storage; downloads nothing. The extra pulls in Qt and WebEngine, about 260 MB on Linux. | `WebWindow("App", url, icon)` |
| `markcom.own_origin` | `OwnOriginOnly` | `web` | ASGI middleware for a loopback server. Refuses any request or websocket whose Host, or Origin if present, isn't the server's own address and port. This stops DNS rebinding and cross-origin websockets. | `OwnOriginOnly(app, IPv4Address("127.0.0.1"), 8080)` |
| `markcom.web_app` | `create_api`, `serve_with_page`, `print_openapi` | `api` | `create_api` gives a FastAPI app whose operations are named after their functions, for generated clients. `serve_with_page` serves it with its built page behind `OwnOriginOnly`, and opens the browser once it is ready; Ctrl+C stops it. `print_openapi` prints the API for a client generator such as Orval. | `serve_with_page(api, Path("page"), IPv4Address("127.0.0.1"), 8080)` |
| `markcom.uploads` | `save_upload`, `UploadRefusal`, `UploadRefusedError` | `api` | Saves an uploaded file in a folder under its own name, without any folders in that name. Refuses another suffix or a file that is too big, and keeps nothing of it. | `save_upload(file, Path("uploads"), ".csv", 10_000_000)` |
| `markcom.ui_server` | `UiServer` | `nicegui` | Serves a NiceGUI UI behind `OwnOriginOnly` on its own thread, leaving the main thread to the tray and window. | `with UiServer(root, "App", IPv4Address("127.0.0.1"), 8080): app.exec()` |
| `markcom.page_refresh` | `keep_current`, `announce` | `nicegui` | `keep_current` draws a page's body and redraws it when an announced change alters what it shows. `announce` is safe from any thread. | `refresh = keep_current(read, body, changed)` |
| `markcom.long_job` | `LongJob`, `JobRunningError` | `nicegui` | `LongJob` runs slow work on another thread, so pages stay usable. The work reports progress and failures. An app can't close until its work ends, so stop any programs the work runs in NiceGUI's `app.on_shutdown`. Bind your page's elements to its `fraction`, `is_running` and `failures`. An exception ends the job as a failure. | `ui.linear_progress().bind_value_from(job, "fraction")` and `ui.button("Run", on_click=job.run)` |

### markcom-c

A static C11 library of modules for embedded projects written to the Power of Ten rules, with their Unity tests. Nothing in it is tied to one project or platform: each project supplies its fail-safe and can supply its own failure report. Every module passes `-Wall -Wextra -Werror -pedantic -Wswitch-enum -Werror=unused-result` (markcom-c's own sources only) and clang-tidy.

| Header | What it does |
|---|---|
| `safe_assert.h` | `CHECK(cond)`: on failure `check_failed` calls the project's `void check_fail_safe(void)` (close a valve, stop a motor), prints the file and line to stderr, and aborts. markcom-c ships no `check_fail_safe`, so a project that forgets its safe state fails to link. `MARKCOM_C_CHECK=none` leaves `check_failed` to the project, for a target without stdio or one that must print from a critical section (ESP-IDF's `esp_rom_printf`) |
| `ring.h` | Fixed-capacity ring over caller storage (`uint8_t storage[cap * sizeof(T)]`, capacity 1 to `RING_MAX_CAPACITY`, `UINT16_MAX`): `ring_init` (which also sets what a full ring does: `RING_FULL_DROP_OLDEST` or `RING_FULL_REJECT`), `ring_push` (returns `RING_PUSHED`, `RING_PUSHED_DROPPING_OLDEST` or `RING_REJECTED`), `ring_pop` |
| `ring_lock.h` | `ring_lock` and `ring_unlock`, which the project defines: `ring.c` holds the lock briefly around every push and pop. A spinlock or critical section on an RTOS, empty functions in single-threaded code; markcom-c ships none |
| `bitpack.h` | Bit fields of 1 to 32 bits over a caller buffer of up to `BITPACK_MAX_BYTES` (`UINT16_MAX`): `bit_writer_init`, `bit_write`, `bit_reader_init`, `bit_read` |
| `crc16.h` | `crc16_ccitt_false(data, len)`, up to `CRC16_MAX_BYTES` (`UINT16_MAX`, 65535); `CHECK` any tighter limit before calling |

Its version lives in `markcom-c/VERSION`, which the release tool bumps and `CMakeLists.txt` reads. Fetch it with CMake, pinned to a release tag (the shared Renovate preset bumps the tag), and link `markcom_c`:

```cmake
include(FetchContent)
FetchContent_Declare(markcom_c
  GIT_REPOSITORY https://github.com/MarkIsMyNames/markcom.git
  GIT_TAG markcom-c-v0.1.0
  SOURCE_SUBDIR markcom-c)
FetchContent_MakeAvailable(markcom_c)
target_link_libraries(app PRIVATE markcom_c)
```

In an ESP-IDF component, link it to `${COMPONENT_LIB}` instead; IDF's toolchain builds it like any other CMake library.

### @markcom/i18n

Each entry point is a separate import, so a site loads only what it uses. Types take the site's language codes (`Lang`) and locale file shape (`Locale`).

| Import | Export | What it does | Example |
|---|---|---|---|
| `@markcom/i18n` | `LocaleSet` | A site's languages and their locale files; the default locale holds the full key set. `detectLang` picks the best supported language from the browser's preferences, else the default. `localeFor` throws for an unknown language. `isLocaleKey` is true for a key of the default locale. | `new LocaleSet({ en, ga }, 'en')` |
| `@markcom/i18n` | `lookupString`, `leafKeys`, `flattenLocale` | Read a locale by dotted key path. `lookupString` throws if the key is missing or not a string. | `lookupString(en, 'home.title')` |
| `@markcom/i18n/i18next` | `createI18n` | Returns a ready i18next instance for React, serving every locale and starting in the default language. | `const i18n = await createI18n(locales)` |
| `@markcom/i18n/vite` | `localeHtmlPlugin` | Vite plugin. Fills `{{t:key}}` placeholders in `index.html` from the default locale and `{{name}}` ones from `values`, HTML-escaped; `{{lang}}` is the default language. Stops `vite` and `vite build` when a locale file is incomplete, a placeholder has no value, or `index.html` has text or colours outside placeholders. | `localeHtmlPlugin({ locales, values: new Map([['themeColour', '#123456']]) })` |
| `@markcom/i18n/react-router` | `languageRoutes` | The `/<lang>/` route. A supported language switches i18next and `<html lang>` before rendering; a missing or unsupported one redirects to the detected language. | `languageRoutes({ locales, i18n, rootPath: '/', preferredLanguages: () => navigator.languages, documentElement: document.documentElement, layout: Layout, children })` |
| `@markcom/i18n/vitest-setup` | none | Vitest setup file in which `t()` returns each key unchanged, so tests assert keys, not wording. | `setupFiles: ['@markcom/i18n/vitest-setup']` |

### @markcom/web-config

| Import | Export | What it does | Example |
|---|---|---|---|
| `@markcom/web-config/eslint` | `createEslintConfig` | Flat ESLint config: strict type-checked TypeScript, React, hooks, accessibility, i18next, security, SonarJS and Storybook rules, with Prettier's formatting rules off. Tests also get the Vitest, Testing Library, jest-dom and Playwright rules. | `export default createEslintConfig({ tsconfigRootDir: import.meta.dirname })` |
| `@markcom/web-config/prettier` | default | Prettier settings. | `"prettier": "@markcom/web-config/prettier"` in `package.json` |
| `@markcom/web-config/tsconfig.json` | none | Strictest TypeScript settings to extend. | `"extends": "@markcom/web-config/tsconfig.json"` |
| `@markcom/web-config/vitest` | `coverageGate` | Vitest `test.coverage`: V8 coverage that fails below 85% for lines, branches, functions and statements. | `coverage: coverageGate({ include: ['src/**'], exclude: ['src/**/*.stories.tsx'] })` |
| `@markcom/web-config/vitest-projects` | `createVitestProjects` | Vitest `test.projects`: `unit` in jsdom, where `t()` returns keys, and `storybook`, which runs axe on every story in Chromium, in light and dark mode. The site installs `@markcom/i18n`, `@testing-library/jest-dom`, `jsdom`, `@storybook/addon-vitest` and `@vitest/browser-playwright`. | `projects: createVitestProjects()` |
| `@markcom/web-config/vite` | `createApiServer` | Vite's `server`, forwarding API requests to a running server that accepts only its own page, such as one behind markcom's `OwnOriginOnly`. It vouches for the development page and no other website. | `server: createApiServer({ apiPath: '/api', serverUrl: 'http://127.0.0.1:8080', pagePort: 5173 })` |
| `@markcom/web-config/playwright` | `createPlaywrightConfig` | Playwright config with two Desktop Chrome projects: `visual`, which screenshots every story of the built Storybook on port 6006 against its baseline in `visual/__snapshots__`, in light and dark mode if the site has both, and `e2e` against `vite preview` on port 4173. Serves `storybook-static` itself, and builds and serves the site too when given `SiteServer.App`, which `e2e` needs along with Vite 8.4 or later; `test.only` fails in CI. | `export default createPlaywrightConfig([SiteServer.Storybook, SiteServer.App])` |
| `@markcom/web-config/color-scheme` | `colorSchemeRoutes` | React Router routes that put light and dark mode in the address, such as `/en/dark`; one without a mode gets the browser's. Colours use CSS `light-dark()`, which needs `build.cssTarget` set to browsers that have it. | `languageRoutes({ …, layout: null, children: colorSchemeRoutes({ Component: Layout, children }) })` |
| `@markcom/web-config/storybook` | `createStorybookConfig` | Storybook config for `src/**/*.stories.tsx` with the a11y, Vitest and pseudo-states addons, telemetry off and the backgrounds toolbar off. | `export default createStorybookConfig() satisfies StorybookConfig` |

## Commands

Run the `uv` commands in `markcom/` and `release-tools/`, the `pnpm` commands in `markcom-i18n/` and `markcom-web-config/`, and the C commands in `markcom-c/`.

| Command | What it does |
|---|---|
| `pre-commit install` | Runs every check below, plus Gitleaks and Semgrep, before each commit; needed once in every clone |
| `pre-commit run --all-files` | Runs every check now, as CI does apart from the version check |
| `uv run pytest -q` | Unit tests with an 85% coverage gate (pytest) |
| `dbus-run-session -- uv run pytest e2e --no-cov -q` | Notification end-to-end tests on a private D-Bus session (pytest; markcom only) |
| `uv run ruff check .` | Lint (Ruff) |
| `uv run ruff format --check .` | Format check (Ruff) |
| `uv run mypy src` | Type check (mypy) |
| `uv run bandit -q -r src -c pyproject.toml` | Security scan (Bandit) |
| `uv lock --check` | Checks that `uv.lock` matches `pyproject.toml` |
| `uv run pip-audit --skip-editable` | Dependency audit (pip-audit) |
| `pnpm install --frozen-lockfile` | Installs exactly what `pnpm-lock.yaml` holds; pnpm takes only versions at least 7 days old and runs no install scripts |
| `pnpm test` | Unit tests with an 85% coverage gate (Vitest) |
| `pnpm run test:e2e` | Routing end-to-end tests on a small test site (Playwright; markcom-i18n only) |
| `pnpm run lint` | Lint, with security rules (ESLint) |
| `pnpm run format:check` | Format check (Prettier) |
| `pnpm run typecheck` | Type check (tsc) |
| `pnpm run check:package` | Checks the built npm package's exports and types; run `pnpm run build` first (publint, Are the Types Wrong) |
| `pnpm run audit` | Dependency audit (pnpm audit) |
| `cmake -S . -B build -DCMAKE_C_FLAGS=--coverage -DCMAKE_EXPORT_COMPILE_COMMANDS=ON && cmake --build build` | Builds markcom-c and its Unity tests with coverage |
| `ctest --test-dir build --output-on-failure` | Unity tests |
| `gcovr --root . --filter src/ --fail-under-line 85 build` | Coverage gate (gcovr) |
| `clang-tidy -p build --quiet src/*.c test/*.c` | Lint (clang-tidy) |
