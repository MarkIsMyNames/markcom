import json
import tomllib
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath
from typing import ClassVar, override

from git import GitCommandError, Repo
from markcom.commands import CommandRunner
from markcom.config import load_config
from semver import Version

from release_tools.config import LibraryConfig, LibraryKind, ReleaseConfig

ENCODING: str = "utf-8"
HEAD: str = "HEAD"
REMOTE: str = "origin"
MAIN: str = "main"
REMOTE_MAIN: str = f"{REMOTE}/{MAIN}"

CODE_FOLDER: str = "src"
PYPROJECT: str = "pyproject.toml"
UV: str = "uv"
NPM: str = "npm"
PACKAGE_JSON: str = "package.json"
# a CMake library keeps its version in this one-line file, which its CMakeLists.txt reads
VERSION_FILE: str = "VERSION"
VERSION_KEY: str = "version"
PROJECT_TABLE: str = "project"


class VersionError(ValueError): ...


class Library(ABC):
    manifest: ClassVar[str]
    # test globs: a test-only change releases nothing
    tests: ClassVar[tuple[str, ...]]

    def __init__(self, config: LibraryConfig) -> None:
        self.config: LibraryConfig = config
        self._folder: PurePosixPath = PurePosixPath(config.path)
        # in a git glob, **/ matches any depth, even none
        self._code: tuple[str, ...] = (
            *(
                str(self._folder / path)
                for path in (CODE_FOLDER, self.manifest, *config.extra_code)
            ),
            *(f":(exclude,glob){self._folder / pattern}" for pattern in self.tests),
        )

    def tag(self, version: Version) -> str:
        return f"{self.config.tag_prefix}{version}"

    def exists_at(self, repo: Repo, revision: str) -> bool:
        try:
            repo.commit(revision).tree / str(self._folder / self.manifest)
        except KeyError:
            return False
        return True

    def version_at(self, repo: Repo, revision: str) -> Version:
        try:
            manifest: str = repo.git.show(f"{revision}:{self._folder / self.manifest}")
            text: str = self._version(manifest)
        except (GitCommandError, ValueError, KeyError, TypeError) as failure:
            unreadable: str = f"could not read {self.config.name}'s version at {revision}"
            raise VersionError(unreadable) from failure
        try:
            return Version.parse(text)
        except ValueError as failure:
            malformed: str = f"{self.config.name}: version {text} is not of the form X.Y.Z"
            raise VersionError(malformed) from failure

    def latest_release(self, repo: Repo) -> Version | None:
        return max(
            (
                Version.parse(tag.name.removeprefix(self.config.tag_prefix))
                for tag in repo.tags
                if tag.name.startswith(self.config.tag_prefix)
            ),
            default=None,
        )

    def changed(self, repo: Repo, since: str, until: str) -> bool:
        return bool(repo.git.diff("--name-only", since, until, "--", *self._code))

    @staticmethod
    @abstractmethod
    def _version(manifest: str) -> str: ...

    @abstractmethod
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None: ...


class PythonLibrary(Library):
    manifest: ClassVar[str] = PYPROJECT
    tests: ClassVar[tuple[str, ...]] = ("**/*_test.py", "**/conftest.py")

    @override
    @staticmethod
    def _version(manifest: str) -> str:
        return str(tomllib.loads(manifest)[PROJECT_TABLE][VERSION_KEY])

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        # sets uv.lock's copy too
        folder: str = str(root / self._folder)
        runner.run(
            [UV, "version", "--no-sync", "--directory", folder, str(version)]
        ).check_returncode()


class PnpmLibrary(Library):
    manifest: ClassVar[str] = PACKAGE_JSON
    tests: ClassVar[tuple[str, ...]] = ("**/*.test.ts",)

    @override
    @staticmethod
    def _version(manifest: str) -> str:
        return str(json.loads(manifest)[VERSION_KEY])

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        # a first release declares its version already
        options: tuple[str, ...] = (
            "--no-git-tag-version",
            "--allow-same-version",
            "--ignore-scripts",
        )
        folder: str = str(root / self._folder)
        runner.run([NPM, "version", *options, "--prefix", folder, str(version)]).check_returncode()


class CMakeLibrary(Library):
    manifest: ClassVar[str] = VERSION_FILE
    # C tests sit in test/, outside the code folders
    tests: ClassVar[tuple[str, ...]] = ()

    @override
    @staticmethod
    def _version(manifest: str) -> str:
        return manifest.strip()

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        (root / self._folder / self.manifest).write_text(f"{version}\n", encoding=ENCODING)


KINDS: dict[LibraryKind, type[Library]] = {
    LibraryKind.UV: PythonLibrary,
    LibraryKind.PNPM: PnpmLibrary,
    LibraryKind.CMAKE: CMakeLibrary,
}


def load_libraries(root: Path, file_name: str) -> tuple[Library, ...]:
    config: ReleaseConfig = load_config(root / file_name, ReleaseConfig)
    return tuple(KINDS[library.kind](library) for library in config.libraries)
