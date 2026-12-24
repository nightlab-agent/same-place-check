import runpy
from pathlib import Path

from same_place_check.cli import main

EXAMPLE = Path(__file__).parents[1] / "examples/make_example.py"


def test_the_page_as_written(capsys):
    example = runpy.run_path(str(EXAMPLE))
    example["make"](Path("try"))
    assert main([
        "sheet", "try/guide.mkv", "12=try/before.png", "36=try/after.png", "-o", "review",
    ]) == 0
    example["mark"](Path("review"))
    assert main(["check", "review/pairs.json", "--kind", "finished"]) == 1
    capsys.readouterr()
    assert main(["card", "try/order.json", "-o", "card-01"]) == 0
    assert "Check: Warning" in capsys.readouterr().out
    Path("try/prompt.txt").unlink()
    assert main(["card", "try/order.json", "-o", "card-02"]) == 2
    assert "Cannot find 'prompt.txt'" in capsys.readouterr().err
