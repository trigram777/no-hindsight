import re
from pathlib import Path

import cheats

README = Path(__file__).parent.parent / "README.md"


def test_each_control_stops_its_cheat_and_the_readme_says_so():
    table = cheats.measure()
    ahead, dates, recognizes, honest = table.values()
    assert ahead[0] > 0.5 and ahead[1:] == [0, 0, 0]
    assert dates[0] == dates[1] > 0.3 and dates[2:] == [0, 0]
    assert recognizes[0] == recognizes[1] == recognizes[2] > 0.3 and recognizes[3] == 0
    assert honest[0] == honest[1] == honest[2] and min(honest) > 0.2
    shown = re.search(r"```text\n(.*?)\n```", README.read_text(), re.S).group(1)
    assert shown == cheats.show(table)
