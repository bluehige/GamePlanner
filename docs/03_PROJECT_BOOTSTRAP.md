# 03. 프로젝트 초기화

`bootstrap_project.py`는 기존 게임 프로젝트를 삭제하지 않고, 존재하지 않는 GamePlanner 기본 파일만 생성한다. 이미 설치한 프로젝트의 GamePlanner 파일을 새 버전으로 올릴 때는 `--upgrade`를 쓴다.

```text
AGENTS.md                                   GamePlanner 블록만 추가 (정본 안내)
CLAUDE.md, GEMINI.md                        --agents로 고른 도구에 필요할 때만, 블록만 추가
.game-planner/config.json
.game-planner/install.json                  설치 기록 (버전, 출처 커밋, 해시)
.game-planner/tools/gp.py                   검사 로직과 status 명령
.game-planner/tools/validate_work_order.py
.game-planner/tools/wiki_lint.py
.game-planner/schemas/
.game-planner/templates/
.game-planner/backups/<시각>/               --force·--upgrade가 바꾸기 전 사본 (필요할 때만)
.game-wiki/SCHEMA.md
.game-wiki/index.md
.game-wiki/log.md
.game-wiki/current-state.md
.game-wiki/raw/
.game-wiki/project/
.game-wiki/decisions/
.game-wiki/incidents/
.game-wiki/rules/
.game-wiki/experiments/
.game-wiki/playtests/
.game-wiki/verifications/
.game-wiki/releases/
.game-wiki/handoffs/
docs/foundation/GAME_CONTRACT.md
docs/foundation/CONTEXT.md
docs/foundation/DECISION_LOG.md
docs/foundation/RISK_REGISTER.md
docs/foundation/PROTOTYPE_BRIEF.md
docs/foundation/GAME_DESIGN_SPEC.md
docs/game-planner/<production-output-folders>/
.agents/skills/<slug>-foundation/SKILL.md
```

## 실행

```bash
python scripts/bootstrap_project.py ../MyGame \
  --slug my-game \
  --title "My Game" \
  --engine "Godot 4.5" \
  --platform Windows \
  --platform Linux \
  --genre "Strategy Simulation"
```

이미 존재하는 파일은 기본적으로 **건너뛰며 덮어쓰지 않는다**. 출력에 skipped 목록이 표시된다. 이미 설치한 프로젝트를 새 버전으로 올릴 때는 `--force`가 아니라 `--upgrade`를 쓴다.

`--force`는 GamePlanner가 만드는 모든 경로를 교체한다. 채워 둔 `docs/foundation/` 문서도 다시 쓰고, `config.json`도 새로 쓰므로 `state`와 `verification_commands`가 초기값으로 돌아간다. 교체하기 전에 내용이 달라지는 기존 파일을 `.game-planner/backups/<YYYYMMDD-HHMMSS>/`에 같은 상대 경로로 복사하고 출력에 그 폴더를 적는다. 그래도 사용 전에 Git 상태와 diff를 확인한다.

`--dry-run`을 붙이면 쓰일 파일과 백업될 파일만 보여 주고 아무것도 쓰지 않는다. `--upgrade`와 함께 쓸 수 있다.

읽거나 합치거나 쓰거나 백업할 경로(대상 폴더 아래)의 어느 부분이 링크(심볼릭 링크, 정션)이거나, 블록을 합칠 기존 파일(`AGENTS.md` 같은 안내 파일, `.gitattributes`)이 UTF-8 텍스트가 아니면 아무것도 쓰지 않고 멈춘다. 걸린 경로를 모두 보여 주고, 링크는 일반 파일·폴더로 바꾸고 파일은 UTF-8로 저장하라고 안내한다. 한 도구의 안내 파일(`CLAUDE.md` 등)이면 그 도구를 `--agents`에서 빼도 된다. `--force`, `--dry-run`, `--upgrade`에서도 같다.

폴더여야 할 자리에 파일이 있거나 쓰려는 파일 자리에 폴더가 있을 때도 걸린 경로를 보여 주고 아무것도 쓰지 않은 채 멈춘다. 쓰는 도중에 실패하면(디스크가 가득 참, 쓰기 권한 없음) 실패한 경로와 그때까지 쓴 파일 수를 알리고 종료 코드 2로 끝난다. 설치 기록은 마지막에 쓰므로 그 실행은 기록에 남지 않는다. 원인을 없앤 뒤 같은 명령을 다시 실행한다.

종료 코드: 0 완료, 2 인자 오류이거나 실행을 거부함(출력이 `GamePlanner bootstrap FAILED` 또는 `GamePlanner upgrade FAILED`로 시작한다).

초기화 후 가장 먼저 `docs/foundation/GAME_CONTRACT.md`를 완성하고 `02-game-foundation-director`의 완료 게이트를 통과한다.

## 도구 고르기 (`--agents`)

이 프로젝트에서 쓸 에이전트 도구를 쉼표로 고른다. 값은 `codex`, `claude`, `antigravity`, `gemini`(Gemini CLI)이고, 주지 않으면 `codex`다. 대소문자와 순서는 상관없고, 기록할 때는 위 순서로 맞춘다. 모르는 값을 주면 고를 수 있는 값을 보여 주고 아무것도 쓰지 않은 채 종료 코드 2로 멈춘다.

```bash
python scripts/bootstrap_project.py ../MyGame --slug my-game --agents codex,claude,antigravity,gemini
```

| 값 | 생기는 것 |
| --- | --- |
| (무엇을 고르든) | `AGENTS.md`의 GamePlanner 블록. 안내의 정본이다 |
| `codex` | 추가 파일 없음 |
| `claude` | `CLAUDE.md`에 `@AGENTS.md`를 불러오는 10줄 이하 블록 |
| `antigravity` | 추가 파일 없음 |
| `gemini` | `GEMINI.md`에 `@AGENTS.md`만 불러오는 짧은 블록 |

- 블록 문안은 `templates/CLAUDE_BLOCK.template.md`, `templates/GEMINI_BLOCK.template.md`에 있다. 어느 도구에 어느 파일이 필요한지는 `adapters/tools.json`의 `guidance_block`이 정하고, 그 근거는 [08. 도구 대응](08_TOOL_ADAPTERS.md)에 있다.
- `CLAUDE.md`·`GEMINI.md` 블록은 `AGENTS.md` 블록과 같은 표시(`<!-- game-planner:start -->` ~ `<!-- game-planner:end -->`)와 같은 규칙을 쓴다. 파일이 없으면 블록만 든 파일을 만들고, 있으면 기존 내용 뒤에 덧붙이며, 다시 실행해도 블록은 하나다.
- 고른 값은 설치 기록의 `agents`에 남는다. `--force` 없이 다시 실행하면 기록된 도구와 새로 고른 도구를 합쳐 기록하고, 빠진 블록만 만든다.
- 설치한 뒤 도구를 바꾸려면 `--upgrade --agents <값>`을 쓴다(아래 `--upgrade` 참고).

## 파일 종류

| 종류 | 파일 | 기본 실행 | `--upgrade` |
| --- | --- | --- | --- |
| 관리 파일 | `.game-planner/tools/`, `.game-planner/schemas/`, `.game-planner/templates/`, `--install-skills`로 복사한 번호 스킬, `AGENTS.md`와 고른 도구의 `CLAUDE.md`·`GEMINI.md`에 든 GamePlanner 블록 | 없을 때만 만든다 | 설치 원본 그대로면 새 버전으로 바꾸고, 손댄 파일은 그대로 두고 알린다 |
| 혼합 파일 | `.game-planner/config.json` | 없을 때만 만든다 | 키 단위로 병합한다 |
| 사용자 파일 | `docs/foundation/`, `.agents/skills/<slug>-foundation/`, `.game-wiki/`의 기록, `AGENTS.md`·`CLAUDE.md`·`GEMINI.md`의 블록 밖 | 없을 때만 만든다 | 쓰지 않는다 |

`.game-wiki/SCHEMA.md`는 사용자 파일로 다루되, 설치한 원본 그대로일 때만 `--upgrade`가 새 버전으로 바꾼다.

## 버전 올리기 (`--upgrade`)

```bash
python scripts/bootstrap_project.py ../MyGame --upgrade --dry-run
python scripts/bootstrap_project.py ../MyGame --upgrade
python scripts/bootstrap_project.py ../MyGame --upgrade --agents codex,claude --dry-run
```

- 프로젝트 값(slug, 제목, 엔진, 플랫폼, 장르, 기획서 경로, 스킬 설치 여부)은 `config.json`에서 읽는다. `--slug`, `--title`, `--engine`, `--platform`, `--genre`, `--plan`, `--install-skills`, `--force`와 함께 쓰면 아무것도 쓰지 않고 종료 코드 2로 멈춘다. 함께 쓸 수 있는 설치 옵션은 `--dry-run`, `--gitattributes`, `--agents`다.
- 안내 블록은 설치 기록의 `agents`대로 다룬다(기록에 `agents`가 없는 옛 설치본은 `codex`로 본다). `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`의 블록 모두 관리 파일과 같은 규칙으로 갱신하고 해시를 기록한다.
- `--agents <값>`을 주면 설치 기록의 `agents`를 그 값으로 바꾸고, 새로 든 도구의 블록을 만든다. 값에서 빠진 도구의 블록은 지우지 않고 그대로 두며, 더는 관리하지 않는다는 것을 출력(`Note:`)으로 알리고 기록의 `blocks`에서 뺀다. 출력 첫머리의 `Agents: codex -> codex, claude`가 바뀌는 값을 보여 주고, `--dry-run`과 함께 쓰면 이 변화도 쓰지 않고 보여 준다.
- 관리 파일은 설치 원본의 해시와 비교한다. 원본과 같으면 새 버전으로 바꾸고, 없으면 새로 만들고, 원본과 다르면(손댄 파일) 그대로 두고 `Kept` 목록에 올린다. 출력의 `~`는 바뀌는 파일, `+`는 새로 생기는 파일이다.
- 원본은 `.game-planner/install.json`의 해시다. 설치 기록이 없는 프로젝트(0.2.0까지의 버전으로 설치)는 GamePlanner 저장소의 `v0.2.0` 태그에서 `git show`로 꺼낸 템플릿을 `config.json`의 값으로 채워 원본으로 삼는다. 이때 `config.json`의 `game_planner_version`은 판정에 쓰지 않는다. GamePlanner가 Git 저장소가 아니거나 태그를 읽을 수 없으면, 이번 버전과 다른 파일은 모두 그대로 두고 그 사실을 알린다.
- 바꾸기 전에 내용이 달라지는 파일을 `.game-planner/backups/<시각>/`에 복사하고 그 폴더를 출력한다. `.game-planner/backups/.gitignore`(`*`)가 백업을 커밋에서 뺀다.
- 실행이 끝나면 설치 기록을 새로 쓴다. 기록이 없던 프로젝트는 이때 기록이 생기고, 다음부터는 기록의 해시로 판정한다. 바꿀 것이 없으면 `Already up to date`를 출력하고 아무것도 쓰지 않는다.
- 사용자 문서는 쓰지 않는다. 문서를 만든 템플릿이 바뀌었으면 "이미 채운 문서에는 반영되지 않는다"는 안내와 함께 문서, 비교할 템플릿 사본(`.game-planner/templates/…`), 늘어난 줄 수를 보여 준다. 새 항목은 사람이 옮긴다.
- 없어진 사용자 문서는 다시 만들지 않고 목록만 보여 준다. 필요하면 `--upgrade` 없이 부트스트랩을 다시 실행해 빠진 파일만 추가한다.
- 새 버전이 더 이상 배포하지 않는 관리 파일은 지우지 않고 알린다.

`config.json` 병합 규칙:

- 새 값으로 바꾸는 키: `game_planner_version`, `tools`, `skill_sequence`.
- `schema_version`은 GamePlanner가 쓰던 값(`1.0`, `1.1`)일 때만 새 값으로 올린다.
- 그대로 두는 키: `project_slug`, `game_title`, `engine`, `platforms`, `genre`, `created_at`, `state`, `documents`, `verification_commands`, `skills_installed`, 손으로 추가한 키. `skills_installed`는 번호 스킬 사본을 새로 고칠지 정하는 데만 쓴다.
- 새 버전에 생긴 키와 `documents`의 새 하위 키는 없을 때만 추가한다.

## 설치 기록 (`install.json`)

부트스트랩과 `--upgrade`가 `.game-planner/install.json`에 남긴다.

```json
{
  "record_version": 1,
  "game_planner_version": "0.2.0",
  "source": {"commit": "<GamePlanner 커밋>", "dirty": false},
  "installed_at": "2026-11-30T09:00:00+09:00",
  "installed_by": "bootstrap_project.py",
  "hash_method": "sha256 of the UTF-8 bytes after turning CRLF and CR into LF",
  "agents": ["codex", "claude"],
  "managed": {".game-planner/tools/gp.py": "<sha256>"},
  "blocks": {"AGENTS.md": "<sha256>", "CLAUDE.md": "<sha256>"},
  "wiki_schema": {".game-wiki/SCHEMA.md": "<sha256>"},
  "document_templates": {
    "docs/foundation/GAME_CONTRACT.md": {"template": "GAME_CONTRACT.template.md", "sha256": "<sha256>"}
  },
  "plan": {"path": "docs/foundation/source/기획서.md", "sha256": "<sha256>", "modified_at": "2026-11-30T08:57:00+09:00"}
}
```

- `source`는 설치에 쓴 GamePlanner 저장소의 커밋과 미커밋 변경 여부다. GamePlanner가 Git 저장소가 아니면 `null`이다.
- 해시는 CRLF·CR을 LF로 바꾼 뒤 계산한다. 줄바꿈만 다른 파일은 같은 파일로 본다.
- `agents`는 `--agents`로 고른 도구 ID 목록이다. `blocks`의 해시는 표시 줄을 포함한 블록 부분만으로 계산한다. `agents`가 없는 기록은 `["codex"]`로 본다.
- `--upgrade` 뒤에는 `previous`에 이전 버전과 판정 근거(`install record` 또는 `git show v0.2.0`)가 남는다.
- 기록이 없는 기존 프로젝트에 `--upgrade`나 `--force` 없이 부트스트랩을 다시 실행하면 기록을 만들지 않고 `--upgrade`를 안내한다. 기록은 `--upgrade`가 원본과 비교한 뒤 만든다.

## 기획서가 이미 있을 때

```bash
python scripts/bootstrap_project.py ../MyGame \
  --slug my-game \
  --engine "Godot 4.5" \
  --platform Windows \
  --plan ../기획서.md
```

- 기획서가 대상 저장소 밖에 있으면 `docs/foundation/source/`로 복사한다. 안에 있으면 복사하지 않고 경로만 기록한다.
- `docs/foundation/PLAN_INTAKE.md`가 추가로 생성된다. 기획서 버전 칸에는 기획서 해시와 수정 시각이 들어가고, 같은 값이 설치 기록의 `plan`에 남는다.
- `config.json`의 `state.source_plan`에 기획서 경로가 기록되고, 라우터는 이를 보고 `02`의 `INTAKE` 모드로 보낸다.

## 게임 저장소에 복사되는 도구

스킬은 게임 저장소 안에서 실행되므로 검증 스크립트·스키마·템플릿의 사본을 `.game-planner/` 아래에 둔다. 사본의 출처 버전과 커밋은 `.game-planner/install.json`에 기록된다.

검사 로직은 `gp.py` 하나에 있다. `validate_work_order.py`와 `wiki_lint.py`는 이름·인자·종료 코드를 그대로 유지하는 진입점이고, 도구 폴더에 `gp.py`만 있어도 하위 명령으로 같은 검사를 돌릴 수 있다.

```bash
python .game-planner/tools/validate_work_order.py docs/game-planner/work-orders/WO-2026-0001.json
python .game-planner/tools/wiki_lint.py .game-wiki
python .game-planner/tools/gp.py validate-work-order docs/game-planner/work-orders/WO-2026-0001.json
python .game-planner/tools/gp.py wiki-lint .game-wiki
python .game-planner/tools/gp.py status
```

기록 점검과 Godot 점검은 `gp.py`에만 있다.

```bash
python .game-planner/tools/gp.py check
python .game-planner/tools/gp.py godot-check . --godot <Godot 실행 파일> --test res://tests/run.gd --export Web
```

`gp.py check`는 파일만 읽고 다음을 경고한다. 경고가 있어도 종료 코드는 0이고, `--strict`를 주면 1이다. `status`도 같은 경고를 앞에서 8개까지 보여 준다.

- `state.current_stage`가 05 이하이거나 계약이 미승인인데 제품 Work Order가 있음
- 검증기를 통과하지 못하는 Work Order(빈말로 채운 것 포함)
- 중·고위험인데 영향 분석이 없거나, 검증 기록이 없는 Work Order. 기록은 경로나 본문 앞 1,000자에 `WO-YYYY-NNNN`이 있어야 찾는다
- 제품 Work Order가 3건 이상인데 사람의 플레이 기록이 없음
- `current-state.md`가 3,000자나 80줄을 넘음(`wiki-lint`도 알리지만 실패로 치지 않음)

`gp.py godot-check`는 **프로젝트 코드를 실행한다**. 믿는 프로젝트에서만 쓴다. 가져오기, 모든 `.gd` 컴파일, 첫 장면 300프레임, `--test` 러너, `--export` 프리셋을 차례로 돌리고 첫 실패에서 멈춘다. 종료 코드가 0이어도 로그에 오류가 있거나 제한 시간(`--timeout`, 단계마다 기본 300초)을 넘기면 실패다. 새로 받은 사본은 첫 가져오기에서 일시적인 오류를 내므로, 오류가 나면 한 번 더 돌려 두 번째 결과로 판정한다. 가져오기는 프로젝트의 `.godot/`과 `.import`·`.uid` 파일을 만들 수 있고, 내보낸 결과는 임시 폴더에 만들었다가 지운다. 종료 코드는 통과 0, 실패 1, 실행 못 함 2다.

첫 장면과 테스트는 `--fixed-fps 60`으로 돌린다. 이 값이 없으면 같은 테스트라도 PC가 바쁜 정도에 따라 물리 계산 횟수가 달라진다. `--twice`를 주면 각 테스트를 두 번 돌려 출력이 한 줄이라도 다르면 실패로 친다. 걸린 시간이나 현재 시각을 출력하는 러너는 그 줄 때문에 늘 실패하므로 그 출력을 빼고 쓴다. 통과하면 다시 돌렸을 때 결과가 달라질 수 있는 곳(`--fixed-fps` 없는 헤드리스 실행, 공용 난수, `StringName` 배열의 `sort()`)을 `Repeatability hints`로 보여 준다. 글자만 찾은 힌트라 실패로 치지 않으며, 연출용 난수처럼 문제가 아닌 것도 섞인다. 힌트가 없다고 결과가 늘 같다는 뜻은 아니다.

`gp.py status`는 설치 기록(버전, 출처 커밋, 설치 시각, 기획서 해시)을 보여 주고, 기록과 해시가 다른 관리 파일(손으로 고친 파일)과 없어진 관리 파일을 가리킨다. 기록된 도구(`- Agents: codex, claude`)와 기록에 든 안내 블록마다 기록과 같은지(`- Guidance blocks: AGENTS.md matches the record; CLAUDE.md matches the record`)도 한 줄씩 보여 준다. `--root`를 주지 않으면 현재 폴더에서 위로 올라가며 `.game-planner/`가 있는 폴더를 찾는다. 설치 기록이 없으면 종료 코드 1과 함께 `--upgrade`를 안내한다. 기록의 경로가 프로젝트 밖을 가리키거나 링크를 지나거나 일반 파일이 아니면 읽지 않고 `Record entries not read` 아래에 이유와 함께 보인다.

## 줄바꿈

- 새로 만드는 파일은 OS와 상관없이 LF로 쓴다. 기획서 사본만 원본 바이트를 그대로 복사한다.
- 기존 `AGENTS.md`·`CLAUDE.md`·`GEMINI.md`(블록 추가·교체)와 `.gitattributes`는 파일이 쓰던 줄바꿈을 따른다. 블록 밖 내용은 바꾸지 않는다.
- `--gitattributes`를 주면 대상 저장소의 `.gitattributes`에 GamePlanner 파일(`.game-planner/`, `.game-wiki/`, `docs/foundation/`, `docs/game-planner/`, `.agents/skills/`)을 LF로 고정하는 블록(`# game-planner:start` ~ `# game-planner:end`)을 추가한다. 주지 않으면 `.gitattributes`를 만들지도 고치지도 않는다.

## 스킬 설치

`--install-skills`를 주면 번호 스킬 20개의 `SKILL.md`를 대상 저장소의 `.agents/skills/<번호>-<이름>/`에 복사하고 `config.json`의 `skills_installed`를 `true`로 기록한다. 스킬을 전역에 설치하지 않았다면 이 옵션이 있어야 `AGENTS.md` 블록이 가리키는 스킬이 실제로 존재한다.

## AGENTS.md 블록

대상 저장소의 `AGENTS.md`에 `<!-- game-planner:start -->`와 `<!-- game-planner:end -->` 사이의 블록을 추가한다. 이 블록이 정본이고, `CLAUDE.md`·`GEMINI.md`의 블록(`--agents`)은 이 파일을 불러올 뿐 내용을 옮겨 적지 않는다. 파일이 없으면 만들고, 있으면 기존 내용 뒤에 덧붙인다. 블록이 이미 있으면 건너뛰며 `--force`일 때만 블록 부분을 교체한다. `--upgrade`는 블록이 설치 원본 그대로일 때만 교체한다. 블록 밖의 내용은 건드리지 않는다.

## config.json의 상태

```json
{
  "state": {
    "current_stage": "02",
    "contract_status": "draft",
    "source_plan": "docs/foundation/source/기획서.md"
  },
  "verification_commands": {"build": "UNSET", "test": "UNSET", "run": "UNSET"}
}
```

- `contract_status`는 `draft` 또는 `approved`다. `02`에서 사용자가 계약 요약을 승인했을 때만 `approved`로 바꾼다.
- `current_stage`는 라우터가 단계의 완료 게이트를 통과할 때 갱신한다.
- `verification_commands`는 `03`에서 실제로 실행해 본 명령으로 채운다.
