"""프로젝트 공통 설정: 폴더 경로, 팀이 정한 판정 기준, 그래프에 적을 기준·출처 문구.

노트북에서:
    import sys; sys.path.append("..")
    from src import config
    config.DATA_RAW / "stations"
"""

from __future__ import annotations

from pathlib import Path

# ---- 경로 -----------------------------------------------------------------
# src/의 부모 폴더가 프로젝트 루트다. 어느 PC, 어느 폴더에서 노트북을 열어도 같은 위치를 가리킨다.
ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"  # 원본. 읽기만 한다
DATA_INTERIM = (
    ROOT / "data" / "interim"
)  # 대여이력 parquet 같은 큰 중간 결과 (git 제외)
DATA_PROCESSED = (
    ROOT / "data" / "processed"
)  # 분석용 결과 (git 포함, 공개 저장소에 올라감)
# 분석 그림. 노트북마다 figures/<노트북 파일 이름>/에 저장한다 (viz.setup_plot(notebook=...), viz.save_fig)
FIGURES = ROOT / "figures"

# ---- 팀이 정한 값 ------------------------------------------------------------
# README "판정 기준" 표와 같은 값이다. 바꿀 때는 README와 여기를 같이 고친다.
# 출퇴근 노선 반복 기준: 한 달 평일 중 (그 달 평일 수 − 2)일 이상 출근 구간이나 퇴근 구간에 나타난 노선.
# 연차·병가 등으로 한 달에 이틀까지는 빠질 수 있다고 본다. 평일 수는 공휴일을 뺀 날 수다. (2026-11-29)
# 반복은 1시간 단위가 아니라 출근(COMMUTE_AM_HOURS)·퇴근(COMMUTE_PM_HOURS) 구간 단위로 센다.
# 구간 안이면 몇 시에 탔든 같은 날로 센다: 07:50에 탄 날과 08:10에 탄 날은 둘 다 출근 구간 출현. (2026-11-29)
COMMUTE_ABSENT_DAYS = 2
# 한 달에 15일 이하로 나타난 노선은 평일 수와 상관없이 출퇴근 노선이 아니다(최소 16일).
# 평일이 17일 이하인 달(2022~2026년에는 2026년 2월뿐)에만 위 기준보다 엄격해진다. (2026-11-29)
COMMUTE_MIN_DAYS = 16
# 출퇴근 노선은 달마다 따로 판정한다: 그 달 위 기준을 넘은 (구간, 노선)이 그 달의 출퇴근 노선이고,
# 다른 달·다른 해에도 반복됐는지는 보지 않는다. 여러 해에 모두 나온 노선만 남기면 기간 중에 새로 생기거나
# 없어진 출퇴근 노선이 여가·생활로 섞이기 때문이다. 2026년 상반기도 같은 방식이다. (2026-12-01.
# 그전에는 해마다 판정해 2024·2025년 모두 출퇴근 노선인 것만 썼다)
# 출퇴근 시간대. 시간대 h는 h:00~h:59를 뜻한다(7 → 07:00~07:59). 끝 시각은 넣지 않는다:
# 09:00, 20:00에 탄 이용은 "그 외"다. (2026-11-29)
COMMUTE_AM_HOURS: tuple[int, ...] = (7, 8)  # 출근 구간 07:00~08:59
COMMUTE_PM_HOURS: tuple[int, ...] = (17, 18, 19)  # 퇴근 구간 17:00~19:59
COMMUTE_HOURS: tuple[int, ...] = COMMUTE_AM_HOURS + COMMUTE_PM_HOURS
# 이용 유형. 여가와 생활은 데이터로 확실히 나누기 어려워 하나로 묶는다. 출퇴근이 아니면 모두 여가·생활. (2026-11-29)
# 출퇴근 시간대 밖 이용은 같은 노선이 반복돼도 출퇴근으로 보지 않고 여가·생활에 넣는다. (2026-11-29)
COMMUTE = "출퇴근"
LEISURE = "여가·생활"
USE_TYPES = (COMMUTE, LEISURE)
# 연령대는 10살 단위(~10대, 20대 … 60대, 70대이상)로 자른다. 대여이력은 생년으로 나이를 구해 같은 구간에 넣는다.
# 나이가 이 범위 밖이면 생년이 잘못된 값(0, 1901, 2099 등)으로 보고 '기타'에 넣는다. (2026-11-29)
# 2024-12 대여이력에서 12세 이하는 640건, 13세는 2,871건으로 13세부터 갑자기 늘어난다.
# '기타'는 연령을 쓰는 분석에서만 뺀다(loaders.drop_other_age). 전체 이용량·이용 유형 집계에는 남긴다. (2026-11-29)
# 연령대 표에 없는 코드(신규가입자 2025-04-07~09의 'AGE_009' 5건 등)도 이상치로 보고 '기타'와 같이 뺀다. (2026-11-29)
RENT_AGE_RANGE = (13, 99)
# 대여소 단위 분석(③ 대여소 군집·지도, 통근 지수)에서는 그 달 대여가 이 건수 이하인 대여소를 그 달 뺀다
# (routes.station_rentals). 노선에는 이용 건수로 빼는 기준을 두지 않는다. (2026-11-29)
STATION_LOW_USE_RENTALS = 5
# 대여이력에서 같은 대여소에 이 분 이하로 반납한 기록(짧은 왕복)은 대여로 세지 않는다. 빌렸다가 곧바로 돌려준
# 기록으로 본다. 2026년 월별 csv에만 상반기 520,794건 들어 있고, 2024·2025년 파일(24달 모두 0건)과
# 월별 이용정보(OA-15248)에는 없다(02 5-1, #36). loaders.load_rent_history()가 기본으로 뺀다. (2026-12-03, #40)
SHORT_ROUND_TRIP_MAX_MIN = 1
# 추세·예측 기간. 전체·연령대별 이용량과 신규가입자는 2022년 1월부터, 출퇴근·여가·생활 유형별 이용량은
# 대여소 정보가 있는 2024년 1월부터 본다. 끝은 둘 다 2026년 6월이다. (2026-11-29)
TREND_PERIOD = ("2022-01-01", "2026-06-30")  # 전체·연령대별 이용량, 신규가입자
TYPE_TREND_PERIOD = ("2024-01-01", "2026-06-30")  # 출퇴근·여가·생활 유형별 이용량
# 역 거리 구분(③ 선택 분석): 300m 이하 "역 인근", 1km 초과 "역에서 먼", 그 사이 "중간". (2026-11-29)
NEAR_STATION_M = 300  # 역 인근 반경, m
FAR_STATION_M = 1000  # 이보다 멀면 "역에서 먼" 대여소, m

# 아직 정하지 않은 것(README "판정 기준"의 "아직 정하지 않은 것" 표)은 상수가 없다. 정하면 위에 더하고 README도 고친다.

NOTE_PARTS = ("hours", "routes", "stations", "proximity")


def criteria_note(*parts: str) -> str:
    """그래프·표 아래에 붙일 판정 기준 문구. 결과마다 판정 기준을 함께 적는다(README "해석 원칙과 한계").

    parts: "hours"(출퇴근 시간대), "routes"(출퇴근 노선), "stations"(저이용 대여소 제외),
    "proximity"(역 거리 구분) 중 그 결과에 쓴 것. 생략하면 "hours", "routes".
    """
    parts = parts or ("hours", "routes")
    bad = [p for p in parts if p not in NOTE_PARTS]
    if bad:
        raise ValueError(f"없는 기준 {bad}. 쓸 수 있는 것: {list(NOTE_PARTS)}")
    am = f"{COMMUTE_AM_HOURS[0]:02d}~{COMMUTE_AM_HOURS[-1] + 1:02d}시"
    pm = f"{COMMUTE_PM_HOURS[0]:02d}~{COMMUTE_PM_HOURS[-1] + 1:02d}시"
    text = {
        "hours": f"출퇴근 시간대 {am}·{pm}",
        "routes": (
            f"출퇴근 노선은 그 달 평일 수 − {COMMUTE_ABSENT_DAYS}일(최소 {COMMUTE_MIN_DAYS}일) 이상 반복"
            "(달마다 판정)"
        ),
        "stations": f"한 달 대여 {STATION_LOW_USE_RENTALS}건 이하 대여소 제외",
        "proximity": f"역 인근 {NEAR_STATION_M}m 이하, 역에서 먼 대여소 {FAR_STATION_M / 1000:g}km 초과",
    }
    return "기준: " + ", ".join(text[p] for p in parts)


# ---- 데이터 출처 ------------------------------------------------------------
# viz.add_source(fig, "rent_history", "stations")처럼 키로 쓴다. README "데이터 출처" 표와 같은 이름이다.
SOURCES: dict[str, str] = {
    "usage_monthly": "서울 열린데이터광장 「서울시 공공자전거 따릉이 이용정보(월별)」(OA-15248)",
    "new_members": "서울 열린데이터광장 「서울시 공공자전거 따릉이 신규가입자 정보(일별)」(OA-15243)",
    "rent_history": "서울 열린데이터광장 「서울시 공공자전거 따릉이 대여이력 정보」(OA-15182)",
    "availability": "서울 열린데이터광장 「서울시 대여소별 공공자전거 따릉이 대여가능 수량」(OA-22382)",
    "stations": "서울 열린데이터광장 「서울시 공공자전거 따릉이 대여소 정보」(OA-13252)",
    "subway_ridership": "서울 열린데이터광장 「서울교통공사 역별 일별 시간대별 승하차인원」(OA-12921)",
    "subway_stations": "서울 열린데이터광장 「서울시 역사마스터 정보」(OA-21232)",
    "asos": "기상청 날씨누리 「과거관측(요소별)」 서울(108) 지점",
    "holidays": "우주항공청 월력요항(관보), 관공서의 공휴일에 관한 규정",
    "osm": "© OpenStreetMap contributors",
}
