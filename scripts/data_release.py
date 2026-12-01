"""큰 데이터를 GitHub Release(태그 `data`)에 묶어 올리고 받는다. git에는 올리지 않는다.

data/raw는 8GB, data/interim은 1.6GB라 git·LFS에 넣으면 LFS 한도(저장·다운로드 각 10GiB/월)를
클론 한두 번에 다 쓴다. Release 첨부 파일은 파일당 2GiB까지고 다운로드 한도가 없다.

올리는 것 (PACK_PLAN)
- data/interim 전체: 대여이력 월별 parquet(연도별로 묶음), usage_monthly.parquet 같은 cached() 결과
- data/raw 중 작은 것: usage_monthly, stations, new_members, subway_ridership
올리지 않는 것
- raw/rent_history (6.7GB): interim/rent_history parquet로 대신한다
- raw/availability (816MB): 아직 parquet로 바꾸지 않았고 쓰는 노트북도 없다. 쓰게 되면 parquet로 바꿔 interim에 둔다
- raw/subway_stations: 역사마스터는 다운로드 권한 요청이 필요한 자료라 공개 저장소에 원본을 올리지 않는다

명령 (표준 라이브러리만 쓴다. 클라우드 setup에서 패키지를 깔기 전에도 돈다)
    python scripts/data_release.py pack             # data/_release/에 tar를 만든다
    python scripts/data_release.py upload           # gh로 Release `data`에 올린다 (같은 이름은 덮어씀)
    python scripts/data_release.py fetch            # Release에서 바뀐 tar만 받아 data/에 푼다
    python scripts/data_release.py fetch --dest DIR # 다른 폴더에 푼다 (클라우드: /opt/bigdata-final-data)
    python scripts/data_release.py link --src DIR   # data/interim, data/raw/<폴더>를 DIR 쪽 심볼릭 링크로
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "_release"  # pack 결과 (git 제외)
REPO = "bigdata-final-team/bigdata-final"
TAG = "data"
MAX_ASSET = 2 * 1024**3 - 64 * 1024**2  # Release 첨부 한도 2GiB에서 여유를 둔다
FETCHED = "fetched.json"  # fetch가 <dest>/.release/에 남기는 받은 기록

# raw에서 올리는 폴더. csv는 gzip으로 3~5배 줄어서 압축한다
RAW_FOLDERS = ("usage_monthly", "stations", "new_members", "subway_ridership")


@dataclass
class Pack:
    name: str  # Release 첨부 파일 이름(.tar 또는 .tar.gz 앞부분). 영문만 (GitHub이 한글 이름을 바꾼다)
    files: list[Path] = field(default_factory=list)  # data/ 기준 상대 경로
    gzip: bool = False

    @property
    def asset(self) -> str:
        return f"{self.name}.tar.gz" if self.gzip else f"{self.name}.tar"

    def size(self) -> int:
        return sum((DATA / f).stat().st_size for f in self.files)


def _files(folder: Path) -> list[Path]:
    return sorted(
        p.relative_to(DATA)
        for p in folder.rglob("*")
        if p.is_file() and p.name != ".gitkeep"
    )


def plan_packs() -> list[Pack]:
    """data/ 안의 파일을 Release 첨부 단위로 나눈다. parquet는 이미 압축돼 있어 tar로만 묶는다."""
    packs: list[Pack] = []
    interim = DATA / "interim"
    if interim.is_dir():
        top = sorted(p.relative_to(DATA) for p in interim.iterdir() if p.is_file())
        if top:
            packs.append(Pack("interim-tables", top))
        for sub in sorted(p for p in interim.iterdir() if p.is_dir()):
            # rent_history/2024-01.parquet처럼 연도로 시작하면 연도별로 나눈다 (한 해 약 600MB)
            groups: dict[str, list[Path]] = defaultdict(list)
            for f in _files(sub):
                year = f.name[:4]
                groups[year if year.isdigit() else "all"].append(f)
            for key, files in sorted(groups.items()):
                packs.append(Pack(f"interim-{sub.name}-{key}", files))
    for name in RAW_FOLDERS:
        folder = DATA / "raw" / name
        if folder.is_dir() and (files := _files(folder)):
            packs.append(Pack(f"raw-{name}", files, gzip=True))
    return packs


def cmd_pack(_: argparse.Namespace) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for pack in plan_packs():
        if pack.size() > MAX_ASSET:
            sys.exit(
                f"{pack.asset}: {pack.size() / 1e9:.2f}GB > 2GiB. plan_packs()에서 더 잘게 나눈다"
            )
        out = OUT / pack.asset
        opts = {"mode": "w:gz", "compresslevel": 6} if pack.gzip else {"mode": "w"}
        with tarfile.open(out, **opts) as tar:
            for f in pack.files:
                tar.add(DATA / f, arcname=f.as_posix())
        if out.stat().st_size > MAX_ASSET:
            sys.exit(f"{out.name}: 2GiB를 넘는다")
        print(f"{out.name:40} {len(pack.files):3}개  {out.stat().st_size / 1e6:8.1f}MB")
    print(f"→ {OUT}")


def cmd_upload(_: argparse.Namespace) -> None:
    assets = sorted(OUT.glob("*.tar*"))
    if not assets:
        sys.exit("data/_release/가 비어 있다. 먼저 pack")
    gh = ["gh", "--repo", REPO]
    if subprocess.run(
        [*gh, "release", "view", TAG], check=False, capture_output=True
    ).returncode:
        notes = (
            "클라우드 세션과 새 PC용 데이터 묶음. scripts/data_release.py fetch로 받는다.\n"
            "출처: 서울 열린데이터광장(README 데이터 출처). 역사마스터는 넣지 않았다."
        )
        subprocess.run(
            [
                *gh,
                "release",
                "create",
                TAG,
                "--title",
                "데이터 (data/interim, data/raw 일부)",
                "--notes",
                notes,
                "--latest=false",
            ],
            check=True,
        )
    subprocess.run(
        [*gh, "release", "upload", TAG, "--clobber", *map(str, assets)], check=True
    )


def _release_assets() -> list[dict]:
    path = f"repos/{REPO}/releases/tags/{TAG}"
    if shutil.which("gh"):  # 클라우드에서는 GitHub 프록시가 gh 인증을 대신 넣어 준다
        res = subprocess.run(
            ["gh", "api", path], check=False, capture_output=True, text=True
        )
        if res.returncode == 0:
            return json.loads(res.stdout)["assets"]
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["assets"]


def _download_asset(asset_id: int, out: Path) -> None:
    """Release 첨부 하나를 out에 받는다.

    주소는 저장소 이름과 첨부 id(정수)로만 만든다. API 응답에 든 URL·이름으로 요청하거나
    경로를 만들지 않는다(SonarCloud: SSRF·경로 조작). gh가 있으면 gh 인증으로 받고, 없거나 실패하면
    인증 없이 받는다.
    """
    path = f"repos/{REPO}/releases/assets/{asset_id}"
    if shutil.which("gh"):
        with open(out, "wb") as f:
            res = subprocess.run(
                ["gh", "api", "-H", "Accept: application/octet-stream", path],
                stdout=f,
                check=False,
            )
        if res.returncode == 0:
            return
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/octet-stream"},
    )
    with urllib.request.urlopen(req, timeout=600) as r, open(out, "wb") as f:
        shutil.copyfileobj(r, f, length=8 * 1024**2)


def _load_fetched(stamps: Path) -> dict[str, dict]:
    """받은 기록(.release/fetched.json): 첨부 이름 → 받은 것의 id·updated_at·size.

    예전 형식(첨부마다 .release/<이름>.json)이 있으면 옮겨 담고 지운다. 다시 받지 않게 하려고.
    """
    state_file = stamps / FETCHED
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    for old in sorted(stamps.glob("*.json")):
        if old.name != FETCHED:
            name = old.name.removesuffix(".json")
            state.setdefault(name, json.loads(old.read_text()))
            old.unlink()
    return state


def cmd_fetch(args: argparse.Namespace) -> None:
    dest = Path(args.dest).resolve()
    stamps = dest / ".release"
    stamps.mkdir(parents=True, exist_ok=True)
    fetched = _load_fetched(stamps)
    for a in _release_assets():
        name = str(a["name"])
        if not name.endswith((".tar", ".tar.gz")):
            continue
        mark = {"id": int(a["id"]), "updated_at": a["updated_at"], "size": a["size"]}
        if fetched.get(name) == mark:
            continue  # 이미 받은 것과 같다
        print(f"받는 중 {name} ({a['size'] / 1e6:.0f}MB)", flush=True)
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            # 파일 이름은 고정한다. tarfile이 gzip 여부를 알아서 본다
            local = Path(tmp) / "asset"
            _download_asset(mark["id"], local)
            with tarfile.open(local) as tar:
                tar.extractall(dest, filter="data")  # 상대 경로·일반 파일만 푼다
        fetched[name] = mark
        (stamps / FETCHED).write_text(json.dumps(fetched, ensure_ascii=False, indent=1))
    print(f"데이터 준비됨 → {dest}")


def cmd_link(args: argparse.Namespace) -> None:
    """--src 아래 interim/, raw/<폴더>/를 data/ 안에 심볼릭 링크로 건다. 이미 실제 폴더가 있으면 건드리지 않는다."""
    src = Path(args.src).resolve()
    targets = [Path("interim")] if (src / "interim").is_dir() else []
    if (src / "raw").is_dir():
        targets += [
            p.relative_to(src) for p in sorted((src / "raw").iterdir()) if p.is_dir()
        ]
    for rel in targets:
        link = DATA / rel
        if link.is_symlink():
            if link.resolve() == (src / rel):
                continue
            link.unlink()
        elif link.exists():
            print(f"건너뜀: {link}가 실제 폴더로 있다")
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(src / rel, link, target_is_directory=True)
        print(f"{link.relative_to(ROOT)} → {src / rel}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(required=True)
    sub.add_parser("pack").set_defaults(func=cmd_pack)
    sub.add_parser("upload").set_defaults(func=cmd_upload)
    p = sub.add_parser("fetch")
    p.add_argument("--dest", default=str(DATA))
    p.set_defaults(func=cmd_fetch)
    p = sub.add_parser("link")
    p.add_argument("--src", required=True)
    p.set_defaults(func=cmd_link)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
