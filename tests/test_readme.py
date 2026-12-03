import re
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_capability_map_points_at_real_code():
    rows = [line.split("|") for line in (ROOT / "README.md").read_text().splitlines() if re.match(r"\| .+\(L\d+-L\d+\)", line)]
    assert len(rows) >= 9
    for row in rows:
        cited = ""
        for path, start, end in re.findall(r"`([^`]+)` \(L(\d+)-L(\d+)\)", row[3]):
            lines = (ROOT / path).read_text().splitlines()
            assert int(end) <= len(lines), f"{path} has only {len(lines)} lines"
            cited += "\n".join(lines[int(start) - 1:int(end)]) + "\n"
        for name in re.findall(r"`(\w+)`", row[4]):
            assert re.search(rf"^\s*(def|class) {name}\b", cited, re.M), f"{name} is not defined in the lines cited for {row[1].strip()}"
