# 02. 설치

GamePlanner는 두 가지를 깐다.

1. **진입 스킬 `game-planner`**: 도구의 스킬 폴더에 하나만 깐다. 게임 제작 요청이 오면 이 스킬이 상태 화면 → 경로표 → 단계 문서 하나로 이끈다. 이 문서의 앞부분이 이것을 다룬다.
2. **게임 프로젝트 설치본 `.game-planner/`**: 게임 저장소마다 깐다. [03. 프로젝트 부트스트랩](03_PROJECT_BOOTSTRAP.md)을 따른다.

## 저장소 받기

```bash
git clone https://github.com/bluehige/GamePlanner.git
```

## 진입 스킬 설치

```bash
python scripts/install_user.py --agents codex,claude
```

- `--agents`에는 쓰는 도구를 쉼표로 적는다. 값과 기본값은 `bootstrap_project.py --agents`와 같다(`python scripts/install_user.py --help`).
- 고른 도구마다 **사용자 범위 스킬 폴더**에 `game-planner/`를 깐다. 폴더 위치는 `adapters/tools.json`에서 읽고, 도구별 위치는 [08. 도구 대응표](08_TOOL_ADAPTERS.md)의 "사용자 범위 스킬 폴더" 줄에 있다. 여러 도구가 같은 폴더를 쓰면 한 번만 깐다.
- 사용자 범위에 까는 까닭: 프로젝트 안의 스킬 폴더는 게임 저장소의 상위 폴더에서 시작한 세션에서 늦게 뜨거나 아예 읽히지 않는다. 프로젝트 범위에 깔려면 `--project <게임 폴더>`를 준다(선택).
- 도구의 설정 파일(스킬을 따로 등록하는 파일 등)은 건드리지 않는다.

### 무엇이 깔리나

`entry/game-planner/` 폴더가 그대로 복사된다.

| 경로 | 내용 |
|---|---|
| `SKILL.md` | 진입 스킬 본문. 경로표, 하드 게이트, 단계 대응표가 들어 있다 |
| `scripts/status.py` | 상태 화면. 작업 폴더와 그 위쪽, 없으면 아래로 3단계까지 `.game-planner/`를 찾아 그 프로젝트의 상태를 보여 준다. 프로젝트 안의 코드는 실행하지 않는다. 옆의 `gp.py` 사본으로 `.game-planner/`의 설치 기록과 설정 파일을 읽고, 기록에 적힌 프로젝트 안 일반 파일의 해시만 계산한다. 프로젝트 밖을 가리키는 경로와 링크는 읽지 않고 화면에 알린다. 출력의 마지막 줄에 종료 코드를 적는다(`Exit code: N`. 0 상태 표시, 2 후보가 여럿, 3 프로젝트 없음, 4 화면을 만들지 못함) |
| `scripts/gp.py` | `scripts/gp.py`의 사본. `status.py`가 불러 쓴다 |
| `stages/NN.md` | 번호 스킬 20개의 본문. 고른 칸의 단계만 읽는다 |
| `templates/` | GamePlanner 템플릿 사본 |
| `VERSION` | 원본 버전 |
| `install.json` | 설치 기록: 원본 버전, 커밋과 작업 트리 상태, 원본 저장소 경로(`source_repo`), 깐 시각, 파일마다의 해시 |

`stages/`, `templates/`, `scripts/gp.py`, `VERSION`, `SKILL.md`의 생성 구간은 `python scripts/generate.py all`이 `skills/`, `templates/`, `scripts/gp.py`, `.codex-plugin/plugin.json`에서 만든다. 생성물이 낡았으면 `install_user.py`는 깔지 않고 먼저 생성기를 돌리라고 알린다.

### 갱신과 현황

- 저장소를 갱신한 뒤 `python scripts/install_user.py --update`를 실행하면 이 스크립트가 깐 사본을 모든 도구의 폴더에서 찾아 갱신한다(`--project`를 주면 그 프로젝트의 프로젝트 범위 폴더에서). 새로 깔지는 않고 `--agents`와 함께 쓰지 않는다. 설치 기록이 없는 `game-planner/`는 건너뛴다.
- 갱신은 바뀐 파일만 고치고, 원본에서 없어진 파일은 지운다. 바뀐 것이 없으면 아무것도 쓰지 않는다. 같은 `--agents` 값으로 다시 설치해도 결과는 같다.
- `--dry-run`: 아무것도 쓰지 않고 할 일을 보여 준다.
- `--status`: 쓰지 않고 모든 도구의 사용자 범위 폴더에 있는 사본과 버전만 보여 준다. `--project`를 주면 그 프로젝트의 프로젝트 범위 사본도 보인다. 사본의 버전이 서로 다르면 경고한다. 설치 끝에도 같은 현황이 나온다.
- 게임 프로젝트의 설치본이 진입 스킬보다 낡았으면 `status.py`가 `bootstrap_project.py --upgrade`를 권한다. 반대면 `install_user.py --update`를 권한다.

### 손댄 사본이 있을 때

- 설치 기록과 다른(손댄) 파일이 있으면 그 파일을 알리고 그 사본은 건드리지 않는다. 덮어쓰려면 `--force`를 준다. 원본에서 없어졌는데 손댄 파일은 `--force`에서도 남긴다.
- `game-planner/` 폴더가 있는데 `install.json`이 없으면(다른 곳에서 깐 스킬) 건드리지 않는다. `--force`면 그 위에 깐다.
- 설치 기록에 없는 낯선 파일은 그대로 둔다.
- 종료 코드: 0 성공. 1 거부되거나 실패한 사본이 있음, 갱신할 사본이 없음, 생성물이 낡음. 2 인자나 도구 자료 오류.

### 받은 프로젝트를 다룰 때

- 남에게 받은 게임 저장소의 파일과 설치 기록은 믿지 않는 자료로 다룬다.
- 설치·상태 스크립트는 설치 기록의 경로가 대상 폴더 밖을 가리키면 읽지도 지우지도 않는다. 그런 기록이 든 사본은 `--force` 없이는 건드리지 않고, `--force`여도 그 항목은 무시한다.
- 링크(심볼릭 링크, 정션)를 통해서는 읽지도 쓰지도 않고 거부한다. `--project`면 프로젝트 폴더에서 사본까지의 폴더도 본다. 그 길의 폴더 자리에 파일이 있어도 거부한다.
- 설치 기록의 항목이 원본 파일과 같은 파일이면(대소문자만 다른 이름, 하드 링크) 지우지 않는다.
- Windows `cmd.exe`는 현재 폴더의 `python.bat`·`python.exe`를 먼저 실행할 수 있다(환경 변수 `NoDefaultCurrentDirectoryInExePath`가 없을 때). 받은 프로젝트 폴더 안에서는 PowerShell이나 절대 경로의 파이썬을 쓴다.

## 번호 스킬을 프로젝트에 복사하기

번호 스킬 20개(`skills/`)를 게임 저장소의 `.agents/skills/`에 복사하려면 부트스트랩의 `--install-skills`를 쓴다([03. 프로젝트 부트스트랩](03_PROJECT_BOOTSTRAP.md)). 진입 스킬을 깔았다면 보통 필요 없다. 진입 스킬의 `stages/`가 같은 본문이다.

## 외부 스킬

외부 프로젝트는 자동 설치하지 않는다. `external/UPSTREAMS.lock.json`에 기록된 ref를 검토한 뒤 각 원본의 설치 절차를 따른다. 설치하지 않아도 GamePlanner 내부 기본 절차는 작동하지만, 전문 기능의 깊이는 낮아질 수 있다.

## 선택형 외부 설치

외부 스킬 목록과 고정 SHA를 확인하려면 `python scripts/install_upstreams.py --list`를 실행한다. 선택 설치는 [06. 외부 스킬 설치](06_EXTERNAL_INSTALLATION.md)를 따른다.
