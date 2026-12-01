#!/usr/bin/env bash
# Claude Code 클라우드 세션 준비: Python 패키지 설치 + Release `data`에서 데이터 받기 + data/에 링크.
# README "클라우드에서 작업하기" 참고.
#
# 두 군데서 부른다.
# 1) 클라우드 환경의 Setup script (claude.ai/code 환경 설정 창). 5분 안에 끝나면 결과가 약 7일 캐시된다.
#      curl --proto "=https" --tlsv1.2 -fsSL https://raw.githubusercontent.com/bigdata-final-team/bigdata-final/main/scripts/cloud_setup.sh | bash
# 2) .claude/settings.json의 SessionStart 훅 (--session). 세션마다 돈다. setup이 캐시돼 있으면
#    바뀐 데이터만 받고 data/에 링크만 건다. 로컬(CLAUDE_CODE_REMOTE가 true가 아님)에서는 바로 끝낸다.
set -euo pipefail

SESSION=0
[[ "${1:-}" == "--session" ]] && SESSION=1
if [[ "$SESSION" == 1 && "${CLAUDE_CODE_REMOTE:-}" != "true" ]]; then
  exit 0
fi

RAW_URL="https://raw.githubusercontent.com/bigdata-final-team/bigdata-final/${BIGDATA_BRANCH:-main}"
DATA_HOME="${BIGDATA_DATA_HOME:-/opt/bigdata-final-data}"
if ! mkdir -p "$DATA_HOME" 2>/dev/null || [[ ! -w "$DATA_HOME" ]]; then
  [[ -d "$DATA_HOME/.release" ]] || DATA_HOME="$HOME/.cache/bigdata-final-data"
fi

# 저장소 안에서 불렸으면 저장소 파일을, curl | bash로 불렸으면 main의 파일을 받아 쓴다.
# 리디렉션돼도 https만 따라가게 한다 (--proto "=https")
HERE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [[ -n "$HERE" && -f "$HERE/data_release.py" ]]; then
  REPO_DIR="$(dirname "$HERE")"
else
  REPO_DIR=""
  TMP="$(mktemp -d)"
  curl --proto "=https" --tlsv1.2 -fsSL "$RAW_URL/scripts/data_release.py" -o "$TMP/data_release.py"
  curl --proto "=https" --tlsv1.2 -fsSL "$RAW_URL/requirements.txt" -o "$TMP/requirements.txt"
fi
SCRIPT="${REPO_DIR:+$REPO_DIR/scripts}"
SCRIPT="${SCRIPT:-$TMP}/data_release.py"
REQS="${REPO_DIR:-$TMP}/requirements.txt"

# Python: 로컬과 같은 3.12를 쓴다 (conda env bigdata-final과 같은 버전). 클라우드에는 conda가 없어 pip로 깐다
PY="$(command -v python3.12 || command -v python3)"
"$PY" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' \
  || echo "경고: Python 3.12가 아니다 ($("$PY" -V)). requirements.txt 버전이 안 맞을 수 있다" >&2
if ! "$PY" -c 'import pandas, pyarrow, prophet' 2>/dev/null; then
  echo "패키지 설치 중 (requirements.txt)"
  PIP_BREAK_SYSTEM_PACKAGES=1 "$PY" -m pip install -q --disable-pip-version-check -r "$REQS"
fi

# 데이터: Release에서 바뀐 묶음만 받는다. 실패해도 세션은 연다 (훅일 때)
if [[ -w "$DATA_HOME" ]]; then
  if ! "$PY" "$SCRIPT" fetch --dest "$DATA_HOME"; then
    [[ "$SESSION" == 1 ]] || exit 1
    echo "경고: Release 데이터를 받지 못했다. 네트워크 설정(Limited, github.com 허용)을 확인" >&2
  fi
fi

if [[ -n "$REPO_DIR" ]]; then
  "$PY" "$SCRIPT" link --src "$DATA_HOME"
fi
