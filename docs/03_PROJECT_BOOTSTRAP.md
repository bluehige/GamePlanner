# 03. 프로젝트 초기화

`bootstrap_project.py`는 기존 게임 프로젝트를 삭제하지 않고, 존재하지 않는 GamePlanner 기본 파일만 생성한다.

```text
AGENTS.md                                   GamePlanner 블록만 추가
.game-planner/config.json
.game-planner/tools/validate_work_order.py
.game-planner/tools/wiki_lint.py
.game-planner/schemas/
.game-planner/templates/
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

이미 존재하는 파일은 기본적으로 **건너뛰며 덮어쓰지 않는다**. 출력에 skipped 목록이 표시된다. `--force`는 GamePlanner가 관리하는 동일 경로를 교체하므로, 사용 전에 Git 상태와 diff를 확인한다. `--force`는 `config.json`도 새로 쓰므로 `state`와 `verification_commands`가 초기값으로 돌아간다.

초기화 후 가장 먼저 `docs/foundation/GAME_CONTRACT.md`를 완성하고 `02-game-foundation-director`의 완료 게이트를 통과한다.

## 기획서가 이미 있을 때

```bash
python scripts/bootstrap_project.py ../MyGame \
  --slug my-game \
  --engine "Godot 4.5" \
  --platform Windows \
  --plan ../기획서.md
```

- 기획서가 대상 저장소 밖에 있으면 `docs/foundation/source/`로 복사한다. 안에 있으면 복사하지 않고 경로만 기록한다.
- `docs/foundation/PLAN_INTAKE.md`가 추가로 생성된다.
- `config.json`의 `state.source_plan`에 기획서 경로가 기록되고, 라우터는 이를 보고 `02`의 `INTAKE` 모드로 보낸다.

## 게임 저장소에 복사되는 도구

스킬은 게임 저장소 안에서 실행되므로 검증 스크립트·스키마·템플릿의 사본을 `.game-planner/` 아래에 둔다. 사본의 출처 버전은 `config.json`의 `game_planner_version`에 기록된다.

```bash
python .game-planner/tools/validate_work_order.py docs/game-planner/work-orders/WO-2026-0001.json
python .game-planner/tools/wiki_lint.py .game-wiki
```

## 스킬 설치

`--install-skills`를 주면 번호 스킬 20개의 `SKILL.md`를 대상 저장소의 `.agents/skills/<번호>-<이름>/`에 복사하고 `config.json`의 `skills_installed`를 `true`로 기록한다. 스킬을 전역에 설치하지 않았다면 이 옵션이 있어야 `AGENTS.md` 블록이 가리키는 스킬이 실제로 존재한다.

## AGENTS.md 블록

대상 저장소의 `AGENTS.md`에 `<!-- game-planner:start -->`와 `<!-- game-planner:end -->` 사이의 블록을 추가한다. 파일이 없으면 만들고, 있으면 기존 내용 뒤에 덧붙인다. 블록이 이미 있으면 건너뛰며 `--force`일 때만 블록 부분을 교체한다. 블록 밖의 내용은 건드리지 않는다.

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
