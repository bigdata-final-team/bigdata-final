"""원본 데이터(data/raw/)를 읽어 컬럼 이름과 값 표기를 하나로 맞추는 함수.

원본은 받은 그대로 두고, 여기서 읽을 때만 정리한다. 2026-11-25에 받은 파일로 확인한 차이:
- 인코딩: 대부분 cp949, 일부 UTF-8(BOM). 신규가입자 22.07-22.12는 확장자만 .csv이고 실제로는 엑셀이다.
- 머리글: 신규가입자 24.7-12에는 머리글 줄이 없다. 같은 컬럼도 파일마다 이름이 다르다
  (대여일자/대여년월, 이동거리(M)/이용거리(M), 연령대코드/연령대, 가입 수/가입수/가입건수).
- 대여소번호: "00102"와 "102"가 섞여 있다 → 5자리 문자열("00102")로 통일
- 대여구분코드: "정기"→"정기권", "일일(회원)"→"일일권"처럼 시기마다 표기가 다르다 → 이용권_대분류로 묶음
- 연령대: "~10대"와 "10대"가 섞여 있다 → "~10대"
- 성별: "M"/"F" 외에 "m"/"f", 빈칸, "\\N" → 대문자, 빈칸과 "\\N"은 결측
- 지하철 승하차 2025년 파일 끝에 빈 줄이 있다 → 버림
- 대여이력 2026년분(2026-11-29 받음)은 연 단위 zip이 아니라 월별 csv이고, 자전거구분 컬럼이 없다 → 결측

대여이력(OA-15182)과 대여가능 수량(OA-22382)은 압축을 풀지 않고 zip 안의 csv를 청크로 읽어
월별 parquet(data/interim/)로 바꾼 뒤, 그 parquet를 읽어 분석한다. 대여이력 2026년분처럼 zip이 아니라
달마다 csv로 제공되는 것은 받은 csv를 같은 폴더에 그대로 두면 같은 방식으로 읽는다.
"""

from __future__ import annotations

import codecs
import os
import re
import warnings
import zipfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from typing import IO

import pandas as pd

from . import config
from .calendar_kr import period_end, period_start

# ---- 값 표기 통일 기준 ---------------------------------------------------------
AGE_ORDER = ("~10대", "20대", "30대", "40대", "50대", "60대", "70대이상", "기타")
AGE_OTHER = AGE_ORDER[-1]  # 생년 오류·연령 미상
AGE_ALIASES = {"10대": "~10대"}

PASS_GROUP = {  # 원본 대여구분코드 → 이용권_대분류
    "정기": "정기권",
    "정기권": "정기권",
    "일일(회원)": "일일권",
    "일일권": "일일권",
    "일일권(3시간)": "일일권",
    "일일(비회원)": "일일권(비회원)",
    "일일권(비회원)": "일일권(비회원)",
    "일일권(비회원 3시간)": "일일권(비회원)",
    "단체": "단체권",
    "단체권": "단체권",
    "가족권": "가족권",
    "가족권(2시간)": "가족권",
    "가족권(3시간)": "가족권",
    "10분이용권": "기타",
}
PASS_ORDER = ("정기권", "일일권", "일일권(비회원)", "단체권", "가족권", "기타")

MISSING_TOKENS = ("", "\\N", "nan", "NaN", "None")

_SAMPLE_BYTES = 64 * 1024


# ---- 공통 도구 ---------------------------------------------------------------
def detect_encoding(sample: bytes) -> str:
    """파일 앞부분 바이트로 인코딩을 고른다: BOM이 있으면 utf-8-sig, UTF-8로 풀리면 utf-8, 아니면 cp949."""
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError as err:
        # 샘플 끝에서 글자가 잘린 경우는 UTF-8로 본다
        if err.start < len(sample) - 3:
            return "cp949"
    return "utf-8"


def is_excel_file(path: str | Path) -> bool:
    """확장자와 상관없이 내용이 엑셀(xlsx, zip 형식)인지 확인한다."""
    with open(path, "rb") as fh:
        return fh.read(4) == b"PK\x03\x04"


def _excel_rows(path: Path, max_blank_run: int = 1000) -> list[tuple]:
    """엑셀 첫 시트의 값을 줄 단위로 읽는다. 빈 줄은 버리고, 빈 줄이 max_blank_run번 이어지면 멈춘다.

    2018~2022 신규가입자 엑셀은 실제 데이터가 1.8만 줄인데 빈 줄이 100만 줄 넘게 잡혀 있어서
    pd.read_excel()로 읽으면 1분 가까이 걸린다.
    """
    import openpyxl

    # 파일 객체로 넘긴다: 경로로 넘기면 openpyxl이 확장자(.csv)를 보고 거부한다
    with open(path, "rb") as fh:
        wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        try:
            rows: list[tuple] = []
            blank = 0
            for row in wb.worksheets[0].iter_rows(values_only=True):
                if all(v is None or str(v).strip() == "" for v in row):
                    blank += 1
                    if blank >= max_blank_run:
                        break
                    continue
                blank = 0
                rows.append(tuple("" if v is None else str(v) for v in row))
            return rows
        finally:
            wb.close()


def read_table(path: str | Path, header: int | None = 0) -> pd.DataFrame:
    """csv든 xlsx든 내용을 보고 읽는다. 모든 값을 문자열로 읽고 빈칸은 ""로 둔다.

    엑셀은 빈 줄을 버린다. header=0이면 첫 줄을 컬럼명으로, None이면 컬럼명 없이 0, 1, 2...로 둔다.
    """
    path = Path(path)
    if is_excel_file(path):
        rows = _excel_rows(path)
        if header is None:
            return pd.DataFrame(rows, dtype=str)
        return pd.DataFrame(rows[header + 1 :], columns=list(rows[header]), dtype=str)
    with open(path, "rb") as fh:
        encoding = detect_encoding(fh.read(_SAMPLE_BYTES))
    return pd.read_csv(
        path, header=header, dtype=str, keep_default_na=False, encoding=encoding
    )


def normalize_station_id(ids: pd.Series) -> pd.Series:
    """대여소번호를 5자리 문자열로 맞춘다: 102 → "00102", "102.0" → "00102". 빈칸은 결측."""
    s = ids.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    s = s.mask(s.isin(MISSING_TOKENS))
    return s.str.zfill(5)


def normalize_sex(values: pd.Series) -> pd.Series:
    """성별을 "M"/"F"로 맞춘다. 빈칸, "\\N"은 결측."""
    s = values.astype("string").str.strip().str.upper()
    s = s.mask(s.isin([t.upper() for t in MISSING_TOKENS]))
    return s.astype("category")


def normalize_age(values: pd.Series) -> pd.Series:
    """연령대를 AGE_ORDER 순서의 범주형으로. 표에 없는 값(예: "AGE_009")은 지우지 않고 맨 뒤에 붙인다.

    읽을 때는 남겨 전체 건수에 넣고, 연령을 쓰는 분석에서 drop_other_age()로 '기타'와 함께 뺀다.
    """
    s = values.astype("string").str.strip().replace(AGE_ALIASES)
    s = s.mask(s.isin(MISSING_TOKENS))
    extra = sorted(set(s.dropna().unique()) - set(AGE_ORDER))
    if extra:
        warnings.warn(
            f"연령대 표에 없는 값: {extra} (그대로 둠. 연령을 쓰는 분석에서는 drop_other_age()가 뺀다)",
            stacklevel=2,
        )
    return pd.Series(
        pd.Categorical(s, categories=[*AGE_ORDER, *extra], ordered=True),
        index=values.index,
    )


def age_band(birth_year: pd.Series, ref_year: int | pd.Series) -> pd.Series:
    """대여이력의 생년을 10살 단위 연령대로 바꾼다. 월별 이용정보·신규가입자와 같은 AGE_ORDER 범주형이다.

    나이 = ref_year − 생년 (연 나이). ref_year는 대여 연도로, 정수 하나나 행마다 다른 Series를 준다.
    예: age_band(rent["생년"], rent["대여일시"].dt.year)
    - 19세 이하 "~10대", 20~29세 "20대" … 60~69세 "60대", 70세 이상 "70대이상"
    - 나이가 config.RENT_AGE_RANGE 밖(생년 0·1901·2099 등)이거나 생년이 없으면 "기타"
    """
    age = pd.to_numeric(ref_year, errors="coerce") - pd.to_numeric(
        birth_year, errors="coerce"
    )
    lo, hi = config.RENT_AGE_RANGE
    valid = age.between(lo, hi)
    bands = list(AGE_ORDER[:-1])  # "기타" 앞까지
    edges = [-float("inf"), 20, 30, 40, 50, 60, 70, float("inf")]
    cut = pd.cut(age.where(valid), bins=edges, right=False, labels=bands)
    out = pd.Categorical(cut, categories=AGE_ORDER, ordered=True)
    out[~valid.fillna(False).to_numpy()] = AGE_ORDER[-1]
    return pd.Series(out, index=birth_year.index, name="연령대")


def drop_other_age(df: pd.DataFrame, col: str = "연령대") -> pd.DataFrame:
    """연령대가 '기타'(생년 오류·연령 미상), 연령대 표에 없는 코드(신규가입자 "AGE_009" 등), 빈 값인 행을 뺀다.

    연령을 쓰는 분석(④ 연령대별 등)에서만 쓴다. 남는 연령대는 ~10대 … 70대이상 7개다.
    팀 기준(README "판정 기준"): '기타'와 표에 없는 코드는 연령을 쓰는 데이터에서만 버리고, 전체 이용량·이용 유형
    집계에는 남긴다. 범주형이면 뺀 범주도 지워 교차표·그래프에 빈 칸으로 나오지 않게 한다.
    예: by_age = loaders.drop_other_age(rent); pd.crosstab(by_age["연령대"], by_age["이용유형"])
    """
    bands = AGE_ORDER[:-1]  # "기타" 앞까지
    keep = df[col].astype("string").isin(bands).fillna(False).to_numpy(dtype=bool)
    out = df[keep].copy()
    dtype = out[col].dtype
    if isinstance(dtype, pd.CategoricalDtype):
        unused = [c for c in dtype.categories if c not in bands]
        if unused:
            out[col] = out[col].cat.remove_categories(unused)
    return out


def _to_number(values: pd.Series, dtype: str = "float64") -> pd.Series:
    s = pd.to_numeric(values.astype("string").str.strip(), errors="coerce")
    if dtype.startswith(("Int", "int")):
        return s.round().astype(dtype)
    return s.astype(dtype)


def _standard_names(
    names: Iterable[object], mapping: dict[str, str], where: object
) -> list[str]:
    """원본 컬럼명을 표준 이름으로 바꾼다. 처음 보는 컬럼이 있으면 바로 알린다."""
    cols = [str(c).strip() for c in names]
    unknown = [c for c in cols if c not in mapping]
    if unknown:
        raise ValueError(
            f"{where}: 처음 보는 컬럼 {unknown}. loaders.py의 컬럼 표를 고쳐야 한다."
        )
    return [mapping[c] for c in cols]


def _rename_known(
    df: pd.DataFrame, mapping: dict[str, str], where: object
) -> pd.DataFrame:
    return df.set_axis(_standard_names(df.columns, mapping, where), axis=1)


def _period_mask(dates: pd.Series, start: str | None, end: str | None) -> pd.Series:
    """start~end(양 끝 포함) 안이면 True. end="2024-06"이면 6월 30일까지 들어간다."""
    mask = pd.Series(True, index=dates.index)
    if start is not None:
        mask &= dates >= period_start(start)
    if end is not None:
        mask &= dates < period_end(end) + pd.Timedelta(days=1)
    return mask


# ---- 따릉이 이용정보(월별) OA-15248 ---------------------------------------------
USAGE_MONTHLY_COLUMNS = {
    "대여일자": "대여월",
    "대여년월": "대여월",
    "대여소번호": "대여소번호",
    "대여소명": "대여소명",
    "대여구분코드": "이용권",
    "성별": "성별",
    "연령대코드": "연령대",
    "이용건수": "이용건수",
    "운동량": "운동량",
    "탄소량": "탄소량",
    "이동거리(M)": "이동거리_m",
    "이용거리(M)": "이동거리_m",
    "이용시간(분)": "이용시간_분",
}


def load_usage_monthly(
    start: str | None = None, end: str | None = None
) -> pd.DataFrame:
    """월별 이용정보 전체(대여소 × 이용권 × 성별 × 연령대 × 월). start/end는 "2024-01"처럼 준다.

    반환 컬럼: 대여월(그 달 1일), 대여소번호, 대여소명, 이용권(원본 표기), 이용권_대분류, 정기권여부,
    성별, 연령대, 이용건수, 운동량, 탄소량, 이동거리_m, 이용시간_분

    대여소번호에는 실제 대여소가 아닌 센터·정비 코드도 있다(예: 00003 중랑센터, 09997 강남센터,
    99999 영남단말기정비). 대여소 단위로 볼 때는 load_stations_union()의 대여소번호로 걸러낸다.
    한 해 전체를 읽는 데 1분쯤 걸리므로 노트북에서는 cached("usage_monthly", load_usage_monthly)를 쓴다.
    """
    frames = []
    seen: dict[pd.Timestamp, str] = {}
    for path in sorted((config.DATA_RAW / "usage_monthly").glob("*.csv")):
        df = _rename_known(read_table(path), USAGE_MONTHLY_COLUMNS, path.name)
        month = pd.to_datetime(
            df["대여월"].str.replace("-", "", regex=False).str[:6], format="%Y%m"
        )
        for m in pd.DatetimeIndex(month.unique()):
            if m in seen:
                warnings.warn(
                    f"{m:%Y-%m}이 {seen[m]}와 {path.name}에 둘 다 있다", stacklevel=2
                )
            seen[m] = path.name
        frames.append(df.assign(대여월=month)[_period_mask(month, start, end)])
    if not frames:
        raise FileNotFoundError(config.DATA_RAW / "usage_monthly")
    df = pd.concat(frames, ignore_index=True)

    passes = df["이용권"].str.strip()
    group = passes.map(PASS_GROUP)
    unknown = sorted(passes[group.isna()].unique())
    if unknown:
        warnings.warn(f"이용권 표에 없는 값: {unknown} → '기타'로 묶음", stacklevel=2)
    group = group.fillna("기타")

    return pd.DataFrame(
        {
            "대여월": df["대여월"],
            "대여소번호": normalize_station_id(df["대여소번호"]).astype("category"),
            "대여소명": df["대여소명"].str.strip().astype("category"),
            "이용권": passes.astype("category"),
            "이용권_대분류": pd.Categorical(group, categories=PASS_ORDER),
            "정기권여부": group.eq("정기권"),
            "성별": normalize_sex(df["성별"]),
            "연령대": normalize_age(df["연령대"]),
            "이용건수": _to_number(df["이용건수"], "Int64"),
            "운동량": _to_number(df["운동량"]),
            "탄소량": _to_number(df["탄소량"]),
            "이동거리_m": _to_number(df["이동거리_m"]),
            "이용시간_분": _to_number(df["이용시간_분"]),
        }
    )


# ---- 따릉이 신규가입자(일별) OA-15243 --------------------------------------------
NEW_MEMBER_COLUMNS = ("가입일자", "사용자코드", "연령대", "성별", "가입건수")


def load_new_members(start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """일별 신규가입자(2018-07-20~). 반환 컬럼: 가입일자, 사용자코드, 연령대, 성별, 가입건수.

    - 같은 날·연령대·성별이 여러 줄로 나뉜 경우가 원본에 있다. 집계할 때 반드시 합계(sum)를 쓴다.
    - 2019년 말 시스템 개편 전에는 성별을 모으지 않았다(2018~2022 엑셀 파일의 메모). 그 기간 성별은 결측이다.
    """
    frames = []
    seen: dict[str, str] = {}
    folder = config.DATA_RAW / "new_members"
    for path in sorted(
        p for p in folder.iterdir() if p.suffix.lower() in (".csv", ".xlsx")
    ):
        raw = read_table(path, header=None).iloc[:, : len(NEW_MEMBER_COLUMNS)]
        raw = raw.set_axis(list(NEW_MEMBER_COLUMNS), axis=1)
        first = str(raw.iat[0, 0]).strip()
        if not re.match(
            r"\d{4}-\d{2}-\d{2}", first
        ):  # 머리글 줄이면 뺀다 (머리글 없는 파일도 있음)
            raw = raw.iloc[1:]
        raw = raw[raw["가입일자"].str.strip() != ""]
        days = set(raw["가입일자"].str.strip().str[:10])
        overlap = sorted(days & set(seen))
        if overlap:
            warnings.warn(
                f"{path.name}와 {seen[overlap[0]]}에 같은 날짜가 있다({overlap[0]} 등 {len(overlap)}일). "
                "같은 파일을 두 번 받았는지 확인할 것",
                stacklevel=2,
            )
        seen.update(dict.fromkeys(days, path.name))
        frames.append(raw)
    df = pd.concat(frames, ignore_index=True)

    date = pd.to_datetime(df["가입일자"].str.strip().str[:10], format="%Y-%m-%d")
    out = pd.DataFrame(
        {
            "가입일자": date,
            "사용자코드": df["사용자코드"].str.strip().astype("category"),
            "연령대": normalize_age(df["연령대"]),
            "성별": normalize_sex(df["성별"]),
            "가입건수": _to_number(df["가입건수"], "Int64"),
        }
    )
    out = out[_period_mask(out["가입일자"], start, end)]
    return out.sort_values("가입일자", kind="stable").reset_index(drop=True)


# ---- 따릉이 대여소 정보 OA-13252 ----------------------------------------------
STATION_COLUMNS = (
    "대여소번호", "대여소명", "자치구", "상세주소", "위도", "경도",
    "설치일시", "LCD거치대수", "QR거치대수", "운영방식",
)  # fmt: skip
_STATION_HEADER_ROWS = 5  # 엑셀 위쪽 5줄이 병합된 머리글이다


def list_station_snapshots() -> dict[str, Path]:
    """대여소 정보 파일을 기준 시점("2024-06" 등) 순으로 돌려준다."""
    found = {}
    for path in (config.DATA_RAW / "stations").glob("*.xlsx"):
        m = re.search(r"(\d{2})\.(\d{1,2})월", path.name)
        if m:
            found[f"20{m.group(1)}-{int(m.group(2)):02d}"] = path
    return dict(sorted(found.items()))


def load_stations(asof: str | None = None) -> pd.DataFrame:
    """대여소 목록 한 시점. asof="2024-12"처럼 주고, 생략하면 가장 최근 시점.

    반환 컬럼: 대여소번호, 대여소명, 자치구, 상세주소, 위도, 경도, 설치일시, LCD거치대수, QR거치대수,
    거치대수(LCD+QR), 운영방식, 기준시점
    """
    snaps = list_station_snapshots()
    if not snaps:
        raise FileNotFoundError(config.DATA_RAW / "stations")
    asof = asof or list(snaps)[-1]
    if asof not in snaps:
        raise KeyError(f"{asof} 기준 파일이 없다. 있는 시점: {list(snaps)}")
    path = snaps[asof]

    raw = pd.read_excel(path, header=None, dtype=object, engine="openpyxl")
    if not (
        str(raw.iat[2, 4]).strip() == "위도" and str(raw.iat[2, 5]).strip() == "경도"
    ):
        raise ValueError(
            f"{path.name}: 머리글 모양이 예상과 다르다. load_stations()를 고쳐야 한다."
        )
    df = raw.iloc[_STATION_HEADER_ROWS:, : len(STATION_COLUMNS)]
    df = df.set_axis(list(STATION_COLUMNS), axis=1)
    df = df[df["대여소번호"].astype(str).str.strip().str.fullmatch(r"\d+(\.0)?")]

    lcd = _to_number(df["LCD거치대수"], "Int16")
    qr = _to_number(df["QR거치대수"], "Int16")
    return pd.DataFrame(
        {
            "대여소번호": normalize_station_id(df["대여소번호"]),
            "대여소명": df["대여소명"].astype("string").str.strip(),
            "자치구": df["자치구"].astype("string").str.strip().astype("category"),
            "상세주소": df["상세주소"].astype("string").str.strip(),
            "위도": _to_number(df["위도"]),
            "경도": _to_number(df["경도"]),
            "설치일시": pd.to_datetime(df["설치일시"], errors="coerce"),
            "LCD거치대수": lcd,
            "QR거치대수": qr,
            "거치대수": (lcd.fillna(0) + qr.fillna(0)).astype("Int16"),
            "운영방식": df["운영방식"].astype("string").str.strip().astype("category"),
            "기준시점": asof,
        }
    ).reset_index(drop=True)


def load_stations_union() -> pd.DataFrame:
    """모든 시점의 대여소를 합친 목록. 대여소마다 가장 최근 시점의 정보를 남긴다.

    대여이력에는 중간에 없어진 대여소도 나오므로, 좌표를 붙일 때는 이 목록이 빠짐이 적다.
    처음확인·마지막확인은 받은 파일 시점 기준이다(실제 설치·폐쇄일이 아님).
    """
    allsnap = pd.concat(
        [load_stations(s) for s in list_station_snapshots()], ignore_index=True
    )
    seen = allsnap.groupby("대여소번호")["기준시점"].agg(
        처음확인="min", 마지막확인="max"
    )
    latest = allsnap.sort_values("기준시점").drop_duplicates("대여소번호", keep="last")
    return latest.merge(seen, on="대여소번호").reset_index(drop=True)


# ---- 서울교통공사 역별 시간대별 승하차 OA-12921 -----------------------------------
SUBWAY_ID_COLUMNS = ("연번", "날짜", "호선", "역번호", "역명", "구분")
# 시간대 컬럼 20개: "06시 이전", 06-07 ... 23-24, "24시 이후"
SUBWAY_HOURS = (5, *range(6, 24), 24)  # 5 = 06시 이전, 24 = 24시 이후


def load_subway_ridership(
    years: Iterable[int] | None = None, long: bool = True
) -> pd.DataFrame:
    """역별·일별·시간대별 승하차 인원(1~8호선, 서울교통공사 관할만).

    long=True(기본): 한 줄 = 날짜·역·승하차구분·시간대. 컬럼: 날짜, 호선, 역번호, 역사_ID, 역명, 구분, 시간대, 인원
      - 시간대 5는 "06시 이전", 24는 "24시 이후"를 뜻한다(나머지는 h:00~h:59).
    long=False: 시간대가 컬럼("05"~"24")으로 펼쳐진 원본 모양.
    역사_ID는 역사마스터(load_subway_stations)와 바로 합칠 수 있는 4자리 번호다(역번호 205 → "0205").
    역명은 시기마다 바뀐 경우가 있으니(당고개→불암산 등) 역 단위로 합칠 때는 역사_ID를 쓴다.
    """
    frames = []
    for path in sorted((config.DATA_RAW / "subway_ridership").glob("*.csv")):
        raw = read_table(path)
        hour_cols = list(raw.columns[len(SUBWAY_ID_COLUMNS) :])
        if (
            len(hour_cols) != len(SUBWAY_HOURS)
            or "이전" not in hour_cols[0]
            or "이후" not in hour_cols[-1]
        ):
            raise ValueError(
                f"{path.name}: 시간대 컬럼 모양이 예상과 다르다: {hour_cols[:2]} ... {hour_cols[-1:]}"
            )
        raw = raw.set_axis(
            [*SUBWAY_ID_COLUMNS, *[f"{h:02d}" for h in SUBWAY_HOURS]], axis=1
        )
        raw = raw[raw["날짜"].str.strip() != ""]  # 2025년 파일 끝의 빈 줄
        frames.append(raw.drop(columns="연번"))
    df = pd.concat(frames, ignore_index=True)

    df["날짜"] = pd.to_datetime(df["날짜"].str.strip(), format="%Y-%m-%d")
    if years is not None:
        df = df[df["날짜"].dt.year.isin(list(years))]
    df["역번호"] = df["역번호"].str.strip()
    df.insert(df.columns.get_loc("역번호") + 1, "역사_ID", df["역번호"].str.zfill(4))
    for col in ("호선", "역명", "구분"):
        df[col] = df[col].str.strip().astype("category")
    hour_names = [f"{h:02d}" for h in SUBWAY_HOURS]
    for col in hour_names:
        df[col] = _to_number(df[col], "Int32")
    if not long:
        return df.reset_index(drop=True)

    out = df.melt(
        id_vars=["날짜", "호선", "역번호", "역사_ID", "역명", "구분"],
        value_vars=hour_names,
        var_name="시간대",
        value_name="인원",
    )
    out["시간대"] = out["시간대"].astype("int8")
    return out.sort_values(
        ["날짜", "역사_ID", "구분", "시간대"], kind="stable"
    ).reset_index(drop=True)


# ---- 서울시 역사마스터 OA-21232 -------------------------------------------------
def load_subway_stations(lines: Iterable[str] | None = None) -> pd.DataFrame:
    """지하철역 좌표(역사_ID, 역사명, 호선, 위도, 경도). 환승역은 호선마다 한 줄씩 있다.

    주의: 이 데이터는 다운로드 권한을 받아 쓰는 자료라 원본·가공본 모두 공개 저장소에 올리지 않는다.
    data/processed/에 저장하지 말고, 대여소별 "역 거리" 같은 결과값만 저장한다.
    """
    path = config.DATA_RAW / "subway_stations" / "서울시 역사마스터 정보.csv"
    df = read_table(path)
    df = df.assign(
        역사_ID=df["역사_ID"].str.strip().str.zfill(4),
        역사명=df["역사명"].str.strip(),
        호선=df["호선"].str.strip(),
        위도=_to_number(df["위도"]),
        경도=_to_number(df["경도"]),
    )
    if lines is not None:
        df = df[df["호선"].isin(list(lines))]
    return df.reset_index(drop=True)


# ---- 기상청 날씨누리 과거관측(요소별) 서울(108) --------------------------------------
# 날씨누리 > 과거관측 > 요소별 페이지(obs-by-element.do?stn=108&yy=연도&obs=요소코드)를 받은 그대로
# 저장한 html이다. 파일 하나가 한 해 × 한 요소이고, 표는 행이 1~31일, 열이 1~12월이다.
# 맨 아래 행은 요약(기온은 평균, 강수량은 합계, 신적설은 최대)이라 읽지 않는다.
WEATHER_ELEMENTS = {  # 파일 이름의 요소 이름: 날씨누리 요소코드(obs=)
    "평균기온": "07",
    "최고기온": "08",
    "최저기온": "10",
    "강수량": "21",
    "신적설": "28",
}
_WEATHER_FILE = re.compile(r"날씨누리_서울108_(\d{4})_(.+)\.html")


class _LastTableCells(HTMLParser):
    """html의 마지막 <table>을 행마다 칸 글자 목록으로 모은다."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._in_table = False
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self.rows, self._in_table = [], True  # 앞의 표는 버리고 마지막 표만 남긴다
        elif self._in_table and tag == "tr":
            self.rows.append([])
        elif self._in_table and tag in ("td", "th"):
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            # &nbsp;도 공백이라 strip() 뒤 빈칸이 된다
            self.rows[-1].append("".join(self._cell).strip())
            self._cell = None
        elif tag == "table":
            self._in_table = False

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _read_weather_page(path: Path, year: int) -> pd.Series:
    """한 해 × 한 요소 페이지 → 날짜를 인덱스로 한 일별 값(글자 그대로, 빈칸은 "")."""
    parser = _LastTableCells()
    parser.feed(path.read_text(encoding="utf-8"))
    header, *body = [row for row in parser.rows if row]
    if header[1:] != [f"{m}월" for m in range(1, 13)]:
        raise ValueError(f"{path.name}: 표 머리글이 예상과 다르다 {header}")
    values: dict[pd.Timestamp, str] = {}
    for row in body:
        day = re.fullmatch(r"(\d+)일", row[0])
        if day is None:  # 맨 아래 요약 행
            continue
        for month, text in enumerate(row[1:13], start=1):
            try:
                values[pd.Timestamp(year, month, int(day.group(1)))] = text
            except ValueError:  # 2월 30일처럼 없는 날
                continue
    return pd.Series(values, dtype="string")


def load_weather_daily(
    start: str | None = None, end: str | None = None
) -> pd.DataFrame:
    """서울(108) 일별 날씨. 반환 컬럼: 날짜, 평균기온·최고기온·최저기온(℃), 강수량(mm), 신적설(cm).

    data/raw/weather/날씨누리_서울108_<연도>_<요소>.html을 읽는다. 요소마다 같은 연도가 있어야 한다.
    - 강수량·신적설의 빈칸은 비·눈이 오지 않은 날이라 0으로 둔다. 강수량 0.0은 0.1mm 미만으로 온 날이다.
    - 아직 관측하지 않은 날(받은 날 이후)은 기온이 비어 있어 뺀다.
    - 2022-08-08(서울 집중호우 날)은 원본에 최저기온이 없어 결측이다.
    """
    folder = config.DATA_RAW / "weather"
    pages: dict[str, dict[int, pd.Series]] = {name: {} for name in WEATHER_ELEMENTS}
    for path in sorted(folder.glob("*.html")):
        m = _WEATHER_FILE.fullmatch(path.name)
        if m is None or m.group(2) not in pages:
            raise ValueError(
                f"{path.name}: 파일 이름은 '날씨누리_서울108_<연도>_<요소>.html', "
                f"요소는 {list(WEATHER_ELEMENTS)} 중 하나여야 한다"
            )
        year = int(m.group(1))
        pages[m.group(2)][year] = _read_weather_page(path, year)
    years = {name: sorted(by_year) for name, by_year in pages.items()}
    if not any(years.values()):
        raise FileNotFoundError(folder)
    if len({tuple(y) for y in years.values()}) > 1:
        raise ValueError(f"{folder}: 요소마다 받은 연도가 다르다 {years}")

    df = pd.DataFrame(
        {
            name: _to_number(pd.concat(by_year.values()))
            for name, by_year in pages.items()
        }
    )
    df[["강수량", "신적설"]] = df[["강수량", "신적설"]].fillna(0.0)
    df = df[df["평균기온"].notna()].rename_axis("날짜").reset_index()
    df = df[_period_mask(df["날짜"], start, end)]
    return df.sort_values("날짜").reset_index(drop=True)


def load_weather_monthly(
    start: str | None = None, end: str | None = None
) -> pd.DataFrame:
    """서울(108) 월별 날씨. load_weather_daily()를 달마다 묶는다.

    반환 컬럼: 월(그 달 1일), 평균기온·최고기온·최저기온(일 값의 월 평균, ℃), 강수량(월 합, mm),
    강수일수(일강수량 0.1mm 이상인 날), 신적설(월 합, cm), 적설일수(신적설이 있는 날), 관측일수.
    관측일수가 그 달 날수보다 적으면 덜 찬 달이다. 기온 월 평균과 강수량 월 합은
    날씨누리 페이지의 요약 행(평균·합계)과 같다. 2022-01~2026-11로 확인했고, 반올림 때문에
    0.1 다른 달이 하나 있다(2025-09 평균기온: 23.45 → 여기 23.4, 페이지 23.5).
    """
    daily = load_weather_daily(start, end)
    monthly = (
        daily.assign(
            월=daily["날짜"].dt.to_period("M").dt.to_timestamp(),
            강수일수=daily["강수량"] >= 0.1,
            적설일수=daily["신적설"] > 0,
        )
        .groupby("월")
        .agg(
            평균기온=("평균기온", "mean"),
            최고기온=("최고기온", "mean"),
            최저기온=("최저기온", "mean"),
            강수량=("강수량", "sum"),
            강수일수=("강수일수", "sum"),
            신적설=("신적설", "sum"),
            적설일수=("적설일수", "sum"),
            관측일수=("날짜", "size"),
        )
    )
    temps = ["평균기온", "최고기온", "최저기온"]
    monthly[temps] = monthly[temps].round(1)
    monthly[["강수량", "신적설"]] = monthly[["강수량", "신적설"]].round(1)
    return monthly.reset_index()


# ---- zip 속 월별 csv (대여이력, 대여가능 수량) ---------------------------------------
def zip_csv_members(zip_path: str | Path) -> list[tuple[str, zipfile.ZipInfo]]:
    """zip 안의 csv를 ("2024-01", ZipInfo) 목록으로. 월은 파일명 끝 4자리(YYMM)에서 읽는다."""
    members = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            m = re.search(r"(\d{2})(\d{2})\.csv$", info.filename, flags=re.IGNORECASE)
            if not info.is_dir() and m:
                members.append((f"20{m.group(1)}-{m.group(2)}", info))
    return sorted(members, key=lambda x: x[0])


_MONTH_CSV = re.compile(r"_(\d{2})(0[1-9]|1[0-2])\.csv$", flags=re.IGNORECASE)


def _month_files(
    folder: str, year: int
) -> list[tuple[str, Path, zipfile.ZipInfo | None]]:
    """그 해 월별 csv 목록 [(월, 파일, zip 속 항목 또는 None)].

    연 단위 zip(이름에 연도) 속 csv와, 달마다 따로 받은 csv(이름 끝이 _YYMM.csv, 대여이력 2026년분)를 모두 찾는다.
    """
    root = config.DATA_RAW / folder
    found: list[tuple[str, Path, zipfile.ZipInfo | None]] = []
    for zip_path in sorted(p for p in root.glob("*.zip") if str(year) in p.name):
        found += [(ym, zip_path, info) for ym, info in zip_csv_members(zip_path)]
    for csv_path in sorted(root.glob("*.csv")):
        m = _MONTH_CSV.search(csv_path.name)
        if m and 2000 + int(m.group(1)) == year:
            found.append((f"20{m.group(1)}-{m.group(2)}", csv_path, None))
    if not found:
        raise FileNotFoundError(f"data/raw/{folder}/에 {year}년 zip이나 월별 csv가 없다")
    months = [ym for ym, _, _ in found]
    dup = sorted({ym for ym in months if months.count(ym) > 1})
    if dup:
        raise ValueError(f"data/raw/{folder}/에 같은 달 파일이 둘 이상 있다: {dup}")
    return sorted(found, key=lambda x: x[0])


@contextmanager
def _open_month(path: Path, info: zipfile.ZipInfo | None) -> Iterator[IO[bytes]]:
    if info is None:
        with open(path, "rb") as fh:
            yield fh
    else:
        with zipfile.ZipFile(path) as zf, zf.open(info) as fh:
            yield fh


def available_months(folder: str, year: int) -> list[str]:
    """data/raw/<folder>/의 그 해 zip·월별 csv에 들어 있는 달 목록 ("2024-01", ...)."""
    return [ym for ym, _, _ in _month_files(folder, year)]


def _iter_month_chunks(
    folder: str,
    year: int,
    months: Iterable[str] | None,
    mapping: dict[str, str],
    read_columns: Iterable[str],
    clean: Callable[[pd.DataFrame], pd.DataFrame],
    chunksize: int,
) -> Iterator[tuple[str, pd.DataFrame]]:
    """월별 csv(zip 속이나 따로 받은 것)를 청크로 읽어 (월, clean(청크))를 내놓는다. read_columns는 표준 컬럼명."""
    wanted = set(months) if months is not None else None
    read = set(read_columns)
    for ym, path, info in _month_files(folder, year):
        if wanted is not None and ym not in wanted:
            continue
        where = info.filename if info is not None else path.name
        with _open_month(path, info) as fh:
            encoding = detect_encoding(fh.read(_SAMPLE_BYTES))
        with _open_month(path, info) as fh:
            header = list(pd.read_csv(fh, nrows=0, encoding=encoding).columns)
        std = _standard_names(header, mapping, where)
        usecols = [raw for raw, name in zip(header, std, strict=True) if name in read]
        with _open_month(path, info) as fh:
            reader = pd.read_csv(
                fh,
                usecols=usecols,
                dtype=str,
                keep_default_na=False,
                encoding=encoding,
                encoding_errors="replace",
                chunksize=chunksize,
            )
            for chunk in reader:
                chunk.columns = [mapping[str(c).strip()] for c in chunk.columns]
                yield ym, clean(chunk)


def _months_to_build(
    folder: str, year: int, months: Iterable[str] | None, out_dir: Path, overwrite: bool
) -> list[str]:
    todo = available_months(folder, year)
    if months is not None:
        wanted = set(months)
        missing = sorted(wanted - set(todo))
        if missing:
            raise ValueError(
                f"{folder} {year}년 파일에 없는 달: {missing}. 있는 달: {todo}"
            )
        todo = [m for m in todo if m in wanted]
    if not overwrite:
        done = [m for m in todo if (out_dir / f"{m}.parquet").exists()]
        if done:
            print(
                f"  이미 있어서 건너뜀: {', '.join(done)} (다시 만들려면 overwrite=True)"
            )
        todo = [m for m in todo if m not in done]
    return todo


def _write_monthly_parquet(
    chunks: Iterator[tuple[str, pd.DataFrame]], out_dir: Path
) -> list[Path]:
    """(월, 청크) 흐름을 월별 parquet로 쓴다. 쓰는 중에는 .partial 파일이라 중간에 멈춰도 안전하다."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    writer: pq.ParquetWriter | None = None
    month: str | None = None

    def finish() -> None:
        nonlocal writer
        if writer is None or month is None:
            return
        writer.close()
        writer = None
        final = out_dir / f"{month}.parquet"
        os.replace(out_dir / f"{month}.parquet.partial", final)
        written.append(final)
        print(f"  저장: {final.relative_to(config.ROOT)}")

    for ym, chunk in chunks:
        # 범주형은 청크마다 범주가 달라 스키마가 어긋나므로 문자열로 저장한다(읽을 때 다시 범주형으로)
        cats = chunk.select_dtypes("category").columns
        table = pa.Table.from_pandas(
            chunk.astype(dict.fromkeys(cats, "string")), preserve_index=False
        )
        if ym != month:
            finish()
            month = ym
            writer = pq.ParquetWriter(
                out_dir / f"{ym}.parquet.partial", table.schema, compression="zstd"
            )
        assert writer is not None
        writer.write_table(table.cast(writer.schema))
    finish()
    return written


def _read_monthly_parquet(
    folder: Path,
    months: Iterable[str] | None,
    columns: Iterable[str] | None,
    filters: list | None,
    categories: Iterable[str],
) -> pd.DataFrame:
    paths = sorted(folder.glob("*.parquet"))
    if months is not None:
        wanted = set(months)
        paths = [p for p in paths if p.stem in wanted]
    if not paths:
        raise FileNotFoundError(
            f"{folder}에 parquet가 없다. 먼저 *_to_parquet()를 실행할 것"
        )
    cols = list(columns) if columns is not None else None
    frames = []
    for p in paths:
        part = pd.read_parquet(p, columns=cols, filters=filters)
        for col in categories:
            if col in part.columns:
                part[col] = part[col].astype("category")
        frames.append(part)
    # 달마다 범주 목록이 달라 그냥 이어 붙이면 범주형이 풀린다 → 범주 목록을 합쳐 맞춘다
    for col in categories:
        if col in frames[0].columns:
            union = sorted(set().union(*(f[col].cat.categories for f in frames)))
            for f in frames:
                f[col] = f[col].cat.set_categories(union)
    return pd.concat(frames, ignore_index=True)


def cached(
    name: str, build: Callable[[], pd.DataFrame], refresh: bool = False
) -> pd.DataFrame:
    """data/interim/<name>.parquet가 있으면 읽고, 없으면 build()로 만들어 저장한 뒤 돌려준다.

    원본을 읽는 데 오래 걸리는 표를 노트북에서 다시 실행할 때 쓴다(원본이 바뀌면 refresh=True).
        usage = loaders.cached("usage_monthly", loaders.load_usage_monthly)
    인자를 바꿔 부를 때는 name도 바꾼다. 이름이 같으면 예전 결과를 그대로 읽는다.
        h1 = loaders.cached("usage_2024h1", lambda: loaders.load_usage_monthly("2024-01", "2024-06"))
    """
    path = _parquet_path(name, "interim")
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    df = build()
    save_parquet(df, name, where="interim")
    return df


# ---- 따릉이 대여이력 OA-15182 ---------------------------------------------------
RENT_COLUMNS = {
    "자전거번호": "자전거번호",
    "대여일시": "대여일시",
    "대여 대여소번호": "대여소번호",
    "대여 대여소명": "대여소명",
    "대여거치대": "대여거치대",
    "반납일시": "반납일시",
    "반납대여소번호": "반납대여소번호",
    "반납대여소명": "반납대여소명",
    "반납거치대": "반납거치대",
    "이용시간(분)": "이용시간_분",
    "이용거리(M)": "이용거리_m",
    "생년": "생년",
    "성별": "성별",
    "이용자종류": "이용자종류",
    "대여대여소ID": "대여대여소ID",
    "반납대여소ID": "반납대여소ID",
    "자전거구분": "자전거구분",
}
# 기본으로 남기는 컬럼. 자전거번호(개별 자전거 식별)와 대여소명(대여소 정보로 붙임)은 뺀다.
RENT_DEFAULT_COLUMNS = (
    "대여일시", "대여소번호", "반납일시", "반납대여소번호",
    "이용시간_분", "이용거리_m", "생년", "성별", "이용자종류", "자전거구분",
)  # fmt: skip
RENT_CATEGORIES = ("대여소번호", "반납대여소번호", "성별", "이용자종류", "자전거구분")


def _check_columns(cols: Iterable[str], allowed: Iterable[str]) -> None:
    bad = sorted(set(cols) - set(allowed))
    if bad:
        raise ValueError(f"없는 컬럼 {bad}. 쓸 수 있는 컬럼: {list(allowed)}")


def _clean_rent(chunk: pd.DataFrame) -> pd.DataFrame:
    out = chunk.copy()
    for col in ("대여일시", "반납일시"):
        if col in out:
            out[col] = pd.to_datetime(
                out[col].str.strip(), format="%Y-%m-%d %H:%M:%S", errors="coerce"
            )
    for col in ("대여소번호", "반납대여소번호"):
        if col in out:
            out[col] = normalize_station_id(out[col])
    numeric = {"이용시간_분": "Int32", "이용거리_m": "float64", "생년": "Int16",
               "대여거치대": "Int16", "반납거치대": "Int16"}  # fmt: skip
    for col, dtype in numeric.items():
        if col in out:
            out[col] = _to_number(out[col], dtype)
    if "성별" in out:
        out["성별"] = normalize_sex(out["성별"])
    for col in ("이용자종류", "자전거구분"):
        if col in out:
            s = out[col].astype("string").str.strip()
            out[col] = s.mask(s.isin(MISSING_TOKENS)).astype("category")
    return out


def iter_rent_history(
    year: int,
    months: Iterable[str] | None = None,
    columns: Iterable[str] = RENT_DEFAULT_COLUMNS,
    chunksize: int = 1_000_000,
) -> Iterator[tuple[str, pd.DataFrame]]:
    """대여이력(연 단위 zip, 2026년분은 월별 csv)을 청크 단위로 읽는다. ("2024-01", 정리된 청크)를 차례로 내놓는다.

    months=["2024-03"]처럼 일부 달만 읽을 수 있다. 한 달 csv가 수백 MB라 통째로 읽지 않는다.
    파일에 없는 컬럼은 결측으로 채운다(2026년분에는 자전거구분이 없다).
    """
    cols = list(columns)
    _check_columns(cols, RENT_COLUMNS.values())

    def clean(chunk: pd.DataFrame) -> pd.DataFrame:
        out = _clean_rent(chunk)
        for col in cols:
            if col not in out:
                out[col] = pd.Series(pd.NA, index=out.index, dtype="category")
        return out[cols]

    yield from _iter_month_chunks(
        "rent_history", year, months, RENT_COLUMNS, cols, clean, chunksize
    )


def rent_history_to_parquet(
    year: int,
    months: Iterable[str] | None = None,
    columns: Iterable[str] = RENT_DEFAULT_COLUMNS,
    overwrite: bool = False,
    chunksize: int = 1_000_000,
) -> list[Path]:
    """대여이력 한 해를 data/interim/rent_history/YYYY-MM.parquet 월별 파일로 바꾼다.

    이미 만든 달은 건너뛰므로 노트북을 다시 실행해도 빠르다. 컬럼을 바꿨으면 overwrite=True로 다시 만든다.
    한 해 전체는 시간이 오래 걸린다(2024년 csv 약 8GB). 처음에는 months=["2024-05"]처럼 한 달로 시험해 본다.
    """
    out_dir = config.DATA_INTERIM / "rent_history"
    todo = _months_to_build("rent_history", year, months, out_dir, overwrite)
    if not todo:
        return []
    return _write_monthly_parquet(
        iter_rent_history(year, todo, columns, chunksize), out_dir
    )


SHORT_ROUND_TRIP_COLUMNS = ("대여소번호", "반납대여소번호", "이용시간_분")


def short_round_trip(rent: pd.DataFrame) -> pd.Series:
    """같은 대여소에 config.SHORT_ROUND_TRIP_MAX_MIN분(1분) 이하로 반납한 기록(짧은 왕복)이면 True.

    대여소번호·반납대여소번호·이용시간_분 컬럼이 있어야 한다. 반납 대여소나 이용시간이 빈 기록은 False.
    2026년 월별 csv에만 있는 기록이다(README "판정 기준", 02 5-1).
    """
    same = rent["대여소번호"].astype("string") == rent["반납대여소번호"].astype("string")
    short = rent["이용시간_분"].le(config.SHORT_ROUND_TRIP_MAX_MIN)
    return (same & short).fillna(False).astype(bool)


def load_rent_history(
    months: Iterable[str] | None = None,
    columns: Iterable[str] | None = None,
    filters: list | None = None,
    drop_short_round_trips: bool = True,
) -> pd.DataFrame:
    """rent_history_to_parquet()로 만든 parquet를 읽는다.

    months=["2024-05", "2024-06"], columns=["대여일시", "대여소번호"]처럼 필요한 만큼만 읽는다.
    filters는 pyarrow 형식: [("이용시간_분", ">", 0)]

    짧은 왕복(short_round_trip(), 같은 대여소에 1분 이하로 반납)은 기본으로 뺀다(README "판정 기준").
    2026년 월별 csv에만 있는 기록이라 2024·2025년분은 바뀌지 않는다. columns에 없어도 판정에 필요한
    컬럼을 함께 읽었다가 뺀다. 뺀 건수는 결과의 attrs["짧은왕복_제외"]에 남는다.
    짧은 왕복 자체를 볼 때(02 5-1)만 drop_short_round_trips=False로 읽는다.

    그 밖의 원본 값은 거르지 않고 그대로 둔다. 2024-12 기준으로 확인한 것:
    - 생년에 0, 1901, 2099 같은 값이 있다 → age_band()가 연령대로 바꾸면서 '기타'로 보낸다
    - 반납대여소번호가 빈 기록이 있다(약 0.5%). 대여소 목록에 없는 반납 번호(00003, 099xx, 88888)도
      아주 조금 있다(센터·정비 코드로 보임)
    - 이용시간 0분, 이용거리 0m 기록이 있다 → 제외 기준은 분석에서 정한다
    """
    folder = config.DATA_INTERIM / "rent_history"
    if not drop_short_round_trips:
        return _read_monthly_parquet(folder, months, columns, filters, RENT_CATEGORIES)

    cols = None if columns is None else list(columns)
    read_cols = None if cols is None else list(dict.fromkeys([*cols, *SHORT_ROUND_TRIP_COLUMNS]))
    df = _read_monthly_parquet(folder, months, read_cols, filters, RENT_CATEGORIES)
    short = short_round_trip(df)
    n_short = int(short.sum())
    if n_short:
        df = df.loc[~short].reset_index(drop=True)
    if cols is not None:
        df = df[cols]
    df.attrs["짧은왕복_제외"] = n_short
    return df


# ---- 대여소별 대여가능 수량(1시간) OA-22382 ------------------------------------------
AVAILABILITY_COLUMNS = {
    "일시": "날짜",
    "대여소번호": "대여소번호",
    "대여소명": "대여소명",
    "시간대": "시간대",
    "거치대수량": "거치대수량",
}
# "거치대수량"은 원본 컬럼명 그대로다. 데이터셋 이름은 "대여가능 수량"이다(그 시각 대여소에 있는 자전거 수).
AVAILABILITY_DEFAULT_COLUMNS = ("일시", "대여소번호", "거치대수량")
AVAILABILITY_CATEGORIES = ("대여소번호", "대여소명")


def _clean_availability(chunk: pd.DataFrame) -> pd.DataFrame:
    out = chunk.copy()
    date = pd.to_datetime(out["날짜"].str.strip(), format="%Y-%m-%d", errors="coerce")
    hour = _to_number(out["시간대"], "Int8")
    out["일시"] = date + pd.to_timedelta(hour.astype("float64"), unit="h")
    out["날짜"] = date
    out["시간대"] = hour
    if "대여소번호" in out:
        out["대여소번호"] = normalize_station_id(out["대여소번호"])
    if "거치대수량" in out:
        out["거치대수량"] = _to_number(out["거치대수량"], "Int16")
    if "대여소명" in out:
        out["대여소명"] = out["대여소명"].str.strip()
    return out


def iter_availability(
    year: int,
    months: Iterable[str] | None = None,
    columns: Iterable[str] = AVAILABILITY_DEFAULT_COLUMNS,
    chunksize: int = 2_000_000,
) -> Iterator[tuple[str, pd.DataFrame]]:
    """대여가능 수량 zip(분기별)을 풀지 않고 청크로 읽는다. ("2024-01", 청크)를 내놓는다.

    2024-04 파일은 4월 20일부터만 들어 있다(받은 파일 기준). 하루 평균을 낼 때 기간을 맞출 것.
    """
    cols = list(columns)
    _check_columns(cols, ["일시", *AVAILABILITY_COLUMNS.values()])
    read = set(cols) - {"일시"} | {"날짜", "시간대"}  # 일시는 날짜 + 시간대로 만든다

    def clean(chunk: pd.DataFrame) -> pd.DataFrame:
        return _clean_availability(chunk)[cols]

    yield from _iter_month_chunks(
        "availability", year, months, AVAILABILITY_COLUMNS, read, clean, chunksize
    )


def availability_to_parquet(
    year: int,
    months: Iterable[str] | None = None,
    columns: Iterable[str] = AVAILABILITY_DEFAULT_COLUMNS,
    overwrite: bool = False,
) -> list[Path]:
    """대여가능 수량 한 해를 data/interim/availability/YYYY-MM.parquet로 바꾼다."""
    out_dir = config.DATA_INTERIM / "availability"
    todo = _months_to_build("availability", year, months, out_dir, overwrite)
    if not todo:
        return []
    return _write_monthly_parquet(iter_availability(year, todo, columns), out_dir)


def load_availability(
    months: Iterable[str] | None = None,
    columns: Iterable[str] | None = None,
    filters: list | None = None,
) -> pd.DataFrame:
    """availability_to_parquet()로 만든 parquet를 읽는다."""
    return _read_monthly_parquet(
        config.DATA_INTERIM / "availability",
        months,
        columns,
        filters,
        AVAILABILITY_CATEGORIES,
    )


# ---- 중간·결과 파일 저장 ---------------------------------------------------------
def _parquet_path(name: str, where: str) -> Path:
    base = {"processed": config.DATA_PROCESSED, "interim": config.DATA_INTERIM}.get(
        where
    )
    if base is None:
        raise ValueError('where는 "processed" 또는 "interim"')
    return base / (name if name.endswith(".parquet") else f"{name}.parquet")


def save_parquet(df: pd.DataFrame, name: str, where: str = "processed") -> Path:
    """data/processed/(기본, git에 올라감) 또는 data/interim/(git 제외)에 parquet로 저장한다.

    processed/는 공개 저장소에 올라가므로 역사마스터 원본처럼 재배포가 안 되는 데이터는
    where="interim"에 둔다.
    """
    path = _parquet_path(name, where)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def read_parquet(name: str, where: str = "processed", **kwargs) -> pd.DataFrame:
    """save_parquet()로 저장한 파일을 읽는다. columns=[...], filters=[...]를 넘길 수 있다."""
    return pd.read_parquet(_parquet_path(name, where), **kwargs)
