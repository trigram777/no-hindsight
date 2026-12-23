import pytest
import toy

from nohindsight import Task, dates


def written(tmp_path, data):
    folder = toy.write(tmp_path / "task", toy.world()[:3])
    (folder / "data.csv").write_text(data)
    return folder


def test_text_columns_are_scrubbed_and_date_columns_shifted(tmp_path):
    folder = written(
        tmp_path,
        "date,reading,move,note,asof\n2026-10-14,1,2.5,CPI for September 2026,2026-10-13\n",
    )
    [row] = Task.load(folder).shifted(1040)
    assert row == {
        "date": dates.shift("2026-10-14", 1040),
        "reading": 1.0,
        "move": 2.5,
        "note": "CPI for [date]",
        "asof": dates.shift("2026-10-13", 1040),
    }


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("date,reading,move\n", "needs rows"),
        ("day,reading,move\n2026-01-05,1,1\n", "date column"),
        ("date,reading,move\n2026-01-06,1,1\n2026-01-05,1,1\n", "oldest first"),
        ("date,reading,move\n2026-01-05,1,1\n2026-01-05,1,1\n", "one row per date"),
        ("date,move\n2026-01-05,1\n", "KNOWN names"),
        ("date,reading,move\n2026-01-05,nan,1\n", "finite"),
    ],
)
def test_bad_data_is_refused(tmp_path, data, message):
    with pytest.raises(ValueError, match=message):
        Task.load(written(tmp_path, data))
