import logging
import shutil
from enum import StrEnum
from pathlib import Path

from fastapi import UploadFile

logger: logging.Logger = logging.getLogger(__name__)


class UploadRefusal(StrEnum):
    TOO_BIG = "too_big"
    WRONG_TYPE = "wrong_type"


class UploadRefusedError(Exception):
    def __init__(self, reason: UploadRefusal) -> None:
        super().__init__(reason)
        self.reason: UploadRefusal = reason


def save_upload(file: UploadFile, folder: Path, suffix: str, max_bytes: int) -> Path:
    # .name drops any folders, so a crafted name can't leave the folder
    path: Path = folder / Path(file.filename or "").name
    if path.suffix != suffix:
        raise UploadRefusedError(UploadRefusal.WRONG_TYPE)
    if file.size is None or file.size > max_bytes:
        raise UploadRefusedError(UploadRefusal.TOO_BIG)
    with path.open("wb") as saved:
        shutil.copyfileobj(file.file, saved)
    logger.info("saved the upload %s", path)
    return path
