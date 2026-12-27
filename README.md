# GamePlanner

AI와 함께 게임을 만들 때 필요한 **기획 전 검증, 작업 계약, 변경 영향 분석, 제작, 검수, 플레이테스트, 장기 기억, 출시 판단**을 하나의 순서로 묶은 게임 제작 Agent Skill 스택입니다.

이 저장소의 번호는 폴더 정렬용이 아니라 **게임 제작 생명주기의 기본 순서**입니다. 모든 단계를 매번 실행하는 것은 아니며, 진입 스킬 `game-planner`의 경로표(번호 스킬로는 `00-game-production-router`)가 현재 작업에 필요한 최소 단계만 고릅니다. `17-game-dev-memory`처럼 세션 전후에 재진입하는 교차 단계는 번호 위치와 별개로 필요한 시점에 삽입됩니다.

## 어느 도구에서 시작해도 같은 입구

Claude Code, Codex, Antigravity, Gemini CLI 가운데 무엇으로 시작해도 같은 세 걸음으로 들어갑니다.

1. 진입 스킬 `game-planner` 하나가 게임 제작 요청을 받습니다.
2. 상태 화면으로 프로젝트의 현재 단계, 계약 상태, 설치 상태를 봅니다.
3. 경로표에서 요청 유형과 규모(`lite`, `standard`, `full`)로 칸 하나를 고르고, 그 칸이 가리키는 단계 문서만 읽습니다.

스킬 본문과 템플릿에는 도구 이름을 쓰지 않습니다. 도구마다 다른 사실(안내 파일, 스킬 폴더, 헤드리스 명령)은 `adapters/tools.json` 한곳에 두고, 표와 실측 기록은 [`docs/08_TOOL_ADAPTERS.md`](docs/08_TOOL_ADAPTERS.md)에 있습니다.

## 기본 제작 흐름

```text
00 요청·저장소 상태 판독
01 아이디어 후보 포트폴리오 생성                선택
02 핵심 기획 질답과 게임 계약 확정              필수
03 게임별 전용 기획 스킬 생성                   프로젝트당 1회
04 가장 위험한 가정의 프로토타입 검증           조건부 필수
05 GDD·시스템 계약·기술 계획 작성               필수
06 개별 작업을 Work Order로 정규화              작업마다
07 변경 영향과 회귀 범위 분석                   중·고위험 변경마다
08 게임 UI·UX 설계                              해당 작업
09 아트 디렉션 확정                              아트 제작 전
10 그래픽·3D·VFX·애니메이션 자산 제작           해당 작업
11 전투·경제·성장 밸런스 실험                   해당 작업
12 엔진 구현                                     승인된 작업만
13 체계적 디버깅                                 오류 발생 시
14 콘텐츠·데이터·저장 호환 검증                 관련 변경 시
15 완료 주장 전 증거 검증                       모든 완료 전
16 플레이테스트 실험                            마일스톤마다
17 결정·사건·피드백·교훈을 LLM Wiki에 편입      세션 전후·사건 발생 시
18 성능·패키징·출시 준비 판단                   출시 후보 빌드
90 스킬 저장소 자체 품질 감사                   스킬 변경 시
```

상세 순서는 [`docs/00_USAGE_SEQUENCE.md`](docs/00_USAGE_SEQUENCE.md), 전체 카탈로그는 [`CATALOG.md`](CATALOG.md)를 참고합니다.

## 핵심 원칙

1. 아이디어를 바로 코드로 바꾸지 않는다. 먼저 플레이 경험과 위험 가정을 고정한다.
2. 사용자의 자연어 명령을 그대로 실행하지 않는다. 목표·범위·비범위·수용 기준·검증법을 작업 계약으로 정규화한다.
3. UI 변경, 아트 교체, 밸런스 수정에 다른 시스템 변경을 몰래 포함하지 않는다.
4. 버그 수정은 재현과 근본 원인 확인 뒤에 수행한다.
5. 테스트 통과, 빌드 성공, 실제 플레이 성공은 서로 다른 증거다.
6. 같은 실수를 반복하지 않도록 사건을 원문·해석·근본 원인·검증·예방 규칙으로 남긴다.
7. 외부 스킬은 원문을 복제하지 않고 버전 고정된 어댑터로 연결한다.

## 설치

Python 3.10 이상과 Git이 있으면 됩니다. 외부 패키지는 쓰지 않습니다.

### 1. 저장소 받기

```bash
git clone https://github.com/bluehige/GamePlanner.git
cd GamePlanner
```

### 2. 진입 스킬 깔기 (PC마다 한 번)

```bash
python scripts/install_user.py --agents codex,claude,antigravity,gemini
```

- `--agents`에는 쓰는 도구만 쉼표로 적습니다(기본값 `codex`).
- 고른 도구마다 사용자 범위 스킬 폴더에 `game-planner/` 폴더 하나를 만듭니다. 도구의 설정 파일은 건드리지 않습니다.
- 먼저 보려면 `--dry-run`, 깔린 사본을 보려면 `--status`, 저장소를 갱신한 뒤에는 `--update`를 씁니다.
- 손댄 사본이나 다른 곳에서 깐 같은 이름의 폴더는 `--force` 없이는 덮어쓰지 않습니다.

자세한 내용은 [`docs/02_INSTALLATION.md`](docs/02_INSTALLATION.md)를 참고합니다.

### 3. 게임 프로젝트에 설치하기 (게임마다 한 번)

```bash
python scripts/bootstrap_project.py ../MyGame \
  --slug my-game \
  --engine "Godot 4.5" \
  --platform "Windows" \
  --genre "Strategy Simulation" \
  --agents codex,claude
```

부트스트랩은 검증 스크립트·스키마·템플릿을 `.game-planner/`에 복사하고 프로젝트 `AGENTS.md`에 GamePlanner 블록을 추가합니다. `--agents`로 고른 도구가 `AGENTS.md`를 스스로 읽지 않으면 그 도구의 안내 파일(`CLAUDE.md`, `GEMINI.md`)에 `AGENTS.md`를 불러오는 짧은 블록을 더합니다.

이미 작성한 기획서로 제작을 시작하려면 `--plan`을 추가합니다. 기획서가 프로젝트에 복사되고, Agent는 `02`의 `INTAKE` 모드로 기획서에 없는 결정만 질문한 뒤 Game Contract를 만듭니다.

```bash
python scripts/bootstrap_project.py ../MyGame --slug my-game --engine "Godot 4.5" --plan ../기획서.md
```

GamePlanner를 갱신한 뒤에는 `--upgrade`로 프로젝트 설치본을 올립니다. 손댄 파일은 덮어쓰지 않고, 바꾸기 전 파일은 백업합니다. `--dry-run`을 붙이면 바뀔 내용만 보여 줍니다. 자세한 내용은 [`docs/03_PROJECT_BOOTSTRAP.md`](docs/03_PROJECT_BOOTSTRAP.md)를 참고합니다.

### 4. 쓰기

게임 폴더에서 쓰는 도구를 열고 평소처럼 요청합니다("이 버그 고쳐 줘", "이 기획서로 시작하자"). 진입 스킬이 상태 화면을 보고 경로를 정해 알린 뒤 작업합니다. 상태만 보려면 다음을 실행합니다.

```bash
python .game-planner/tools/gp.py status
```

상태 화면은 적힌 단계와 실제 기록이 어긋나는지, 영향 분석·검증·사람 플레이 기록이 빠졌는지도 알려 줍니다. 전체 경고는 `gp.py check`로 봅니다. Godot 프로젝트는 `gp.py godot-check`로 가져오기부터 테스트·내보내기까지 확인할 수 있고, `--twice`를 주면 테스트 결과가 두 번 모두 같은지도 봅니다.

## 외부 스킬 연동

이 저장소는 아래 시스템을 **어댑터 방식**으로 연결합니다.

- `bluehige/idea-diversity-engine`
- `mattpocock/skills`의 `grill-me`, `grilling`, `domain-modeling`, `wayfinder`
- `github/spec-kit`
- `bmad-code-org/bmad-module-game-dev-studio`
- `bluehige/UI_UX_Skill_for_Game`
- `jay6697117/agent-sprite-forge-codex-skill`
- `bluehige/blender_exprorter_for_Engine`
- `obra/superpowers`
- `gamedev-skills/awesome-gamedev-agent-skills`
- `Donchitos/Claude-Code-Game-Studios` (개념만 참고)
- Andrej Karpathy의 `LLM Wiki` 아이디어 파일

고정 버전과 라이선스는 [`external/UPSTREAMS.lock.json`](external/UPSTREAMS.lock.json), 포함 정책은 [`docs/04_EXTERNAL_SKILLS_POLICY.md`](docs/04_EXTERNAL_SKILLS_POLICY.md)에 기록합니다. 선택 설치 방법은 [`docs/06_EXTERNAL_INSTALLATION.md`](docs/06_EXTERNAL_INSTALLATION.md)를 참고합니다.

```bash
python scripts/install_upstreams.py --list
python scripts/install_upstreams.py --stage 08 --dry-run
```

## 저장소 구조

```text
entry/        모든 도구의 입구가 되는 진입 스킬 game-planner (경로표, 단계 문서 사본, 상태 화면)
skills/       실제 사용 순서로 번호가 붙은 Agent Skills (단계 문서의 원본)
adapters/     도구마다 다른 사실을 모은 자료 (tools.json)
templates/    게임 계약, 작업 계약, 사건, 플레이테스트, 출시 증거 템플릿
schemas/      자동 검증용 JSON Schema
scripts/      진입 스킬 설치, 프로젝트 초기화·갱신, 생성기, 저장소·위키·작업 계약 검증기
external/     외부 스킬 버전 고정 정보와 연결 정책
docs/         운용 규칙과 아키텍처
examples/     최소 예제
tests/        표준 라이브러리 기반 검증 테스트
```

## 검증

외부 패키지 없이 Python 3.10 이상에서 실행됩니다.

```bash
python scripts/validate_repository.py
python scripts/generate.py all --check
python scripts/validate_work_order.py examples/tactical-dungeon/work-order.json
python scripts/wiki_lint.py examples/tactical-dungeon/.game-wiki
python scripts/install_upstreams.py --list
python -m unittest discover -s tests -v
```

## 라이선스

GamePlanner가 직접 작성한 코드와 문서는 MIT License입니다. 외부 프로젝트는 각 원본 라이선스를 따르며 이 저장소에 원문을 번들하지 않습니다. 자세한 내용은 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)를 참고합니다.
