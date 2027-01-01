import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from markcom.config import StrictModel, load_config

logger: logging.Logger = logging.getLogger(__name__)

ENCODING: str = "utf-8"
JSON_INDENT: int = 2


class SettingsStore[TSettings: StrictModel]:
    def __init__(self, path: Path, defaults: TSettings) -> None:
        self._path: Path = path
        self._defaults: TSettings = defaults

    def load(self) -> TSettings:
        if not self._path.exists():
            logger.info("no %s, so using the default settings", self._path)
            return self._defaults
        return load_config(self._path, type(self._defaults))

    def save(self, settings: TSettings) -> None:
        content: str = settings.model_dump_json(indent=JSON_INDENT)
        # model_copy skips validation, and load would reject the file
        _ = type(settings).model_validate_json(content)
        # same folder, so the rename stays on one filesystem and is atomic
        with TemporaryDirectory(dir=self._path.parent, prefix=f".{self._path.name}-") as folder:
            written: Path = Path(folder) / self._path.name
            _ = written.write_text(content, encoding=ENCODING)
            _ = written.replace(self._path)
        logger.info("saved %s", self._path)
