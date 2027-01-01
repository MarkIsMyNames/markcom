import json
import tomllib
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath
from typing import Annotated, ClassVar, Literal, override

from git import GitCommandError, Repo
from markcom.commands import CommandRunner
from markcom.config import StrictModel
from pydantic import Field
from semver import Version

ENCODING: str = "utf-8"
HEAD: str = "HEAD"
REMOTE: str = "origin"
MAIN: str = "main"
REMOTE_MAIN: str = f"{REMOTE}/{MAIN}"

CODE_FOLDER: str = "src"
UV: str = "uv"
NPM: str = "npm"

PROJECT_TABLE: str = "project"
# names the manifests' key, and the uv and npm command that sets it
VERSION: str = "version"


class VersionError(ValueError): ...


class Library(StrictModel, ABC):
    manifest: ClassVar[str]
    # test globs: a test-only change releases nothing
    tests: ClassVar[tuple[str, ...]]

    name: str
    path: str
    tag_prefix: str
    extra_code: tuple[str, ...]

    def tag(self, version: Version) -> str:
        return f"{self.tag_prefix}{version}"

    def exists_at(self, repo: Repo, revision: str) -> bool:
        return bool(repo.git.ls_tree("--name-only", revision, self._manifest_path))

    def version_at(self, repo: Repo, revision: str) -> Version:
        try:
            return Version.parse(
                self._read_version(repo.git.show(f"{revision}:{self._manifest_path}"))
            )
        except (GitCommandError, ValueError, KeyError, TypeError) as failure:
            unreadable: str = f"could not read {self.name}'s version at {revision}: {failure}"
            raise VersionError(unreadable) from failure

    def latest_release(self, repo: Repo) -> Version | None:
        return max(
            (
                Version.parse(tag.name.removeprefix(self.tag_prefix))
                for tag in repo.tags
                if tag.name.startswith(self.tag_prefix)
            ),
            default=None,
        )

    def changed(self, repo: Repo, since: str, until: str) -> bool:
        folder: PurePosixPath = PurePosixPath(self.path)
        return bool(
            repo.git.diff(
                "--name-only",
                since,
                until,
                "--",
                *(str(folder / path) for path in (CODE_FOLDER, self.manifest, *self.extra_code)),
                *(f":(exclude,glob){folder / pattern}" for pattern in self.tests),
            )
        )

    @property
    def _manifest_path(self) -> str:
        return str(PurePosixPath(self.path) / self.manifest)

    @staticmethod
    @abstractmethod
    def _read_version(manifest: str) -> str: ...

    @abstractmethod
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None: ...


class PythonLibrary(Library):
    manifest: ClassVar[str] = "pyproject.toml"
    tests: ClassVar[tuple[str, ...]] = ("**/*_test.py", "**/conftest.py")

    kind: Literal["uv"]

    @override
    @staticmethod
    def _read_version(manifest: str) -> str:
        return str(tomllib.loads(manifest)[PROJECT_TABLE][VERSION])

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        # sets uv.lock's copy too
        folder: str = str(root / self.path)
        runner.run(
            [UV, VERSION, "--no-sync", "--directory", folder, str(version)]
        ).check_returncode()


class PnpmLibrary(Library):
    manifest: ClassVar[str] = "package.json"
    tests: ClassVar[tuple[str, ...]] = ("**/*.test.ts",)

    kind: Literal["pnpm"]

    @override
    @staticmethod
    def _read_version(manifest: str) -> str:
        return str(json.loads(manifest)[VERSION])

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        # a first release declares its version already
        options: tuple[str, ...] = (
            "--no-git-tag-version",
            "--allow-same-version",
            "--ignore-scripts",
        )
        folder: str = str(root / self.path)
        runner.run([NPM, VERSION, *options, "--prefix", folder, str(version)]).check_returncode()


class CMakeLibrary(Library):
    # one line, which the library's CMakeLists.txt reads
    manifest: ClassVar[str] = "VERSION"
    # C tests sit in test/, outside the code folders
    tests: ClassVar[tuple[str, ...]] = ()

    kind: Literal["cmake"]

    @override
    @staticmethod
    def _read_version(manifest: str) -> str:
        return manifest.strip()

    @override
    def write_version(self, root: Path, version: Version, runner: CommandRunner) -> None:
        (root / self.path / self.manifest).write_text(f"{version}\n", encoding=ENCODING)


class ReleaseConfig(StrictModel):
    libraries: tuple[
        Annotated[PythonLibrary | PnpmLibrary | CMakeLibrary, Field(discriminator="kind")], ...
    ]
