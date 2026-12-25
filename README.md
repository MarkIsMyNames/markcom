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
| `markcom.secrets` | `BaseSecrets`, `NoSecrets` | none | Base for secrets. Each field comes from its upper-case variable: the environment first, then the `.env` beside `config.json`. `NoSecrets` reads none and ignores `.env`. | `class AppSecrets(BaseSecrets): api_token: SecretStr` |
| `markcom.kconfig` | `render_kconfig_defaults`, `write_kconfig_defaults`, `KconfigNameClashError`, `UnprintableValueError` | none | Turns loaded config and secrets models into ESP-IDF Kconfig defaults, `CONFIG_<prefix><FIELD>=<value>` per field. Nested models flatten with `_`; `int` is written bare, `bool` as `=y` or `# CONFIG_… is not set`, `str`, `SecretStr` and string enums quoted. Leaves out `BaseAppConfig` keys such as `log_level`. Raises `TypeError` for other types `UnprintableValueError` for an unprintable character in a string (never showing the value), and `KconfigNameClashError` for two fields with one name; both are `ValueError`s. The file is written only once every value has passed. | `write_kconfig_defaults(Path("sdkconfig.defaults.local"), "ROCKET_", [config, secrets])` |
| `markcom.critical` | `check_project` | `critical` | Checks a project against NASA/JPL's Power of Ten rules from a Python test, set by its `critical.json`, in C, C++ and Rust; C also gets MISRA C:2012 and a house style. Returns findings keyed by check, `{}` when clean. See [markcom.critical](#markcomcritical). | `assert check_project(Path(__file__).parent / "critical.json") == {}` |
| `markcom.commands` | `CommandRunner`, `SubprocessRunner`, `BackgroundProcess`, `CommandResult`, `CommandFailedError`, `RunnerFactory` | none | Runs programs from argument lists, never through a shell. Starts only the programs it was built with (else `PermissionError`), finds them on its given environment's `PATH`, and passes the child only that environment. `run` returns the `CompletedProcess` with stdout and stderr and never raises on a non-zero exit; call `check_returncode()` for that, which raises `CommandFailedError` (`subprocess.CalledProcessError`). `CommandResult` and `CommandFailedError` let callers type results and catch failures without importing `subprocess`; `RunnerFactory` types a function that builds a runner for a set of programs. `run_in_background` runs a program for a `with` block, then terminates it, killing it after `stop_timeout`. | `SubprocessRunner(frozenset({"pnpm"}), {"PATH": os.environ["PATH"]}).run(["pnpm", "install", "--frozen-lockfile"])` |
| `markcom.notifier` | `FreedesktopNotifier`, `Notifier`, `Urgency` | `desktop` | Sends Linux desktop notifications over D-Bus from any thread. `send` returns at once; a failed send is logged, never raised. Give it the app's `.desktop` file ID so KDE Plasma keeps expired notifications in its history. | `FreedesktopNotifier("App", icon, "org.example.App")` |
| `markcom.tray` | `Tray`, `TrayAction`, `TrayNotifications` | `window` | Tray icon. Left click opens or closes its target; right click shows its actions and Quit. While entered, ERROR log records become notifications for `error_display_sec`, CRITICAL ones stay until dismissed, and each adds to the badge. | `with Tray(app, icon, TrayNotifications(notifier, 8), window, [TrayAction("Sync", sync)]): app.exec()` |
| `markcom.window` | `WebWindow` | `window` | Shows a web frontend in its own QtWebEngine window, as the tray's target. Each open starts a new process and shows the window once the page loads or fails; each close ends it, freeing its memory. Keeps size and maximised state in `~/.config/markcom/<title>.conf`; keeps no cookies or site storage; downloads nothing. The extra pulls in Qt and WebEngine, about 260 MB on Linux. | `WebWindow("App", url, icon)` |
| `markcom.own_origin` | `OwnOriginOnly` | `web` | ASGI middleware for a loopback server. Refuses any request or websocket whose Host, or Origin if present, isn't the server's own address and port. This stops DNS rebinding and cross-origin websockets. | `OwnOriginOnly(app, IPv4Address("127.0.0.1"), 8080)` |
| `markcom.ui_server` | `UiServer` | `nicegui` | Serves a NiceGUI UI behind `OwnOriginOnly` on its own thread, leaving the main thread to the tray and window. | `with UiServer(root, "App", IPv4Address("127.0.0.1"), 8080): app.exec()` |
| `markcom.page_refresh` | `keep_current`, `announce` | `nicegui` | `keep_current` draws a page's body and redraws it when an announced change alters what it shows. `announce` is safe from any thread. | `refresh = keep_current(read, body, changed)` |

#### markcom.critical

Each file's ending picks its language, so one project may mix several; `.h` is read as C, so give C++ headers `.hpp`. A glob matching no file, a file in another language and a file SafeLint can't read all raise. Inline `nosafe` suppressions still count as findings.

All three languages get the same general checks. They cover rules 1 to 9 as far as reading the source allows, so a clean result isn't proof of compliance; rule 10 (all warnings on) is left to your compiler and linters.

| Power of Ten rule | How it is checked |
|---|---|
| 1. Simple control flow | `safelint`: no function calling itself, `goto` or `setjmp`; capped nesting and complexity. `indirect_recursion`: no recursion through other functions, across all of `sources`. It can't follow calls inside Rust macros, through function pointers, or to a method whose name several types share (`x.next()`) |
| 2. Fixed loop bounds | `loop_bounds`: a counting `for` is bounded by `<` or `<=` a number or an UPPERCASE constant, a `for` over a collection counts as bounded, and `while`, `do` and endless loops are findings. Only an endless loop in a function listed in `super_loops` is excused. A loop body that changes its own counter isn't caught |
| 3. No heap after start-up | `safelint`: `malloc`'s family, `new` and `delete` in C and C++. `dynamic_calls`: the calls the project lists, which is the only heap check in Rust |
| 4. Short functions | `safelint`: at most 60 lines |
| 5. Assertions | `safelint`: at least 2 in every function |
| 6. Smallest scope | `safelint`: no mutable globals in C and C++, no needless `mut` in Rust. `mutable_statics`: no `static mut` in Rust |
| 7. Check return values and parameters | `parameter_checks`: every parameter appears in an assertion, an `if` or a Rust `match`, or is set aside with `(void)name` in C and C++ or a leading `_` in Rust. `safelint`: ignored results of the calls it knows, and unwrapped or swallowed errors. It can't see every return type, so also turn on the compiler's own check (`[[nodiscard]]`, Rust's `must_use`) |
| 8. Simple preprocessor | `safelint`: no conditional compilation or complex macros in C and C++ |
| 9. Restricted pointers | `safelint`: one level of pointers and no function pointers in C and C++, no dangerous casts in C++, no undocumented `unsafe` in Rust |

`safelint` also reports parse errors and SafeLint's side-effect rules, and `stale_allowlist` and `stale_deviation` report entries that excuse nothing. `assert`, `assert_eq`, `assert_ne` and their `debug_` forms count as assertions, plus the project's `assertion_names`.

C's extras, in `critical/c`:

- `cppcheck`: every cppcheck warning, including every rule its MISRA addon has and syntax errors. It reads each source's include paths and defines from the build's `compile_commands.json`, and reports findings only in `sources`.
- `banned_calls`: no `strcmp`, `strcpy`, `strcat`, `strlen`, `sprintf`, `vsprintf`, `gets`, `atoi` or `atol`.
- `preprocessor`: include guards `#ifndef X_H` / `#define X_H`, and otherwise only `#include` and `#define NAME value`.
- `pointers`: no casts to double or function pointers, and no function addresses outside `callbacks`.
- Assertions are only `CHECK` and the project's `assertion_names`. The one function-like macro allowed is `#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))` in `safe_assert.h`.

To give another language extras, add a package beside `critical/c` with a `LanguageExtras` subclass and add an instance to `extras` in `check_project`; a new language also goes in `languages` in `critical/config.json`.

#### critical.json

Every key is required, except that only C needs `compile_commands`. Globs, and the paths in findings, are relative to the folder holding the file, and may climb out of it (`../firmware/**/*.c`).

| Key | What it sets |
|---|---|
| `sources` | Globs for the sources and headers (`components/**/*.c`, `src/**/*.rs`) |
| `exclude` | Globs taken back out of `sources`, such as tests and vendored code (`**/*_test.c`) |
| `compile_commands` | The build's `compile_commands.json` (CMake's `CMAKE_EXPORT_COMPILE_COMMANDS`, ESP-IDF's build folder); build before checking |
| `dynamic_calls` | Library calls that allocate when they create an object, such as FreeRTOS's `xTaskCreate` or Rust's `Vec::new`, banned everywhere |
| `assertion_names` | Assertions counted besides the built-in ones, such as FreeRTOS's `configASSERT` |
| `allowlists` | `super_loops`, `callbacks` (functions whose address may be taken) and `assertion_exempt` as function names; `globals` as `file:name`. An entry that excuses no finding is reported under `stale_allowlist` |
| `deviations` | MISRA-style deviation records: each has a `rule` (a cppcheck id such as `misra-c2012-8.7`, a SafeLint rule such as `side_effects`, or `indirect_recursion`, which goes by the file its finding names), a `files` glob and the `reason`. Findings it covers are dropped; one that covers nothing is reported under `stale_deviation` |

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
| `@markcom/web-config/eslint` | `createEslintConfig` | Flat ESLint config: strict type-checked TypeScript, React, hooks, accessibility, i18next, security, SonarJS and Storybook rules, with Prettier's formatting rules off. | `export default createEslintConfig({ tsconfigRootDir: import.meta.dirname })` |
| `@markcom/web-config/prettier` | default | Prettier settings. | `"prettier": "@markcom/web-config/prettier"` in `package.json` |
| `@markcom/web-config/tsconfig.json` | none | Strictest TypeScript settings to extend. | `"extends": "@markcom/web-config/tsconfig.json"` |
| `@markcom/web-config/vitest` | `coverageGate` | Vitest `test.coverage`: V8 coverage that fails below 85% for lines, branches, functions and statements. | `coverage: coverageGate({ include: ['src/**'], exclude: ['src/**/*.stories.tsx'] })` |
| `@markcom/web-config/playwright` | `createPlaywrightConfig` | Playwright config with two Desktop Chrome projects: `visual` against the built Storybook on port 6006 and `e2e` against `vite preview` on port 4173. Serves `storybook-static` itself; `test.only` fails in CI. | `export default createPlaywrightConfig()` |
| `@markcom/web-config/story-screenshots` | `testStoryScreenshots` | Playwright test that screenshots every Storybook story, full page, against its baseline in `visual/__snapshots__`. | `testStoryScreenshots()` in `visual/stories.spec.ts` |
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
| `pnpm run audit` | Dependency audit (pnpm audit) |
| `cmake -S . -B build -DCMAKE_C_FLAGS=--coverage -DCMAKE_EXPORT_COMPILE_COMMANDS=ON && cmake --build build` | Builds markcom-c and its Unity tests with coverage |
| `ctest --test-dir build --output-on-failure` | Unity tests |
| `gcovr --root . --filter src/ --fail-under-line 85 build` | Coverage gate (gcovr) |
| `clang-tidy -p build --quiet src/*.c test/*.c` | Lint (clang-tidy) |
