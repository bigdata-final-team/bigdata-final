"""기간 나누기와 두 기간 비교: 12달이 다 있는 해(연간)와 마지막 두 해의 상반기.

마지막 해(2026년)는 상반기만 있어서, 연간 비교는 12달이 다 있는 해끼리, 2026년은 상반기끼리 한다
(README "분석 흐름" ①). 02_usage와 05_age가 같이 쓴다.

    from src import periods
    use_p = periods.with_periods(usage, "대여월")   # '기간': "2022" … "2025", "2025 상반기", "2026 상반기"
    last_full, last = periods.last_years(use_p)    # (2025, 2026)
    cnt = use_p.pivot_table(index="기간", columns="연령대", values="이용건수", aggfunc="sum", observed=True)
    chg = periods.change_table(cnt, last_full, last)   # 2024→2025, 2025 상반기→2026 상반기
    viz.table_with_source(chg, "usage_monthly", formatter=periods.change_format(chg))
"""

from __future__ import annotations

import pandas as pd

H1 = "상반기"  # 1~6월


def with_periods(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """'기간' 컬럼을 붙인다: 12달이 다 있는 해(연간)와 마지막 두 해의 상반기.

    상반기 줄은 연간에도 들어가므로 줄이 늘어난다. 기간끼리만 비교하고 기간을 더하지 않는다.
    """
    year = df[date_col].dt.year
    n_months = df[date_col].groupby(year).nunique()
    full_years = list(n_months[n_months == 12].index)
    last = int(year.max())
    h1 = df[date_col].dt.month <= 6
    parts = [df[year == y].assign(기간=str(y)) for y in full_years]
    parts += [df[(year == y) & h1].assign(기간=f"{y} {H1}") for y in (last - 1, last)]
    order = [str(y) for y in full_years] + [f"{y} {H1}" for y in (last - 1, last)]
    out = pd.concat(parts, ignore_index=True)
    out["기간"] = pd.Categorical(out["기간"], categories=order, ordered=True)
    return out


def last_years(df: pd.DataFrame) -> tuple[int, int]:
    """with_periods() 결과에서 (12달이 다 있는 마지막 해, 마지막 해). 예: (2025, 2026)"""
    labels = [str(p) for p in df["기간"].cat.categories]
    full = [int(p) for p in labels if H1 not in p]
    return max(full), int(labels[-1].split()[0])


def compare_pairs(last_full: int, last: int) -> list[tuple[str, str]]:
    """비교하는 두 기간: 마지막 두 해(연간), 마지막 두 해의 상반기"""
    return [
        (str(last_full - 1), str(last_full)),
        (f"{last - 1} {H1}", f"{last} {H1}"),
    ]


def change_table(cnt: pd.DataFrame, last_full: int, last: int) -> pd.DataFrame:
    """열(연령대 등)마다 두 기간 증감률과, 전체 증감에서 그 열이 차지한 몫.

    cnt: 행 = 기간(with_periods의 '기간'), 열 = 나눌 기준(연령대 등), 값 = 건수.
    반환 열: (비교, 앞 기간), (비교, 뒤 기간), (비교, "증감률"), (비교, "증감 몫").
    증감 몫 = 그 열의 증감 건수 ÷ 모든 열의 증감 건수 합. 전체가 줄었을 때 양수면 감소에 보탠 몫이다.
    """
    out = {}
    for a, b in compare_pairs(last_full, last):
        diff = cnt.loc[b] - cnt.loc[a]
        out[(f"{a}→{b}", a)] = cnt.loc[a]
        out[(f"{a}→{b}", b)] = cnt.loc[b]
        out[(f"{a}→{b}", "증감률")] = cnt.loc[b] / cnt.loc[a] - 1
        out[(f"{a}→{b}", "증감 몫")] = diff / diff.sum()
    table = pd.DataFrame(out)
    table.columns = pd.MultiIndex.from_tuples(table.columns)
    return table


def change_format(table: pd.DataFrame) -> dict[tuple[str, str], str]:
    """change_table() 결과를 viz.table_with_source에 넘길 formatter: 증감률 +0.0%, 증감 몫 0.0%, 건수 0,000"""
    return {
        c: "{:+.1%}" if c[1] == "증감률" else "{:.1%}" if c[1] == "증감 몫" else "{:,.0f}"
        for c in table.columns
    }


def other_effect(
    total: pd.Series, known: pd.Series, last_full: int, last: int
) -> pd.DataFrame:
    """'기타' 비중이 바뀌면 7개 연령대 합계의 증감률이 전체 증감률과 달라진다. 그 차이를 본다.

    total: 기간마다 전체 건수, known: 기간마다 연령대 '기타'를 뺀 건수. '기타'가 줄면 연령대를 아는 건수가
    그만큼 늘어 보이므로, 연령대별 증감률은 "차이 (%p)"만큼 부풀었을 수 있다.
    """
    rows = {}
    for a, b in compare_pairs(last_full, last):
        rows[f"{a}→{b}"] = {
            "전체 증감률": total[b] / total[a] - 1,
            "7개 연령대 합계 증감률": known[b] / known[a] - 1,
            "차이 (%p)": (known[b] / known[a]) - (total[b] / total[a]),
            "'기타' 비중 (앞)": 1 - known[a] / total[a],
            "'기타' 비중 (뒤)": 1 - known[b] / total[b],
        }
    return pd.DataFrame(rows).T


# other_effect() 결과를 viz.table_with_source에 넘길 formatter
OTHER_EFFECT_FORMAT = {
    "전체 증감률": "{:+.1%}",
    "7개 연령대 합계 증감률": "{:+.1%}",
    "차이 (%p)": lambda v: f"{v * 100:+.1f}%p",
    "'기타' 비중 (앞)": "{:.1%}",
    "'기타' 비중 (뒤)": "{:.1%}",
}
