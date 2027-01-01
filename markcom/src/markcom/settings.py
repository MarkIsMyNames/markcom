import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from markcom.config import StrictModel, load_config

logger: logging.Logger = logging.getLogger(__name__)

JSON_INDENT: int = 2


class SettingsStore[TSettings: StrictModel]:
    def __init__(self, path: Path, model: type[TSettings]) -> None:
        self._path: Path = path
        self._model: type[TSettings] = model

    def load(self) -> TSettings:
        return load_config(self._path, self._model)

    def save(self, settings: TSettings) -> None:
        content: str = settings.model_dump_json(indent=JSON_INDENT)
        # model_copy skips validation, and load would reject the file
        _ = self._model.model_validate_json(content)
        # same folder, so the rename stays on one filesystem and is atomic
        with TemporaryDirectory(dir=self._path.parent, prefix=f".{self._path.name}-") as folder:
            written: Path = Path(folder) / self._path.name
            _ = written.write_bytes(content.encode())
            _ = written.replace(self._path)
        logger.info("saved %s", self._path)
