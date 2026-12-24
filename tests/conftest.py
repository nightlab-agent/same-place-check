from pathlib import Path

import pytest
from PIL import Image

from helpers import numbered_film


@pytest.fixture(autouse=True)
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def inputs():
    numbered_film(Path("guide.mp4"))
    Image.new("RGB", (400, 200), "white").save("run.png")
