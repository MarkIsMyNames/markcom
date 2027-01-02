from io import BytesIO

import pytest
from fastapi import UploadFile

from markcom.uploads import UploadRefusedError, save_upload


def save(folder, name="part.txt", content=b"text"):
    return save_upload(
        UploadFile(BytesIO(content), filename=name, size=len(content)), folder, ".txt", 10
    )


def test_saves_the_file(tmp_path):
    assert save(tmp_path) == tmp_path / "part.txt"
    assert (tmp_path / "part.txt").read_bytes() == b"text"


@pytest.mark.parametrize("name", ["../../part.txt", "/etc/part.txt"])
def test_a_name_with_folders_stays_in_the_folder(tmp_path, name):
    assert save(tmp_path, name) == tmp_path / "part.txt"


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        ("part.exe", b"text", "wrong_type"),
        ("", b"text", "wrong_type"),
        ("a.txt", b"x" * 11, "too_big"),
    ],
)
def test_refuses_and_does_not_keep_an_unsuitable_file(tmp_path, name, content, reason):
    with pytest.raises(UploadRefusedError) as caught:
        save(tmp_path, name, content)
    assert caught.value.reason == reason
    assert list(tmp_path.iterdir()) == []
