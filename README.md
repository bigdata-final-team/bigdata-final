<div align="center">

# 🚲 bigdata-final

**따릉이는 출퇴근에 얼마나 쓰이고 있고, 앞으로 늘어날까** (가제)

빅데이터분석 기말 팀프로젝트 · 반복 노선으로 본 서울시 공공자전거 따릉이의 출퇴근 이용과 이용 방향 예측

[![CI](https://github.com/bigdata-final-team/bigdata-final/actions/workflows/ci.yml/badge.svg)](https://github.com/bigdata-final-team/bigdata-final/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![Prophet](https://img.shields.io/badge/Prophet-time%20series-0467DF)

[주제](#주제) · [분석 흐름](#분석-흐름) · [데이터 출처](#데이터-출처) · [환경](#환경) · [폴더 구조](#폴더-구조) · [작업 흐름](#작업-흐름) · [협업 규칙](CONTRIBUTING.md)

</div>

## 주제

따릉이 이용 데이터를 여러 각도로 나눠 보고, 따릉이가 지금 무엇에 쓰이고 있는지와 앞으로 어떤 이용이 늘거나 줄지를 예측합니다.

1. **현재 이용 실태** — 따릉이 이용을 출퇴근과 여가·생활 이용으로 나누고, 유형별 규모와 특징을 비교해 현재 이용 결과를 산출한다
2. **이용 방향 예측** — 이용 유형별·연령대별 추세를 학습해 어떤 이용이 증가하고 어떤 이용이 감소할지 예측한다

### 출퇴근 이용을 찾는 방법

데이터에는 이용 목적이 없습니다. 그래서 대여이력의 노선(대여 대여소 → 반납 대여소)을 단위로 보고, **평일 출근 시간이나 퇴근 시간에 반복해서 나타나는 노선**을 출퇴근 노선으로 봅니다. 반복은 1시간 단위가 아니라 출근 구간(07~09시)과 퇴근 구간(17~20시) 단위로 셉니다. 한 달 평일 중 (평일 수 − 2)일 이상 나타나야 반복으로 칩니다(연차 등으로 이틀까지 빠질 수 있다고 봄). 15일 이하로 나타난 노선은 출퇴근으로 보지 않습니다. 판정은 달마다 따로 해서, 그 달 반복된 노선이 그 달의 출퇴근 노선입니다(기간 중에 새로 생기거나 없어진 출퇴근 노선도 그 달에는 출퇴근으로 잡힌다).

```text
예) 평일 출근 시간(07~09시)에 A 대여소 → B 대여소 이동이 거의 매일 나타나고
    (07:50에 탄 날, 08:20에 탄 날 모두 같은 출근 구간으로 센다),
    퇴근 시간(17~20시)에 B → A 이동도 반복된다  →  출퇴근 노선
```

출퇴근 노선의 수와 이용 건수를 셉니다. 출퇴근 노선이 아닌 이용(주말 이용, 왕복 이용, 출퇴근 시간대 밖 이용, 반복되지 않는 평일 이용 등)은 여가와 생활을 확실히 나누기 어려워 모두 **여가·생활** 이용으로 묶습니다.

> "날씨가 좋으면 많이 탄다", "20대가 가장 많이 탄다"처럼 당연한 결과는 결론으로 삼지 않습니다. 날씨는 결론의 근거로 삼지 않고, 예측의 보조 변수와 증감을 읽을 때의 참고 자료로만 씁니다.

### 분석 질문

새 분석을 추가할 때는 아래 질문 중 어디에 답하는지 먼저 밝힙니다.

| 질문 | 보는 것 | 단계 |
|------|---------|:----:|
| 얼마나 타는가 | 연도별·월별 이용건수와 신규가입(늘고 있나 줄고 있나), 정기권 비중, 이용 대여소 수 | ① |
| 무엇에 타는가 | 출퇴근 노선 수, 출퇴근과 여가·생활 이용 비중 | ② ③ |
| 어디서 타는가 | 출퇴근 노선과 여가·생활 이용이 몰리는 대여소 | ② ③ |
| 누가 타는가 | 연령대·성별 구성과 그 변화(①), 연령대·성별마다 이용 유형 구성과 그 변화, 연령대별 신규가입자(④) | ① ④ |
| 앞으로 어떤 이용이 늘고 줄까 | 유형별·연령대별 추세 예측 | ⑤ |

## 분석 흐름

분석에 앞서 `01_preprocessing.ipynb`에서 원본을 분석용 표로 만들어 `data/processed/`에 저장합니다. 01은 분석 노트북마다 절을 나눠, 그 노트북에 필요한 전처리만 자기 절에 추가합니다([협업 규칙](CONTRIBUTING.md#노트북-규칙)). 지금은 02용 절(월별 이용건수·신규가입 집계)과 03·04용 절(대여이력 → 월별 parquet 변환, 출퇴근 노선 판정과 이용 유형 집계)이 있습니다. 05는 03·04용 절이 만든 `use_type_age_monthly`를 씁니다. 아래 ①~⑤는 노트북 `02`~`06`입니다.

1. **이용현황** · `02_usage.ipynb`
   - 따릉이 이용이 늘고 있는지 줄고 있는지 판단한다. 공개 데이터에는 고유 이용자 수가 없어 이용건수와 신규 가입건수로 본다
   - 연도별 비교는 12달이 다 있는 해(2022~2025년)와 상반기끼리(2026년 포함), 월별 비교는 같은 달끼리(전년 동월) 한다. 12개월 평균으로 추세가 꺾인 때를 본다
   - 보조 지표: 정기권 비중, 이용 대여소 수와 대여소당 이용건수 (대여소가 줄어서 이용이 줄었는지)
   - 누가 타는가(기초): 연령대·성별 구성과 그 변화, 연령대 × 성별, 신규가입자의 연령대·성별. 이용 유형과 엮은 깊은 분석은 ④
   - 늘고 있는지 줄고 있는지의 판단과 프로젝트 질문은 노트북 5절에 적는다. 판단 옆에 기간별 강수일수를 참고로 둔다(날씨의 몫은 ⑤). 이 README의 주제 문구는 팀에서 그 판단을 확인한 뒤 고친다
   - 대여이력(③)과 2026년 상반기 증가율이 다른 이유(대여이력 2026년분의 짧은 왕복)는 5-1에 적는다
2. **출퇴근 노선 판별** · `03_routes.ipynb` (핵심)
   - 대여이력을 달 × 시간 구간(출근·퇴근·그 외) × 노선(대여 대여소 → 반납 대여소)으로 집계한다
   - 월별 판정: 그 달 평일 중 (평일 수 − 2)일 이상, 최소 16일 출근 구간이나 퇴근 구간에 나타나는 노선을 표시한다
   - 달마다 따로 판정한다. 그 달 월별 판정을 넘은 노선이 그 달의 출퇴근 노선이고, 다른 달·다른 해에도 반복됐는지는 보지 않는다
   - 출근 A → B, 퇴근 B → A처럼 반대 방향이 함께 반복되면 출퇴근 근거를 보강한다
   - 평일에 출퇴근 노선으로 탄 이용이 아니면 모두 여가·생활로 묶는다 (주말·공휴일 이용, 왕복 이용, 출퇴근 시간대 밖 이용 포함)
   - 출퇴근 노선 수와 노선별 이용 건수를 산출한다
   - 교차 확인: 대여이력을 시간대별로 세어, 주말을 여가 기준선으로 삼아 구한 통근 비중과 비교한다 (`metrics`)
3. **출퇴근 vs 여가·생활 비교, 현재 이용 결과** · `04_compare.ipynb`
   - 유형별 시간대·요일 분포, 이용시간·이동거리 비교. 대여이력에는 이용권 컬럼이 없어 유형별 정기권 비중은 비교하지 않는다 (이용권 구성은 ① 02 4-1과 ⑤ 06 3절에서 본다. 월별 이용정보는 대여소 × 이용권이라 출퇴근·여가·생활로 나눌 수 없다)
   - 대여소 유형 군집(K-means). 기대 유형은 출퇴근형·여가·생활형이고, 이름은 결과를 보고 붙인다. 그 달 대여 5건 이하인 대여소는 뺀다
   - 지도: 출퇴근 노선, 여가·생활 이용이 몰리는 대여소
   - (선택) 출퇴근 노선의 출발·도착 대여소가 지하철역 인근인지
   - 산출: 현재 이용 구성(출퇴근과 여가·생활 이용 건수와 비중, 출퇴근 노선 수)을 해마다 낸다(2024·2025년, 2026년 상반기는 전년 상반기와 비교)
4. **연령대별** · `05_age.ipynb`
   - "누가 가장 많이 타는가"가 아니라 연령대마다 무엇에 타는지를 본다. 출퇴근을 중심으로 본다
   - ①에서 본 연령대·성별 구성의 변화가 어떤 이용 유형에서 오는지 본다. 성별도 같은 방식으로 보고, 성별 결측은 빼되 결측 비중을 함께 적는다. ①의 7절에 넘긴 질문이 있다
   - 연령대는 10살 단위(~10대, 20대 … 60대, 70대이상)로 자른다. 연령대 '기타'(생년 오류 포함)와 연령대 표에 없는 코드(이상치)는 여기서만 뺀다
   - 연령대 × 이용 유형(출퇴근, 여가·생활) 교차, 연령 구성의 연도별 변화
   - 연령대의 출퇴근 비중을 "출퇴근 시간대 비중 × 그 시간대 중 반복 노선 비중"으로 나눠, 출퇴근 비중이 낮은 연령대가 그 시간에 덜 타는지, 타도 같은 노선을 덜 반복하는지 본다. 출근·퇴근 시간대도 따로 나눈다. `use_type_age_monthly`에는 평일·주말 구분이 없어 출퇴근 시간대에 주말·공휴일 이용(연령대 전체로 18~21%)도 들어간다
   - 데이터: 연령대 × 이용 유형은 01의 3절이 대여이력으로 만든 `use_type_age_monthly`(2024년 1월~2026년 6월. 노선 판정이 대여이력에만 있어서), 2022년부터의 연령 구성은 `usage_monthly_agg`, 신규가입자는 `new_members_monthly`, 출퇴근 시간대의 주말·공휴일 몫은 `use_type_time_monthly`(연령대 없음)
   - 신규가입자의 연령대 구성과 연도별 변화를 이용 쪽 연령 구성 변화와 나란히 본다. 이용 구성의 변화가 새로 가입한 연령대에서 오는지 확인하는 보조 자료다. 신규가입자에는 이용 유형이 없어 연령대로만 나눈다. 기간은 2022년 1월~2026년 6월 (`loaders.load_new_members(*config.TREND_PERIOD)`)
   - 출퇴근 건수는 판정 기준(그 달 평일 수 − 2일) 때문에 비 오는 날이 많은 기간에 덜 잡힌다. 그래서 출퇴근은 기간끼리의 건수 증감보다 같은 기간 안의 연령대끼리(유형 안의 연령 구성)로 견준다. 노선 판정 없이 시간대로만 나눈 연령 구성으로 검산한다
   - 지금 있는 것: 1~6절. 02 7절에서 넘긴 질문 4개의 답과 06으로 넘길 것은 6절에 있다
5. **이용 방향 예측** · `06_forecast.ipynb`
   - 이용 유형별·연령대별 시계열을 만들고 Prophet으로 추세와 계절성을 분해한다
   - 기간: 전체·연령대별 이용량은 2022년 1월부터, 출퇴근·여가·생활 유형별 이용량은 대여소 정보가 있는 2024년 1월부터
   - 날씨(ASOS)는 강수일수만 보조 변수로 넣어 날씨 효과를 뺀 추세를 본다. 앞날의 날씨는 모르므로 예측하는 달에는 평년값(학습 기간 같은 달 평균)을 넣는다. 평균기온·평일수와 설·추석(1-4)은 넣으면 정확도가 오히려 낮아져 넣지 않는다
   - 두 시점에서 검증한다: 2024년까지로 학습해 2025년을, 2025년까지로 학습해 2026년 1~6월을 예측하고 실제값과 MAPE로 비교한다. 기준선은 "전년 같은 달 그대로"이고, 두 검증의 평균 MAPE가 가장 낮은 설정으로 이후 기간의 증가·감소 방향을 제시한다
   - 지금 있는 것
     - 1절 전체 이용건수의 월별 감소폭 예측(전년 같은 달 대비). 1-1에서 강수일수 있음·없음 × 추세 유연성(`changepoint_prior_scale`) 6단계를 두 시점에서 검증하고, 1-2에서 고른 설정(강수일수, 추세 유연성 0.5)으로 앞으로 12개월을 예측하고, 1-3에서 강수일수만 바꾼 시나리오로 날씨에 따른 폭을 본다. 1-4에서 설·추석(든 달 표시, 연휴 중 평일 수)을 더해 보면 두 검증 평균 MAPE가 나빠져(고른 설정 7.0% → 9.2% 이상) 넣지 않는다. ①의 판단(줄고 있다, 2026년 상반기에 멈췄다)을 이어받는다. 결과는 추세 유연성에 민감해서 그 점을 함께 적는다
     - 2절 연령대 구성 비중 예측(④에서 넘김). 연령대별 건수를 따로 예측하면 합이 1절과 맞지 않아, 비중을 예측하고 달마다 일곱 연령대 합이 100%가 되게 나눈다
     - 3절 이용권 구성 예측(정기권·일일권·비회원 일일권). 2절과 같은 방법이고, 이용권별 건수는 1절 전체 예측 × 비중이라 합이 1절과 같다
   - 다음에 더할 것: 남은 후보와 고른 근거는 노트북 맨 아래 「다음에 더할 절」(2026-12-01·02 탐색). 신규가입 예측은 오차가 15~30%로 커 방향만 적고 절로 만들지 않았다. 출퇴근·여가·생활 월별 예측은 30달뿐이라 정확도가 기준선보다 낮아 미룬다
   - 기계학습 후보 (LightGBM, 같은 메모): 대여이력의 일별 이용건수(912일) × 일별 날씨로 날씨를 뺀 증감 구하기(월 MAPE 2.6%, 기준선 4.7%. 2026년 짧은 왕복을 빼기 전 탐색값이라 #40 뒤에 다시 계산), 출퇴근 노선이 다음 달에도 유지되는지 분류(AUC 0.816). 대여소 × 월 이용건수 예측은 기준선보다 못하고, 대여소마다의 감소는 대여소 성격으로 설명되지 않아(R² −0.13) 하지 않는다

**제외·축소한 것**

- 자치구별 공간 확산: 제외
- 지하철 연계: ③의 선택 항목 (출퇴근 노선 해석 보조)
- 공급 신뢰성(대여가능 수량): 여유가 있을 때만
- 날씨: ⑤ 예측의 보조 변수. ①(02 5절)에서는 기간별 강수일수를 판단 옆에 참고로만 두고, ④(05 1-3)에서는 출퇴근 비중과 강수일수가 함께 움직이는지 본다
- 기계학습 모델(XGBoost·LightGBM 등): 시간이 되면 추가. ⑤의 월별 추세 예측은 Prophet으로 하고, 기계학습은 일별 이용건수의 날씨 효과 빼기와 출퇴근 노선 유지 분류를 후보로 둔다 (`06_forecast.ipynb` 맨 아래 메모)
- 시간대별 이용정보(OA-15245): 쓰지 않음. 반납 대여소가 없어 노선 판정(②)을 할 수 없다. 시간대별 이용은 받아 둔 대여이력으로 구한다

## 판정 기준

노트북마다 값을 따로 적지 말고 `src/config.py`의 상수를 불러 씁니다. 값을 바꿀 때는 이 표와 그 파일만 고칩니다.

### 정한 것 (2026-11-29)

| 항목 | 기준 | `src` | 단계 |
|------|------|-------|:----:|
| 출퇴근 시간대 (출근·퇴근 구간) | 출근 **07:00~08:59**, 퇴근 **17:00~19:59** (07~09시, 17~20시. 끝 시각은 넣지 않아 09:00·20:00은 '그 외') | `config.COMMUTE_AM_HOURS = (7, 8)`, `config.COMMUTE_PM_HOURS = (17, 18, 19)` | ② ⑤ |
| 반복을 세는 시간 단위 | 1시간 단위가 아니라 **출근 구간·퇴근 구간** 단위. 구간 안이면 몇 시에 탔든 같은 날로 센다 (07:50에 탄 날과 08:10에 탄 날은 둘 다 출근 구간 출현). 출근과 퇴근은 따로 판정한다 | `calendar_kr.time_band()`, `routes.flag_repeated_routes()` | ② |
| 출퇴근 노선 반복 기준 (월별 판정) | 한 달 평일(공휴일 제외) 중 **(그 달 평일 수 − 2)일 이상** 출근 구간이나 퇴근 구간에 나타난 노선. 연차 등으로 한 달에 이틀까지는 빠질 수 있다고 본다. 달마다 따로 판정한다 (예: 2024년 12월은 평일 21일이라 19일 이상) | `config.COMMUTE_ABSENT_DAYS = 2` | ② |
| 출퇴근 노선 최소 출현일수 | 한 달에 **15일 이하**로 나타난 노선은 평일 수와 상관없이 출퇴근이 아니다(최소 16일). 평일이 17일인 2026년 2월에만 위 기준보다 엄격해진다 | `config.COMMUTE_MIN_DAYS = 16` | ② |
| 노선 판정 기간 | **달마다 따로 판정**한다. 그 달 월별 판정을 넘은 (구간, 노선)이 그 달의 출퇴근 노선이고, 다른 달·다른 해에도 반복됐는지는 보지 않는다. 여러 해에 모두 나온 노선만 남기면 기간 중에 새로 생기거나 없어진 출퇴근 노선이 여가·생활로 섞이기 때문이다. 2026년 상반기도 같은 방식이다 (2026-12-01 정함. 그전에는 해마다 판정해 2024·2025년 모두 출퇴근 노선인 것만 썼다) | `routes.flag_repeated_routes()` | ② ③ ④ ⑤ |
| 이용 유형 | **출퇴근**과 **여가·생활** 두 가지. 여가와 생활은 데이터로 확실히 나누기 어려워 하나로 묶는다. 평일에 출퇴근 노선으로, 그 노선이 반복된 구간에 탄 이용이 아니면 모두 여가·생활. 출퇴근 시간대 밖 이용은 같은 노선이 반복돼도 여가·생활 | `config.USE_TYPES`, `routes.use_type()` | ② ③ ④ ⑤ |
| 연령대 구간 | 10살 단위: ~10대, 20대 … 60대, 70대이상 (월별 이용정보·신규가입자와 같은 구간). 대여이력은 대여 연도 − 생년으로 나이를 구해 같은 구간에 넣고, 13~99세 밖이면 생년 오류로 보고 '기타'에 넣는다 | `config.RENT_AGE_RANGE`, `loaders.age_band()` | ④ |
| 연령대 '기타'·이상치 | 연령을 쓰는 분석(④ 등)에서만 '기타' 행과 연령대 표에 없는 코드(신규가입자 2025-04-07~09의 `AGE_009` 5건 등)를 뺀다. 전체 이용량·이용 유형 집계에는 남긴다 | `loaders.drop_other_age()` | ① ④ ⑤ |
| 성별 결측 | 성별이 빈 이용은 성별을 쓰는 분석에서만 빼고, 기간마다 결측 비중을 함께 적는다. 전체 이용량·연령대 집계에는 남긴다. 결측 비중이 기간마다 달라 남녀 **건수**의 증감률은 결측이 줄어든 만큼 부풀려지므로, 기간끼리는 **비중**으로 비교한다 | 없음 (노트북에서 `df[df["성별"].notna()]`) | ① ④ |
| 이용이 적은 대여소 | 그 달 대여가 **5건 이하**인 대여소는 대여소 단위 분석(③ 대여소 군집·지도, 통근 지수)에서 그 달 뺀다. 노선에는 이용 건수로 빼는 기준을 두지 않는다 | `config.STATION_LOW_USE_RENTALS = 5`, `routes.station_rentals()` | ② ③ |
| 추세·예측 기간 | 전체·연령대별 이용량, 신규가입자: **2022년 1월~2026년 6월**. 출퇴근·여가·생활 유형별 이용량: 대여소 정보가 있는 **2024년 1월~2026년 6월** | `config.TREND_PERIOD`, `config.TYPE_TREND_PERIOD` | ① ④ ⑤ |
| 예측용 유형별 시계열 | **대여이력**에 위 노선 판정과 이용 유형을 적용해 달마다 출퇴근·여가·생활 이용건수를 센다. 기간은 위 유형별 추세·예측 기간(2024년 1월~2026년 6월). 시간대별 이용정보(OA-15245)는 반납 대여소가 없어 노선 판정을 할 수 없으므로 쓰지 않는다 (2026-12-01 정함) | `routes.use_type_counts()`, `config.TYPE_TREND_PERIOD` | ⑤ |
| 역 거리 구분 (선택 분석) | 역 인근 **300m 이하**, 역에서 먼 대여소 **1km 초과**, 그 사이는 '중간'. 역사마스터의 역 대표 좌표까지 거리 | `config.NEAR_STATION_M = 300`, `config.FAR_STATION_M = 1000` | ③ |
| 현재 이용 결과 기간 | ③ 산출(현재 이용 구성: 출퇴근·여가·생활 건수와 비중, 출퇴근 노선 수)을 **해마다** 낸다. 12달이 다 있는 2024·2025년과 2026년 상반기이고, 2026년 상반기는 2025년 상반기와 비교한다(02·05와 같은 기간 나누기). 30달을 합친 값만 내지 않는다 (2026-12-02 정함) | `periods.with_periods()` | ③ |

### 아직 정하지 않은 것

이 항목에 기대는 결과에는 아직 정하지 않았다는 점을 표시하고, 정하면 위 표와 `src/config.py`로 옮깁니다. 지금은 없습니다.

판정 기준에 따라 출퇴근 노선 수가 달라지므로, 빠져도 되는 날 수(`flag_repeated_routes(stats, absent_days=0)`, `absent_days=4` 등)를 바꿔 가며 결과가 얼마나 변하는지도 함께 보여 줍니다. 발표 전 선행연구를 RISS·DBpia에서 추가로 찾습니다.

## 해석 원칙과 한계

- 대여이력에는 이용자를 구분하는 컬럼이 없습니다 (사람에 관한 것은 생년·성별·이용자종류뿐, 2024~2026년 파일로 확인). 그래서 같은 노선을 반복해서 탄 사람이 같은 사람인지 확인할 수 없습니다. 출퇴근 노선은 "출퇴근으로 볼 수 있는 반복 패턴"으로 표현하고, 인과로 단정하지 않습니다.
- 같은 이유로 공개 데이터에는 고유 이용자 수가 없습니다. 이용자의 변화는 이용건수(한 사람이 여러 번 타면 여러 건)와 신규 가입건수로 봅니다.
- 성별이 빈 이용이 많습니다. 월별 이용정보에서 이용건수의 34.6%(2022년)에서 25.3%(2025년)로 줄었고, 연령대마다 다릅니다(2025년 20대 30.4%, ~10대 1.1%). 대여이력도 비슷합니다(2025년 6월 약 26%). 결측을 뺀 성비의 변화에는 결측이 줄어든 영향이 섞일 수 있어, 성별이 거의 빠짐없는 신규가입자의 성비와 함께 봅니다.
- 출퇴근과 여가·생활 구분은 노선·요일·시간대로 추정한 값입니다. 결과마다 판정 기준을 함께 적습니다 (`config.criteria_note()`).
- 출퇴근 노선은 달마다 따로 판정합니다(그 달 반복된 노선). 그래서 이용이 줄면 반복 기준을 넘는 노선도 줄어, 출퇴근 이용이 여가·생활보다 더 크게 준 것처럼 보일 수 있습니다. 출퇴근 이용의 증감은 판정 기준(빠져도 되는 날 수)을 바꿔 본 민감도와 함께 해석합니다.
- 예측은 과거 추세를 늘린 것이라 요금 개편이나 대여소 증설 같은 정책 변화는 반영하지 못합니다.
- 날씨는 기상청 ASOS 서울(108) 관측소 한 곳의 값으로 서울 전체를 대신합니다.
- 대여소 정보는 6월·12월 기준 스냅샷이라, 기간 중 생기거나 없어진 대여소는 시점이 어긋날 수 있습니다.
- 대여이력 2026년분(월별 csv)에는 같은 대여소에 1분 이하로 반납한 기록(짧은 왕복)이 상반기에 520,794건 들어 있습니다. 2024·2025년 파일과 월별 이용정보에는 없어서, 2026년에는 대여이력이 월별 이용정보보다 달마다 2.8~3.2% 많습니다. 그래서 대여이력으로 낸 2026년 상반기 증가율이 부풀어 보입니다(+4.4%, 짧은 왕복을 빼면 +1.5%, 월별 이용정보 +1.4%). 전체 이용의 증감은 월별 이용정보(02) 숫자를 쓰고, 대여이력으로 낸 2026년 값은 이 기록을 뺀 뒤에 씁니다 (02 5-1, [#40](https://github.com/bigdata-final-team/bigdata-final/issues/40)).
- 지하철 자료를 쓸 때는 서울교통공사 1~8호선 중 공사 관할 구간만 포함된다는 점을 적습니다.
- 신규가입자는 가입 건수라서 실제 이용량과 다르고, 출퇴근·여가·생활로 나눌 수 없습니다. 2025년 4월부터 연령대 '기타'가 월 가입의 4~10%로 늘었습니다 (그전에는 0.2% 안팎). '기타'를 빼고 구한 연령 구성을 2025년 4월 전후로 비교할 때는 '기타' 비중을 함께 적습니다.
- 그래프·표마다 해당하는 한계를 함께 적습니다.

## 팀

| 이름 | GitHub | 역할 |
|------|--------|------|
| 전시원 | [@WoogaJJangka](https://github.com/WoogaJJangka) | 팀장 |
| 김상진 | [@Jin-Y00n](https://github.com/Jin-Y00n) | 팀원 |

## 환경

conda 환경 `bigdata-final` (Python 3.12, conda-forge)을 사용합니다. 패키지와 버전은 [`environment.yml`](environment.yml)에 있습니다. conda는 PowerShell에서만 동작합니다.

```powershell
# 처음 한 번만
git lfs install   # png·jpg·parquet를 Git LFS로 올리기 위해 PC마다 한 번
conda env create -f environment.yml
conda run -n bigdata-final python -m ipykernel install --user --name bigdata-final --display-name bigdata-final

# 설치 확인 (라이브러리 버전 + 행렬 곱·그림 저장 + 랜덤포레스트·Prophet 학습 테스트)
conda run -n bigdata-final python check_env.py
```

VS Code와 PyCharm의 인터프리터도 `bigdata-final`로 선택합니다.

| 용도 | 라이브러리 |
|------|-----------|
| 데이터 처리 | numpy, pandas, polars, pyarrow |
| 통계 | scipy, statsmodels |
| 기계학습 | scikit-learn, xgboost, lightgbm |
| 시계열 예측 | prophet |
| 시각화 | matplotlib, seaborn, plotly |
| 노트북·엑셀 | jupyterlab, ipykernel, openpyxl |
| 코드 검사 | ruff (CI와 같은 버전), mypy (선택) |

라이브러리를 추가하거나 버전을 바꿀 때는 `environment.yml`과 `requirements.txt`에 **같은 버전** 한 줄씩 적고, 아래 명령으로 반영합니다. 두 파일이 어긋나면 `check_env.py`가 "불일치"로 알려 줍니다. conda-forge에 없는 패키지만 `environment.yml`의 `- pip:` 아래에 적습니다.

```powershell
conda env update -n bigdata-final -f environment.yml --prune
```

한글이 깨지면 `$env:PYTHONIOENCODING='utf-8'`을 먼저 실행합니다.

numpy·scipy의 BLAS는 `environment.yml`의 `libblas` 줄로 OpenBLAS에 고정되어 있습니다. Windows 기본값인 MKL은 Jupyter 커널(env 활성화 없이 실행됨)에서 행렬 곱 한 번에 죽어, 그래프 셀마다 커널이 재시작됩니다. 이렇게 되면 위 `conda env update` 명령을 실행한 뒤 `check_env.py`의 "BLAS·그림 저장"이 OK인지 확인합니다.

같은 이유로 Jupyter 커널에서는 Prophet이 CmdStan을 찾지 못해 `'Prophet' object has no attribute 'stan_backend'` 오류가 납니다. `06_forecast.ipynb` 첫 코드 셀이 prophet을 불러오기 전에 `CMDSTAN`과 PATH를 env 활성화 때처럼 정하므로, Prophet을 쓰는 노트북은 그 셀을 그대로 앞에 둡니다.

### 클라우드에서 작업하기 (Claude Code 클라우드 세션)

원본 데이터(8GB)는 git에 없으므로, 클라우드 세션은 GitHub Release [`data`](https://github.com/bigdata-final-team/bigdata-final/releases/tag/data)에서 받습니다. Release에는 `data/interim` 전체(대여이력 월별 parquet, `usage_monthly.parquet`)와 `data/raw`의 작은 폴더(`usage_monthly`, `stations`, `new_members`, `subway_ridership`)만 묶어 올렸습니다. 모두 합쳐 약 1.8GB입니다.

- 빠진 것: `raw/rent_history`(6.7GB, interim parquet로 대신), `raw/availability`(아직 쓰는 노트북 없음), `raw/subway_stations`(역사마스터는 권한 요청 자료라 공개 저장소에 원본을 올리지 않음). 이것이 필요한 작업은 로컬에서 합니다.
- 클라우드에는 conda가 없어 같은 버전의 `requirements.txt`를 pip로 설치합니다(Python 3.12).

처음 한 번, claude.ai/code의 클라우드 환경 설정에서:

1. **Network access**는 Limited(기본값)로 둡니다. github.com과 Release 다운로드 주소, PyPI가 이미 허용되어 있습니다.
2. **Setup script**에 아래 한 줄을 넣습니다. 패키지 설치와 데이터 받기를 한 번 하고, 5분 안에 끝나면 결과가 약 7일 캐시되어 다음 세션은 바로 시작합니다.

```bash
curl --proto "=https" --tlsv1.2 -fsSL https://raw.githubusercontent.com/bigdata-final-team/bigdata-final/main/scripts/cloud_setup.sh | bash
```

세션이 시작될 때마다 [`.claude/settings.json`](.claude/settings.json)의 SessionStart 훅이 [`scripts/cloud_setup.sh --session`](scripts/cloud_setup.sh)을 실행합니다. Release에서 바뀐 묶음만 받고 `data/interim`, `data/raw/<폴더>`를 받아 둔 곳(`/opt/bigdata-final-data`)에 심볼릭 링크로 겁니다. Setup script를 넣지 않았어도 이 훅이 설치와 받기를 하지만, 세션마다 몇 분씩 걸립니다. 로컬에서는 훅이 아무것도 하지 않습니다.

데이터를 새로 받거나 interim parquet를 다시 만들었으면 로컬에서 Release를 갱신합니다. 같은 이름의 묶음은 덮어쓰고, 다음 클라우드 세션이 바뀐 묶음만 받습니다.

```powershell
conda run -n bigdata-final python scripts/data_release.py pack     # data/_release/에 tar 묶음 (파일당 2GiB 미만)
conda run -n bigdata-final python scripts/data_release.py upload   # gh로 Release data에 올림 (저장소 쓰기 권한 필요)
```

새 PC에서도 `python scripts/data_release.py fetch`로 같은 묶음을 `data/`에 받을 수 있습니다. 대여이력 zip을 받아 parquet로 바꾸는 시간이 줄어듭니다.

## 폴더 구조

```
bigdata-final/
├─ data/
│  ├─ raw/         원본 데이터. 데이터셋별 폴더에 받은 그대로 둔다 (git 제외)
│  ├─ interim/     대여이력 월별 parquet 같은 큰 중간 결과 (git 제외, src가 만든다)
│  └─ processed/   전처리·집계를 마친 데이터 (git 포함)
├─ notebooks/      분석 단계별 Jupyter 노트북
├─ src/            여러 노트북에서 같이 쓰는 함수와 설정값 (.py)
├─ figures/        분석 그림. 노트북마다 figures/<노트북 파일 이름>/ 폴더 (viz.save_fig가 만든다)
├─ scripts/        데이터 Release 묶기·받기(data_release.py), 클라우드 세션 준비(cloud_setup.sh)
├─ check_env.py      환경 설치 확인 스크립트
├─ environment.yml   conda env 정의 (로컬 설치용)
└─ requirements.txt  같은 버전 목록 (check_env.py와 CI가 읽음)
```

### data/raw/ — 원본 데이터

데이터셋마다 폴더를 나눠 받은 파일을 **그대로** 넣습니다.

```
data/raw/
├─ usage_monthly/      이용정보(월별)        OA-15248
├─ rent_history/       대여이력              OA-15182
├─ stations/           대여소 정보           OA-13252
├─ new_members/        신규가입자(일별)      OA-15243
├─ weather/            날씨 (기상청 날씨누리 과거관측, 서울 108)
├─ subway_stations/    서울시 역사마스터 (선택, 결과값만 저장소에 올림)
├─ subway_ridership/   서울교통공사 승하차인원 OA-12921 (선택)
└─ availability/       대여가능 수량         OA-22382 (선택)
```

- `src/loaders.py`가 이 폴더 이름으로 파일을 찾습니다.
- `weather/`에는 기상청 날씨누리 「과거관측 > 요소별」 페이지(`https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=108&yy=<연도>&obs=<요소코드>`)를 받은 그대로 html로 둡니다. 파일 이름은 `날씨누리_서울108_<연도>_<요소>.html`이고, 요소와 코드는 평균기온 07, 최고기온 08, 최저기온 10, 강수량 21, 신적설 28입니다. `loaders.load_weather_monthly()`가 읽어 월 평균 기온·월 강수량 등으로 묶습니다.
- 시간대별 이용정보(OA-15245)는 쓰지 않아 받지 않습니다([제외·축소한 것](#분석-흐름)). 시간대별 이용은 대여이력(`load_rent_history()`)으로 구합니다. `load_usage_hourly()` 같은 함수는 없습니다.
- 원본은 절대 덮어쓰지 않습니다. 정리한 결과는 항상 `data/processed/`에 새 파일로 저장합니다. 그래야 실수해도 원본에서 다시 시작할 수 있습니다.
- 용량이 커서 git에 올리지 않습니다. 대신 아래 데이터 출처의 **받은 파일 기록** 표에 받은 범위와 날짜를 적어 두면 다른 컴퓨터에서도 같은 데이터를 다시 받을 수 있습니다. 클라우드 세션과 새 PC용으로 일부는 GitHub Release에 묶어 둡니다([클라우드에서 작업하기](#클라우드에서-작업하기-claude-code-클라우드-세션)).
- 대여이력은 2024년 파일 하나가 zip으로 약 2GB입니다. 디스크 여유 공간을 먼저 확인합니다.
- 대여이력 2026년분은 연 단위 zip이 아니라 달마다 csv(`..._2601.csv` 등)로 제공됩니다. 받은 csv를 압축하거나 이름을 바꾸지 말고 그대로 `rent_history/`에 넣으면 `loaders`가 zip과 같은 방식으로 읽습니다. 2026년분에는 `자전거구분` 컬럼이 없어 결측으로 채웁니다.

### data/processed/ — 가공 데이터

- 결측치 처리, 형 변환, 병합, 집계 등을 마친 분석용 데이터입니다.
- 큰 데이터는 csv 대신 **parquet** 형식으로 저장합니다. 더 작고 빠르며 자료형이 유지됩니다. parquet 파일은 Git LFS로 관리됩니다 (`git lfs install`을 안 했으면 push가 거부될 수 있습니다).
- GitHub은 100MB가 넘는 일반 파일을 받지 않고, LFS에도 용량 한도가 있습니다. 대여이력은 행 단위 그대로 올리지 말고 달 × 시간 구간 × 노선 같은 집계 결과를 올립니다.
- 저장소가 공개이므로, 재배포가 제한된 데이터는 가공한 것도 올리지 않습니다. 서울시 역사마스터는 원본과 역 좌표를 올리지 않고, 대여소별 역 인근 여부 같은 결과값만 올립니다.
- 파일은 `01_preprocessing`이 만듭니다. 새 파일을 만들면 아래 표에 적습니다.

| 파일 | 한 줄 | 기간 | 만드는 절 | 쓰는 노트북 |
|------|-------|------|-----------|-------------|
| `usage_monthly_agg.parquet` | 달 × 이용권_대분류 × 성별 × 연령대의 이용건수 (대여소는 합침, 성별 결측·연령 '기타' 포함) | 2022-01~2026-06 | 01의 2절 | 02, 05, 06 |
| `usage_monthly_stations.parquet` | 달마다 대여가 있었던 대여소 수 (센터·정비 코드 제외) | 2022-01~2026-06 | 01의 2절 | 02 |
| `new_members_monthly.parquet` | 가입월 × 성별 × 연령대의 신규 가입건수 | 2022-01~2026-06 | 01의 2절 | 02, 05 |
| `weather_monthly.parquet` | 달마다 서울(108) 날씨(기온 월 평균, 강수량·신적설 월 합, 강수일수·적설일수)와 평일수·휴일수, 각 값의 전년 같은 달과의 차이(`<값>_전년동월차`, 2023년부터). 02 5절 판단 옆의 기간별 강수일수, 05 1-3의 출퇴근 비중과 날씨, 06 예측의 보조 변수(강수일수). 01 2-4에서 신규가입 전년 동월 대비가 튀는 달과 나란히 놓아 확인한다 | 2022-01~2026-06 | 01의 2절 | 02, 05, 06 |
| `use_type_monthly.parquet` | 달마다 출퇴근·여가·생활 건수, 출퇴근 노선 수, 출근·퇴근 일평균 (월별 독립 판정) | 2024-01~2026-06 | 01의 3절 | 03, 04, 05 |
| `commute_routes_monthly.parquet` | 달 × 구간 × 출퇴근 노선(월별 판정을 넘은 행만)과 양방향 여부·평일 일평균 | 2024-01~2026-06 | 01의 3절 | 03, 04 |
| `route_sensitivity_monthly.parquet` | 허용 결근일(0~4일)마다 달별 출퇴근 노선 수·비중 (민감도) | 2024-01~2026-06 | 01의 3절 | 03 |
| `use_type_age_monthly.parquet` | 달 × 이용유형 × 시간구분 × 연령대 × 성별 이용건수 (연령 '기타'·성별 결측 포함) | 2024-01~2026-06 | 01의 3절 | 03, 05 |
| `use_type_time_monthly.parquet` | 달 × 이용유형 × 일구분 × 요일 × 시간대 이용건수 | 2024-01~2026-06 | 01의 3절 | 04, 05 |
| `use_type_dist_stats.parquet` | 달 × 이용유형별 이동거리·이용시간 요약통계와 이상치 제외 비율 | 2024-01~2026-06 | 01의 3절 | 04 |
| `use_type_dist_bins.parquet` | 연도 × 이용유형 × 지표(거리·시간) × 구간별 이용건수 | 2024-01~2026-06 | 01의 3절 | 04 |
| `station_use_type.parquet` | 달 × 대여소별 이용유형 건수, 통근지수 요소, 왕복·거리·시간 합계 | 2024-01~2026-06 | 01의 3절 | 04 |
| `stations_union.parquet` | 대여소 통합 목록(이름·자치구·좌표·거치대수, 2024년 6월~2025년 12월 스냅샷 합침) |  | 01의 3절 | 03, 04 |

```python
loaders.save_parquet(df, "routes_2024")            # data/processed/routes_2024.parquet
df = loaders.read_parquet("routes_2024")
loaders.save_parquet(df, "tmp", where="interim")   # 올리지 않을 중간 결과는 data/interim/
```

### data/interim/ — 큰 중간 결과

- `loaders.rent_history_to_parquet()`가 대여이력 zip(2026년분은 월별 csv)을 풀지 않고 읽어 `data/interim/rent_history/2024-01.parquet`처럼 달마다 저장합니다. 대여가능 수량도 같은 방식(`availability/`)입니다.
- 원본에서 다시 만들 수 있는 파일이라 git에 올리지 않습니다. 이미 만든 달은 건너뛰므로 노트북을 다시 실행해도 빠릅니다.
- `route_stats_2024_2026.parquet`: 01의 3절이 2024년 1월~2026년 6월을 한 번에 `routes.build_route_stats()`로 만든 달 × 구간 × 노선 통계 캐시.

### notebooks/ — 분석 노트북

`00`은 `src/` 사용법, `01`은 전처리이고, `02`~`06`이 [분석 흐름](#분석-흐름) ①~⑤입니다. 지금은 `00`~`06`이 모두 있고, `06`은 1~3절이 있습니다. 노트북을 새로 만들면 이 표에 링크와 담당을 적습니다. [협업 규칙](CONTRIBUTING.md#노트북-규칙)대로 한 노트북은 한 사람이 맡습니다. `01`만 예외로, 노트북마다 절을 나눠 여러 사람이 씁니다.

| 노트북 | 내용 | 담당 |
|--------|------|------|
| [`00_src_guide.ipynb`](notebooks/00_src_guide.ipynb) | `src/` 공용 함수 사용법. 실제 데이터로 실행한 예시이고 분석 결과가 아님 | |
| [`01_preprocessing.ipynb`](notebooks/01_preprocessing.ipynb) | raw → processed. 분석 노트북마다 절을 나눠 필요한 전처리를 추가한다 (지금은 02용, 03·04용. 05는 03·04용 절의 표를 씀) | 절마다 (02용: 전시원, 03·04용: 김상진) |
| [`02_usage.ipynb`](notebooks/02_usage.ipynb) | ① 이용현황: 연도별·월별 이용건수와 신규가입, 늘고 있나 줄고 있나(대여이력과 증가율이 다른 이유는 5-1), 연령대·성별 기초 | 전시원 |
| [`03_routes.ipynb`](notebooks/03_routes.ipynb) | ② 출퇴근 노선 판별, 이용 유형 나누기 | 김상진 |
| [`04_compare.ipynb`](notebooks/04_compare.ipynb) | ③ 출퇴근 vs 여가·생활 비교, 대여소 군집, 현재 이용 결과(해마다, 6-1) | 김상진 |
| [`05_age.ipynb`](notebooks/05_age.ipynb) | ④ 연령대별 이용 유형(출퇴근 비중과 그 나누기: 출퇴근 시간대 × 반복 노선, 유형 안 연령 구성의 변화), 성별, 신규가입과 이용의 연령 구성. 02에서 넘긴 질문 4개의 답은 6절 | 전시원 |
| [`06_forecast.ipynb`](notebooks/06_forecast.ipynb) | ⑤ 이용 방향 예측과 두 시점(2025년, 2026년 상반기) 검증. 1절 전체 이용건수의 월별 감소폭 예측(기준선·강수일수·추세 유연성 비교, 앞으로 12개월, 강수 시나리오, 설·추석 확인), 2절 연령대 구성 비중, 3절 이용권 구성 예측이 있고, 다음에 더할 절(02~05 자료에서 고른 시계열 예측·기계학습 후보)은 노트북 끝에 적어 둠 | 전시원 |

- 노트북을 열 때 커널로 **bigdata-final** 커널을 고릅니다. VS Code: 오른쪽 위 커널 선택 → Select Another Kernel → **Jupyter Kernel** → `bigdata-final`. JupyterLab: 저장소 루트에서 `conda run -n bigdata-final jupyter lab`.
  - Python Environments 쪽에서 고르면 노트북 메타데이터의 커널 이름이 `python3`(표시 이름은 고른 env 이름)로 바뀌어, 다른 PC에서는 엉뚱한 env로 열립니다. 커밋할 때 노트북 맨 아래 `"kernelspec"`의 `"name"`이 `"bigdata-final"`인지 확인합니다.
- 노트북 안에서 경로는 `notebooks/` 기준이므로 데이터는 `../data/...`로 접근합니다.
- 같은 코드를 두 번 이상 복사하게 되면 `src/`로 옮길 때입니다.

### src/ — 공용 코드

여러 노트북에서 쓰는 함수와 [판정 기준](#판정-기준)의 설정값을 모아 둔 곳입니다. 노트북 첫 셀:

```python
%load_ext autoreload
%autoreload 2          # src/ 파일을 고치면 커널 재시작 없이 바로 반영
import sys

sys.path.append("..")

import matplotlib.pyplot as plt
import pandas as pd

from src import calendar_kr, config, geo, loaders, metrics, periods, routes, viz

viz.setup_plot(notebook="02_usage")   # 한글 폰트, 마이너스 기호, seaborn 스타일, 그림 폴더 figures/02_usage/
```

`notebook`에는 그 노트북의 파일 이름(`.ipynb` 뺀 것)을 적습니다. 그림을 저장하지 않는 노트북(`01_preprocessing`)은 `viz`를 안 써도 됩니다.

import 순서는 ruff의 정렬 규칙(I001)에 맞춘 것입니다. 순서가 다르면 CI `lint`가 실패하니 `ruff check --fix`로 고칩니다. 노트북도 미사용 import(F401) 검사 대상이라, 위 `from src import ...`에서 그 노트북이 쓰지 않는 모듈은 뺍니다.

| 모듈 | 하는 일 | 주요 함수 |
|------|---------|-----------|
| `config` | 폴더 경로, [판정 기준](#판정-기준)의 정한 값, 그래프에 적을 기준 문구와 출처 문구 | `DATA_RAW`, `COMMUTE_AM_HOURS`, `COMMUTE_PM_HOURS`, `COMMUTE_ABSENT_DAYS`, `COMMUTE_MIN_DAYS`, `USE_TYPES`, `RENT_AGE_RANGE`, `STATION_LOW_USE_RENTALS`, `TREND_PERIOD`, `TYPE_TREND_PERIOD`, `NEAR_STATION_M`, `SOURCES`, `criteria_note()` |
| `loaders` | 원본 읽기. 인코딩·컬럼명·값 표기를 통일한다 | `load_usage_monthly()`, `load_new_members()`, `load_stations()`, `load_stations_union()`, `load_subway_ridership()`, `load_subway_stations()`, `load_weather_monthly()`, `load_weather_daily()`, `age_band(생년, 연도)`, `drop_other_age(df)` |
| | 대여이력·대여가능 수량 zip(대여이력 2026년분은 월별 csv) → 월별 parquet | `available_months("rent_history", 2026)`, `rent_history_to_parquet(2024)`, `load_rent_history(months=...)`, `availability_to_parquet()`, `load_availability()` |
| | 저장·캐시 | `save_parquet()`, `read_parquet()`, `cached(name, 함수)` |
| `calendar_kr` | 공휴일(2022~2026), 평일/주말·공휴일 구분, 출근/퇴근 구간 | `add_time_columns(df, "대여일시")`, `day_kind()`, `time_band()`, `count_days()`, `calendar_table()` |
| `periods` | 기간 나누기(12달이 다 있는 해와 마지막 두 해의 상반기)와 두 기간 증감 비교. 02·05가 같이 쓴다 | `with_periods(df, "대여월")`, `last_years()`, `change_table()`, `change_format()`, `other_effect()` |
| `routes` | ② 출퇴근 노선 판별: 달 × 출근·퇴근 구간 × 노선별 평일 출현일수, 월별 판정(= 그 달 출퇴근 노선), 이용 유형(출퇴근, 여가·생활), 저이용 대여소 | `build_route_stats(months)`, `flag_repeated_routes(stats)`, `mark_reverse_pairs()`, `use_type()`, `use_type_counts()`, `station_rentals()` |
| `metrics` | ② 교차 확인: 주말 기준선 통근 비중 | `hourly_daily_mean()`, `commute_share()`, `station_commute_index()` |
| `geo` | 거리, 가장 가까운 지하철역, 역 인근 구분 | `add_station_proximity(대여소, 역)`, `haversine_m()` |
| `viz` | 그래프·표 출처 표기, 숫자 축, 그림 저장(`figures/<노트북 파일 이름>/`) | `setup_plot(notebook="02_usage")`, `add_source(fig, "rent_history")`, `table_with_source()`, `comma_axis()`, `percent_axis()`, `save_fig(fig, name)` |

함수마다 무엇을 받고 무엇을 돌려주는지는 [`notebooks/00_src_guide.ipynb`](notebooks/00_src_guide.ipynb)에서 실제 데이터로 실행한 예시로 볼 수 있습니다.

원본마다 다른 표기를 이렇게 맞춥니다 (2026-11-25 받은 파일로 확인).

- 대여소번호는 모두 5자리 문자열(`"00102"`). 파일에 따라 `102`와 `00102`가 섞여 있다.
- 이용권은 원본 표기(`정기`, `정기권`, `일일(회원)`, `일일권` …)를 `이용권_대분류`(정기권·일일권·일일권(비회원)·단체권·가족권·기타)로 묶는다.
- 연령대 `10대`와 `~10대`는 `~10대`로, 성별 `m`/`f`는 대문자로, 빈칸과 `\N`은 결측으로 바꾼다. 대여이력에는 연령대 대신 생년이 있어 `loaders.age_band()`로 같은 구간의 연령대를 만든다.
- 확장자만 .csv인 엑셀 파일, 머리글 없는 파일, UTF-8과 cp949가 섞인 것도 알아서 읽는다.
- 원본에 있는 이상값(생년 0·2099, 센터·정비 대여소 코드 등)은 지우지 않는다. 각 함수 설명에 적어 두었으니 분석에서 기준을 정해 거른다.

### figures/ — 분석 그림

노트북이 만든 그래프 등의 그림은 `figures/<노트북 파일 이름>/`에 저장합니다. 폴더 이름은 노트북 파일 이름에서 `.ipynb`만 뺀 것입니다.

```
figures/
├─ 02_usage/       02_usage.ipynb의 그림 (02_연도별_이용건수.png …)
├─ 03_routes/
├─ 04_compare/
├─ 05_age/
└─ 06_forecast/
```

- 첫 셀에서 `viz.setup_plot(notebook="02_usage")`로 노트북 이름을 정하고, 그림은 `viz.save_fig(fig, "02_연도별_이용건수")`로 저장합니다. → `figures/02_usage/02_연도별_이용건수.png`. 폴더가 없으면 만듭니다.
- `notebook`을 정하지 않고 `save_fig`를 부르면 오류가 납니다. `notebooks/`에 없는 이름을 적어도 오류가 납니다. `fig.savefig()`·`plt.savefig()`로 직접 저장하지 않습니다.
- 노트북 이름을 바꾸면 `notebook` 값을 고치고 `figures/`의 폴더도 같은 이름으로 옮깁니다(`git mv`). 복사본(`03_routes_kim.ipynb`)은 `notebook="03_routes_kim"`으로 바꿔 원래 노트북 폴더와 섞이지 않게 합니다.
- png는 Git LFS로 올라갑니다.

## 분석 규칙

- 노트북은 처음부터 순서대로 실행하면 같은 결과가 나와야 합니다. PR 전에 **Restart & Run All** 실행으로 확인하고, 파일 경로는 상대경로로 씁니다.
- 수치는 추측하지 않고 코드로 계산한 값만 씁니다. 발표 자료의 숫자도 노트북 출력에서 가져옵니다.
- 모든 그래프와 표에 데이터 출처를 적습니다.
- 그림은 `viz.save_fig()`로 `figures/<노트북 파일 이름>/`에 저장합니다 ([figures/](#figures--분석-그림)).
- 서울시 보도자료는 공공누리 4유형(변경금지)입니다. 출처를 밝히고 내용을 바꾸지 않고 인용만 합니다.

### 한글 폰트와 출처 표기

`viz.setup_plot()`이 Windows(맑은 고딕)·macOS·Linux에서 한글 폰트를 찾아 설정합니다. 맑은 고딕에 없는 `−`(U+2212) 같은 글자는 DejaVu Sans로 채워 네모로 깨지지 않게 합니다. 출처는 `config.SOURCES`의 키로 적습니다. 판정 기준은 `config.criteria_note()`로 함께 적습니다. 그 결과에 쓴 기준만 고릅니다: `"hours"`(출퇴근 시간대), `"routes"`(출퇴근 노선), `"stations"`(저이용 대여소 제외), `"proximity"`(역 거리). 생략하면 `"hours"`, `"routes"`입니다.

```python
fig, ax = plt.subplots()
# ... 그래프 그리기 ...
viz.add_source(fig, "rent_history", "stations", note=config.criteria_note())  # 출처 + 판정 기준
viz.save_fig(fig, "03_출퇴근노선_시간대")     # figures/03_routes/03_출퇴근노선_시간대.png (첫 셀 notebook="03_routes")

viz.table_with_source(df, "usage_monthly", precision=1)   # 표 아래에 출처를 단다
```

### 대용량 데이터 읽기

대여이력은 한 번에 읽으면 메모리가 부족합니다. `loaders`가 zip을 풀지 않고 필요한 컬럼만 청크로 읽어 달마다 parquet로 저장합니다. 시험해 본 환경에서 2024년 12월분(csv 약 430MB)이 30초쯤 걸렸고, 1년이면 그 열 배 이상 걸립니다.

```python
loaders.rent_history_to_parquet(2024, months=["2024-05"])   # 처음엔 한 달로 시험
loaders.rent_history_to_parquet(2024)                       # 1년 전체 (이미 만든 달은 건너뜀)

rent = loaders.load_rent_history(months=["2024-05"])        # 필요한 달·컬럼만 읽기
rent = calendar_kr.add_time_columns(rent, "대여일시")        # 날짜·요일·시간대·일구분·시간구분

# ② 달마다 따로 판정: 그 달 월별 판정을 넘은 (구간, 노선)이 그 달의 출퇴근 노선 (2026년 상반기도 같다)
#    build_route_stats는 한 달씩 읽는다 (2024년 12월 한 달이 약 40만 줄)
stats = routes.build_route_stats([f"2024-{m:02d}" for m in range(1, 13)])
flag = routes.flag_repeated_routes(stats)
stats["역방향반복"] = routes.mark_reverse_pairs(stats, flag)
routes.use_type_counts(stats, flag)              # 달마다 출퇴근·여가·생활 건수와 출퇴근 노선 수

# ③ 대여소 단위 분석에서는 그 달 대여 5건 이하인 대여소를 뺀다
rentals = routes.station_rentals(stats)          # 연월, 대여소번호, 대여건수, 저이용

# ④ 대여 한 건마다 이용 유형과 연령대. '기타'는 연령을 쓰는 분석에서만 뺀다
rent["이용유형"] = routes.use_type(rent, stats, flag)
rent["연령대"] = loaders.age_band(rent["생년"], rent["대여일시"].dt.year)
by_age = loaders.drop_other_age(rent)
```

## 작업 흐름

1. 아래 데이터 출처에서 필요한 데이터를 받아 `data/raw/<데이터셋 폴더>/`에 넣고 **받은 파일 기록** 표에 적기
2. `01_preprocessing`의 자기 노트북용 절에서 필요한 컬럼만 읽어 정리·집계하고 `data/processed/`에 parquet로 저장
3. `02`~`05`에서 분석 단계별로 집계·시각화 (그래프마다 출처와 한계 표기. 표 색은 노트북에서 맞추지 않아도 되고, 발표자료 작성자가 마지막에 정리)
4. `06_forecast`에서 예측 모델 학습과 검증(2025년, 2026년 상반기)
5. 반복해서 쓰는 코드와 설정값은 `src/`로 옮기기
6. 아직 정하지 않은 항목에 기대는 결과는 그 점을 표시하고, 정해지면 다시 실행
7. 브랜치에서 커밋 → `conda run -n bigdata-final ruff check --fix .` → push → PR → 팀원 1명 승인 → Squash 머지 ([협업 규칙](CONTRIBUTING.md))

## git에 올라가지 않는 것

`.gitignore`에 정의되어 있습니다.

- `data/raw/` 안의 파일 (`.gitkeep`만 올라감)
- `data/interim/` (대여이력 월별 parquet 등, 원본에서 다시 만들 수 있음. Release `data`에 묶어 둠)
- `data/_release/`, `data/.release/` (`scripts/data_release.py`의 묶음 파일과 받은 기록)
- `.ipynb_checkpoints/`, `__pycache__/`, `.mypy_cache/`
- `.vscode/`, `.idea/` 등 IDE 설정, `.env`(비밀키), `.claude/settings.local.json`, `.claude/worktrees/`

## 데이터 출처

공공기관이 직접 제공하는 원자료만 씁니다. 새 데이터를 추가하기 전에 이용허락범위나 공공누리 유형을 확인하고, 저장소에 올려도 되는지 이 표에 적습니다.

### 사용 데이터

이용허락의 "제한 없음"은 열린데이터광장의 "이용허락범위 제한 없음" 표기입니다 (2026-11-25 확인). 제한이 없어도 그래프·표·발표 자료에는 출처를 적습니다.

**필수**

| 데이터 | 제공 | 주요 항목 | 단계 | 이용허락 | 저장소 |
|--------|------|-----------|:----:|----------|--------|
| [공공자전거 따릉이 대여이력 정보](https://data.seoul.go.kr/dataList/OA-15182/F/1/datasetView.do) `OA-15182` | 서울특별시 | 건별 대여·반납 대여소와 일시 (노선 판정의 기준 자료) | ② ③ ④ ⑤ | 제한 없음 | 집계본만 (용량) |
| [공공자전거 따릉이 이용정보(월별)](https://data.seoul.go.kr/dataList/OA-15248/F/1/datasetView.do) `OA-15248` | 서울특별시 | 대여소·대여구분(정기·비정기)·성별·연령대·이용건수 | ① ④ | 제한 없음 | 가공본 가능 |
| [공공자전거 따릉이 대여소 정보](https://data.seoul.go.kr/dataList/OA-13252/F/1/datasetView.do) `OA-13252` | 서울특별시 | 대여소 이름·관리번호·위치·거치대수 (6월·12월 기준) | ② ③ | 제한 없음 | 가공본 가능 |

**보조**

| 데이터 | 제공 | 주요 항목 | 단계 | 이용허락 | 저장소 |
|--------|------|-----------|:----:|----------|--------|
| [공공자전거 따릉이 신규가입자 정보(일별)](https://data.seoul.go.kr/dataList/OA-15243/S/1/datasetView.do) `OA-15243` | 서울특별시 | 일별 신규가입자 (사용자구분·성별·연령대) | ① ④ | 공공누리 1유형 (출처표시) | 가공본 가능 |
| [날씨누리 과거관측(요소별)](https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=108) 서울(108) | 기상청 날씨누리 | 일별 평균·최고·최저기온, 강수량, 신적설 (ASOS 관측값) | ① ④ ⑤ | 공공누리 1유형(출처표시). [기상청 저작권정책](https://www.kma.go.kr/kma/guide/copyright.jsp) 기준이고 과거관측 페이지에는 표시가 없음 (2026-12-01 확인) | 가공본 가능 |

**선택 (여유가 있을 때)**

| 데이터 | 제공 | 주요 항목 | 단계 | 이용허락 | 저장소 |
|--------|------|-----------|:----:|----------|--------|
| [서울시 역사마스터 정보](https://data.seoul.go.kr/bsp/wgs/dataView/data300View/10048.do) | 서울특별시 | 역 ID·역명·호선·좌표 | ③ | 다운로드 권한 요청 필요 | 결과값만 |
| [서울교통공사 역별 일별 시간대별 승하차인원](https://data.seoul.go.kr/dataList/OA-12921/F/1/datasetView.do) `OA-12921` | 서울교통공사 | 1~8호선 역별·시간대별 승차·하차 인원 | ③ | 제한 없음 | 가공본 가능 |
| [대여소별 공공자전거 따릉이 대여가능 수량](https://data.seoul.go.kr/dataList/OA-22382/F/1/datasetView.do) `OA-22382` | 서울특별시 | 대여소별 1시간 단위 대여가능 수량 (2022년 1분기~2025년 4분기) | ③ | 제한 없음 | 집계본만 (용량) |

### 받은 파일 기록

| 폴더 | 데이터셋 | 받은 범위 | 받은 날짜 | 받은 사람 |
|------|----------|-----------|-----------|-----------|
| `usage_monthly/` | OA-15248 | 2022년 1월~2026년 6월: 2022년 1~6월 월별 CSV 6개, 2022년 7월부터 반기별 CSV 8개 | 2026-11-25 | |
| `rent_history/` | OA-15182 | 2024년, 2025년 zip 2개 (각각 월별 CSV 12개) | 2026-11-25 | |
| `rent_history/` | OA-15182 | 2026년 1~6월 월별 CSV 6개 (`..._2601.csv`~`_2606.csv`, 약 3.2GB. zip 아님, 자전거구분 컬럼 없음) | 2026-11-29 | |
| `stations/` | OA-13252 | 24.6월, 24.12월, 25.6월, 25.12월 기준 xlsx 4개 | 2026-11-25 | |
| `new_members/` | OA-15243 | 2018.07.20~2022.06.30 xlsx 1개, 2022년 7월~2026년 6월 반기별 CSV 8개 | 2026-11-25 | |
| `availability/` | OA-22382 | 2024년 1~4분기, 2025년 1~4분기 zip 8개 | 2026-11-25 | |
| `subway_ridership/` | OA-12921 | 2024년 1~12월 CSV, 2025년(20251231 기준) CSV | 2026-11-25 | |
| `subway_stations/` | 역사마스터 | CSV 1개 (저장소에 올리지 않음) | 2026-11-25 | |
| `weather/` | 날씨누리 과거관측(요소별) 서울(108) | 2022~2026년 × 5요소(평균기온·최고기온·최저기온·강수량·신적설) html 25개. 2026년은 11월 30일까지 | 2026-12-01 | |
