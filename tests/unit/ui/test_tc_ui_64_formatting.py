"""TC-UI-64, the formatting helpers (FR-UI-70), story T8 (#1087).

Test plan `docs/design/console_visual_test_plan.md` §3.2 gives the unit table verbatim:
money to the cent with the sub-cent floor, dates in one order in the browser's time zone,
and counts agreeing with their noun. The oracle is the plan's own table, with its boundary
values — `0.004` is under a cent ("< $0.01"), `0.005` rounds up ("$0.01"), and the date is
checked in two zones so a UTC-only formatter cannot pass.

`MoneyText` / `DateText` / `Plural` are the JSX wrappers over `formatMoney` / `formatDate` /
`plural`; this file pins the helpers' exact strings, and the browser census
(`tests/browser/spa/test_tc_ui_60_64_kit.py`, TC-UI-64) pins what the components render.

Not written ahead: #1058 shipped the helpers. One case is red by measurement, not by design:
`formatMoney` places the cents but does not group thousands, so `formatMoney(1234.5)` reads
"$1234.50" where the plan's table says "$1,234.50". That case carries `writtenahead` with the
registry's self-probe; the rest are green.
"""

from __future__ import annotations

import pytest

from tests.support import ts_module

MODULE = "components/ui/format.tsx"


def _values(calls: list[tuple[str, list[object]]],
            env: dict[str, str] | None = None) -> list[object]:
    return [entry["value"] for entry in ts_module.call(MODULE, calls, env=env)]


def test_tc_ui_64_money_rounds_to_the_cent_and_floors_a_sub_cent_cost():
    values = _values([
        ("formatMoney", [0]),
        ("formatMoney", [0.004]),
        ("formatMoney", [0.005]),
        ("formatMoney", [0.35]),
    ])
    assert values == ["$0.00", "< $0.01", "$0.01", "$0.35"], values


@pytest.mark.writtenahead
def test_tc_ui_64_money_groups_thousands():
    """The plan's `MoneyText(1234.5)` row: "$1,234.50". `formatMoney` rounds and places the
    cents but does not group thousands, so a four-figure cost reads "$1234.50".

    Red by design until the money formatter groups its integer part; registered in
    `WRITTEN_AHEAD_BLOCKERS` (`#1087 money grouping`), whose probe is this case itself."""
    values = _values([("formatMoney", [1234.5])])
    assert values == ["$1,234.50"], values


def test_tc_ui_64_the_money_boundary_is_exact_at_a_half_cent():
    """The plan's two boundary calls, plus the two values just beside each so a formatter
    that floors everywhere (or rounds everywhere) cannot slip through."""
    values = _values([
        ("formatMoney", [0.0049]),
        ("formatMoney", [0.004999]),
        ("formatMoney", [0.0050001]),
        ("formatMoney", [0.01]),
    ])
    assert values == ["< $0.01", "< $0.01", "$0.01", "$0.01"], values


def test_tc_ui_64_a_date_reads_day_month_year_in_the_browser_time_zone():
    # 20:38 UTC is 20:38 in London in December; Kolkata is +05:30, so the same instant is
    # 02:08 on 10 December. A UTC-only formatter passes the first and fails the second.
    london = _values([("formatDate", ["2026-12-09T20:38:57Z"])],
                     env={"TZ": "Europe/London"})
    kolkata = _values([("formatDate", ["2026-12-09T20:38:57Z"])],
                      env={"TZ": "Asia/Kolkata"})
    assert london == ["9 Dec 2026, 20:38"], london
    assert kolkata == ["10 Dec 2026, 02:08"], kolkata


def test_tc_ui_64_a_count_agrees_with_its_noun():
    values = _values([
        ("plural", [0, "point"]),
        ("plural", [1, "point"]),
        ("plural", [2, "point"]),
    ])
    assert values == ["0 points", "1 point", "2 points"], values


def test_tc_ui_64_the_components_render_the_helpers_string():
    """The plan's table names the components. `MoneyText`/`Plural` are rendered to static
    HTML and compared on their text, so a wrapper that renders the wrong string fails even
    when the helper behind it is right."""
    html = [entry["value"] for entry in ts_module.call(MODULE, [
        ("MoneyText", [{"amount": 0}]),
        ("MoneyText", [{"amount": 0.004}]),
        ("Plural", [{"count": 2, "noun": "point"}]),
    ], render=True)]
    assert ">$0.00<" in html[0] and 'class="money"' in html[0], html[0]
    # React escapes the "<" in the text.
    assert ">&lt; $0.01<" in html[1], html[1]
    assert html[2] == "2 points", html[2]


def test_tc_ui_64_datetext_renders_the_zoned_date():
    html = [entry["value"] for entry in ts_module.call(MODULE, [
        ("DateText", [{"value": "2026-12-09T20:38:57Z"}]),
    ], env={"TZ": "Europe/London"}, render=True)]
    assert ">9 Dec 2026, 20:38<" in html[0], html[0]
    assert 'dateTime="2026-12-09T20:38:57Z"' in html[0], html[0]


def test_tc_ui_64_zero_and_one_are_the_only_singular_boundary():
    """The table implies a third case: only exactly 1 is singular. A formatter that treats
    0 (or "at most 1") as singular reads "0 point"."""
    values = _values([("plural", [0, "answer"]), ("plural", [1, "answer"]),
                      ("plural", [3, "answer"])])
    assert values == ["0 answers", "1 answer", "3 answers"], values
