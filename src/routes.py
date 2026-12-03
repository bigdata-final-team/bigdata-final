"""출퇴근 노선 판별과 이용 유형 나누기 (README 분석 흐름 ②).

노선 = 대여 대여소 → 반납 대여소. 대여이력을 달 × 시간구분(출근·퇴근·그 외) × 노선으로 모아
"그 달 평일 며칠에 나타났는지"(평일출현일수)를 센다.

팀이 정한 기준(config, README "판정 기준"):
- 반복은 1시간 단위가 아니라 출근 구간(COMMUTE_AM_HOURS)·퇴근 구간(COMMUTE_PM_HOURS) 단위로 센다.
  구간 안이면 몇 시에 탔든 같은 날로 센다(07:50에 탄 날과 08:10에 탄 날은 둘 다 출근 구간 출현).
- 월별 판정: 한 달 평일 중 (그 달 평일 수 − COMMUTE_ABSENT_DAYS)일 이상 출근 구간이나 퇴근 구간에
  나타난 노선. 연차 등으로 한 달에 이틀까지는 빠질 수 있다고 본다. 15일 이하로 나타난 노선은
  평일 수와 상관없이 아니다(COMMUTE_MIN_DAYS = 16).
- 출퇴근 노선: 월별 판정을 넘은 (달, 구간, 노선). 달마다 따로 판정하고, 다른 달·다른 해에도
  반복됐는지는 보지 않는다(2026-12-01). 2026년 상반기도 같다.
- 이용 유형: 평일에 출퇴근 노선으로(같은 달·같은 구간) 탄 이용은 "출퇴근", 나머지는 모두 "여가·생활".
  출퇴근 시간대 밖에서 반복되는 노선도 여가·생활이다.
- 대여소 단위 분석에서는 그 달 대여 STATION_LOW_USE_RENTALS(5)건 이하인 대여소를 뺀다(station_rentals).
- 짧은 왕복(같은 대여소에 1분 이하로 반납, 2026년분에만 있음)은 대여로 세지 않는다.
  build_route_stats()는 loaders.load_rent_history()의 기본대로 이 기록을 뺀 대여이력으로 센다.

    from src import loaders, routes
    stats = routes.build_route_stats([f"2024-{m:02d}" for m in range(1, 13)])
    flag = routes.flag_repeated_routes(stats)                 # 달마다 출퇴근 노선
    routes.use_type_counts(stats, flag)                       # 달마다 출퇴근·여가·생활 건수

    rent = loaders.load_rent_history(months=["2024-05"])
    rent["이용유형"] = routes.use_type(rent, stats, flag)       # 대여 한 건마다
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from . import config, loaders
from .calendar_kr import (
    AM_BAND,
    OFFDAY,
    PM_BAND,
    TIME_BANDS,
    WEEKDAY,
    count_days,
    day_kind,
    time_band,
)

KEYS = ["연월", "시간구분", "대여소번호", "반납대여소번호"]
STAT_COLUMNS = ["평일건수", "평일출현일수", "휴일건수", "휴일출현일수"]
DAY_COLUMNS = ["평일일수", "휴일일수"]
COMMUTE_BANDS = (AM_BAND, PM_BAND)


def _ym_labels(times: pd.Series) -> pd.Series:
    """일시 → "2024-05" 문자열. 고유한 연·월만 문자열로 바꿔 수백만 건도 빠르다. 일시가 비면 결측."""
    code = times.dt.year * 100 + times.dt.month
    labels = {c: f"{int(c) // 100}-{int(c) % 100:02d}" for c in code.dropna().unique()}
    return code.map(labels).astype("string")


def _route_counts(rent: pd.DataFrame, labor_day_as_holiday: bool) -> pd.DataFrame:
    """(연월, 시간구분, 대여소번호, 반납대여소번호) 인덱스, 값은 STAT_COLUMNS. 대여소번호는 문자열."""
    df = rent.dropna(subset=["대여일시", "대여소번호", "반납대여소번호"])
    t = pd.to_datetime(df["대여일시"])
    tmp = pd.DataFrame(
        {
            "날짜": t.dt.normalize().to_numpy(),
            "일구분": day_kind(t, labor_day_as_holiday).to_numpy(),
            "연월": _ym_labels(t).to_numpy(),
            "시간구분": time_band(t.dt.hour).astype(str).to_numpy(),
            "대여소번호": df["대여소번호"].astype("string").to_numpy(),
            "반납대여소번호": df["반납대여소번호"].astype("string").to_numpy(),
        }
    )
    parts = []
    for kind, prefix in ((WEEKDAY, "평일"), (OFFDAY, "휴일")):
        part = tmp[tmp["일구분"] == kind]
        parts.append(
            part.groupby(KEYS, observed=True).agg(
                **{
                    f"{prefix}건수": ("날짜", "size"),
                    f"{prefix}출현일수": ("날짜", "nunique"),
                }
            )
        )
    return pd.concat(parts, axis=1).fillna(0).astype("int32")


def route_stats(rent: pd.DataFrame, labor_day_as_holiday: bool = False) -> pd.DataFrame:
    """대여 한 건이 한 줄인 표(대여일시, 대여소번호, 반납대여소번호)에서 달 × 시간구분 × 노선 통계를 만든다.

    반환: 연월, 시간구분, 대여소번호, 반납대여소번호, 평일건수, 평일출현일수, 휴일건수, 휴일출현일수,
          왕복, 평일일수, 휴일일수
    - 시간구분: 대여 시각으로 나눈 "출근" / "퇴근" / "그 외" (calendar_kr.time_band, 시간은 config.COMMUTE_AM_HOURS·COMMUTE_PM_HOURS)
    - 출현일수: 그 달 그 구간에 그 노선이 한 번 이상 나온 날의 수. 하루에 여러 번 나와도 하루로 센다
    - 평일일수·휴일일수: 그 달 달력의 평일(공휴일 제외)·주말·공휴일 수. 반복 기준의 기준이 된다
    - 반납대여소번호가 빈 기록(반납 정보 없음)은 뺀다
    한 달 중 며칠만 든 표를 넣어도 평일일수는 그 달 전체 날 수다.
    짧은 왕복은 여기서 따로 빼지 않는다. loaders.load_rent_history()로 읽은 표에는 이미 빠져 있다.
    """
    counts = _route_counts(rent, labor_day_as_holiday).reset_index()
    return _finish(counts, labor_day_as_holiday)


def build_route_stats(
    months: Iterable[str], labor_day_as_holiday: bool = False, verbose: bool = True
) -> pd.DataFrame:
    """rent_history_to_parquet()로 만든 월별 parquet를 한 달씩 읽어 route_stats()와 같은 표를 만든다.

    달마다 따로 센다(반복 기준이 "한 달 평일 중 며칠"이라서). 메모리를 아끼려고 한 달씩 처리한다.
    월별 파일에 다른 달 대여가 조금 섞여 있으면 그 달로 옮겨 센다. 고른 달(months) 밖의 대여는 뺀다.
    결과의 attrs["평일일수"], attrs["휴일일수"]에 고른 달들의 날 수 합을 남긴다.
    attrs는 parquet로 저장하면 사라지지만, 달마다의 날 수는 평일일수·휴일일수 컬럼에 남는다.
    짧은 왕복(같은 대여소에 1분 이하로 반납)은 빼고 센다(loaders.load_rent_history의 기본).
    """
    months = sorted(months)
    total: pd.DataFrame | None = None
    days = pd.Series(0, index=[WEEKDAY, OFFDAY])
    for ym in months:
        rent = loaders.load_rent_history(
            months=[ym], columns=["대여일시", "대여소번호", "반납대여소번호"]
        )
        part = _route_counts(rent, labor_day_as_holiday)
        part = part[part.index.get_level_values("연월").isin(months)]
        total = part if total is None else total.add(part, fill_value=0)
        days = days + count_days(ym, ym, labor_day_as_holiday)
        if verbose:
            short = rent.attrs.get("짧은왕복_제외", 0)
            print(
                f"  {ym}: 대여 {len(rent):,}건(짧은 왕복 {short:,}건 뺌), "
                f"누적 달×구간×노선 {len(total):,}개"
            )
    if total is None:
        raise ValueError("months가 비어 있다")
    out = _finish(total.fillna(0).astype("int32").reset_index(), labor_day_as_holiday)
    out.attrs.update({"평일일수": int(days[WEEKDAY]), "휴일일수": int(days[OFFDAY])})
    return out


def _finish(df: pd.DataFrame, labor_day_as_holiday: bool) -> pd.DataFrame:
    df["왕복"] = (
        df["대여소번호"].astype("string") == df["반납대여소번호"].astype("string")
    ).astype(bool)
    ym = df["연월"].astype("string")
    for col, kind in zip(DAY_COLUMNS, (WEEKDAY, OFFDAY), strict=True):
        per_month = {
            m: int(count_days(m, m, labor_day_as_holiday)[kind]) for m in ym.unique()
        }
        df[col] = ym.map(per_month).astype("int8")
    df["시간구분"] = pd.Categorical(df["시간구분"], categories=TIME_BANDS)
    for col in ("연월", "대여소번호", "반납대여소번호"):
        df[col] = df[col].astype("category")
    return df.sort_values(KEYS, kind="stable").reset_index(drop=True)


def flag_repeated_routes(
    stats: pd.DataFrame,
    *,
    absent_days: int | None = None,
    min_days: int | None = None,
    min_weekdays: int | None = None,
    bands: Iterable[str] = COMMUTE_BANDS,
    exclude_round_trip: bool = True,
) -> pd.Series:
    """월별 판정: 그 달 평일 중 (평일일수 − absent_days)일 이상, 최소 min_days일 출근 구간이나 퇴근 구간에
    나타난 노선이면 True.

    출근 구간과 퇴근 구간은 따로 판정한다. 아침에만 반복되는 A → B는 출근 줄만 True다.
    이 결과가 그 달의 출퇴근 노선이다(달마다 따로 판정). use_type(), use_type_counts(), mark_reverse_pairs()에 넣는다.
    absent_days: 한 달에 빠져도 되는 평일 수. 생략하면 config.COMMUTE_ABSENT_DAYS(팀이 정한 값, 2일).
        기준을 바꿔 가며 결과가 얼마나 변하는지 볼 때 0, 1, 3, 4처럼 바꿔 넣는다.
    min_days: 평일 수와 상관없이 필요한 최소 출현일수. 생략하면 config.COMMUTE_MIN_DAYS(팀이 정한 값, 16일:
        15일 이하는 출퇴근이 아니다). 평일이 적은 달(2026년 2월, 평일 17일)에만 영향이 있다.
    min_weekdays: 달과 상관없이 "평일 n일 이상"으로 판정할 때만 쓴다(예: 며칠짜리 작은 예시).
        absent_days·min_days와 함께 줄 수 없다.
    bands: 판정할 시간구분. 기본은 ("출근", "퇴근"). "그 외"를 넣으면 출퇴근 시간 밖 반복도 본다
        (팀 기준으로 그 이용은 여가·생활이라 참고용이다).
    exclude_round_trip: 대여소 = 반납소(왕복)는 출퇴근 노선에서 뺀다.
    """
    if min_weekdays is not None and (absent_days is not None or min_days is not None):
        raise ValueError("min_weekdays는 absent_days·min_days와 함께 줄 수 없다")
    if min_weekdays is not None:
        need = pd.Series(min_weekdays, index=stats.index)
    else:
        absent = config.COMMUTE_ABSENT_DAYS if absent_days is None else absent_days
        floor = config.COMMUTE_MIN_DAYS if min_days is None else min_days
        need = (stats["평일일수"].astype("int64") - absent).clip(lower=max(floor, 1))
    flag = (stats["평일출현일수"] >= need) & stats["시간구분"].isin(list(bands))
    if exclude_round_trip:
        flag &= ~stats["왕복"]
    return flag.rename("반복노선")


def mark_reverse_pairs(stats: pd.DataFrame, flag: pd.Series) -> pd.Series:
    """같은 달에 출근 A → B 반복 노선과 퇴근 B → A 반복 노선이 함께 있으면 둘 다 True. 출퇴근 근거 보강용.

    flag는 flag_repeated_routes() 결과(출퇴근 노선).
    """
    flag = flag.astype(bool)
    hit = stats.loc[flag, ["연월", "시간구분", "대여소번호", "반납대여소번호"]]
    ym = hit["연월"].astype(str)
    origin = hit["대여소번호"].astype(str)
    dest = hit["반납대여소번호"].astype(str)
    in_am = hit["시간구분"] == AM_BAND
    in_pm = hit["시간구분"] == PM_BAND

    def pairs(mask: pd.Series) -> pd.MultiIndex:  # (연월, 대여소, 반납소)
        return pd.MultiIndex.from_arrays([ym[mask], origin[mask], dest[mask]])

    reverse = pd.MultiIndex.from_arrays([ym, dest, origin])  # 이 노선의 반대 방향
    paired = (in_am & reverse.isin(pairs(in_pm))) | (in_pm & reverse.isin(pairs(in_am)))
    out = pd.Series(False, index=stats.index)
    out[hit.index] = paired.to_numpy()
    return out.rename("역방향반복")


def station_rentals(stats: pd.DataFrame, max_rentals: int | None = None) -> pd.DataFrame:
    """달 × 대여소 대여 건수와 저이용 여부. 대여소 단위 분석(③ 군집·지도, 통근 지수)에서는 저이용인 대여소를 그 달 뺀다.

    대여 건수 = 그 달 그 대여소에서 빌린 건수(평일·주말·공휴일, 모든 시간대). stats에는 반납대여소번호가 빈
    기록이 빠져 있어 원본보다 조금(약 0.5%) 적다. 그 달 대여가 0건이라 목록에 없는 대여소도 저이용이다.
    max_rentals: 이 건수 이하면 저이용. 생략하면 config.STATION_LOW_USE_RENTALS(팀이 정한 값, 5건).
    노선에는 이 기준을 쓰지 않는다. 반환: 연월, 대여소번호, 대여건수, 저이용
    """
    limit = config.STATION_LOW_USE_RENTALS if max_rentals is None else max_rentals
    keys = [stats["연월"].astype(str).rename("연월"), stats["대여소번호"].astype(str).rename("대여소번호")]
    n = (stats["평일건수"] + stats["휴일건수"]).groupby(keys).sum()
    out = n.astype("int64").rename("대여건수").reset_index()
    out["저이용"] = out["대여건수"] <= limit
    return out


def use_type(
    rent: pd.DataFrame,
    stats: pd.DataFrame,
    flag: pd.Series,
    labor_day_as_holiday: bool = False,
) -> pd.Series:
    """대여 한 건마다 이용 유형("출퇴근" / "여가·생활")을 붙인다. 연령대 × 이용 유형(④)처럼 건별로 볼 때 쓴다.

    rent: 대여일시, 대여소번호, 반납대여소번호가 있는 표. stats·flag: build_route_stats()와
    flag_repeated_routes() 결과(같은 달을 담고 있어야 한다).
    평일에 그 달의 출퇴근 노선으로, 그 노선이 반복된 구간(출근·퇴근)에 탄 이용이 "출퇴근"이고,
    나머지는 모두 "여가·생활"이다. 대여일시·대여소번호·반납대여소번호 중 하나라도 비면 결측.
    """
    flagged = stats.loc[flag.astype(bool), KEYS]
    commute_keys = pd.MultiIndex.from_arrays([flagged[col].astype(str) for col in KEYS])
    t = pd.to_datetime(rent["대여일시"])
    keys = pd.MultiIndex.from_arrays(
        [
            _ym_labels(t).astype(str),
            time_band(t.dt.hour).astype(str).to_numpy(),
            rent["대여소번호"].astype(str),
            rent["반납대여소번호"].astype(str),
        ]
    )
    weekday = (day_kind(t, labor_day_as_holiday) == WEEKDAY).to_numpy()
    is_commute = keys.isin(commute_keys) & weekday
    labels = np.where(is_commute, config.COMMUTE, config.LEISURE)
    missing = rent[["대여일시", "대여소번호", "반납대여소번호"]].isna().any(axis=1)
    out = pd.Categorical(labels, categories=config.USE_TYPES)
    out[missing.to_numpy()] = np.nan
    return pd.Series(out, index=rent.index, name="이용유형")


def use_type_counts(stats: pd.DataFrame, flag: pd.Series) -> pd.DataFrame:
    """달마다 출퇴근·여가·생활 이용 건수, 출퇴근 비중, 출퇴근 노선 수. 대여이력을 다시 읽지 않고 stats로 센다.

    반환: 연월 인덱스, 컬럼 = 출퇴근, 여가·생활, 출퇴근비중, 출퇴근노선수
    flag는 flag_repeated_routes() 결과(출퇴근 노선). 기준을 바꿔 볼 때는 absent_days 등을 바꾼 결과를 넣는다.
    - 출퇴근 = 출퇴근 노선(flag=True)의 평일건수. 여가·생활 = 나머지 평일건수 + 휴일건수 전부
    - 출퇴근노선수: 그 달에 출근이나 퇴근 구간에서 출퇴근 노선으로 잡힌 노선(대여소 → 반납소) 수
    stats에 없는 기록(반납대여소번호가 빈 기록)은 세지 않는다.
    """
    flag = flag.astype(bool)
    ym = stats["연월"].astype(str)
    total = (stats["평일건수"] + stats["휴일건수"]).groupby(ym).sum()
    commute = stats["평일건수"].where(flag, 0).groupby(ym).sum()
    routes_n = (
        stats.loc[flag, ["대여소번호", "반납대여소번호"]]
        .astype(str)
        .assign(연월=ym[flag])
        .drop_duplicates()
        .groupby("연월")
        .size()
    )
    out = pd.DataFrame({config.COMMUTE: commute, config.LEISURE: total - commute})
    out["출퇴근비중"] = out[config.COMMUTE] / total
    out["출퇴근노선수"] = routes_n.reindex(out.index, fill_value=0)
    return out.rename_axis("연월")
