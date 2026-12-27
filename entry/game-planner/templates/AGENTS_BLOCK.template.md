<!-- game-planner:start -->
## GamePlanner

이 저장소는 GamePlanner 제작 규칙을 따른다. 이 블록은 `bootstrap_project.py`가 관리한다.

- 게임 제작·수정·디버깅 요청은 파일을 바꾸기 전에 `python .game-planner/tools/gp.py status`로 상태를 보고, `game-planner` 스킬의 경로표에서 경로를 정한다. 번호 스킬 사본이 있으면 `game-production-router`(00)가 같은 경로표다.
- 현재 단계와 계약 승인 상태는 `.game-planner/config.json`의 `state`에 있다.
- `state.contract_status`가 `approved`가 아니면 제품 코드를 시작하지 않는다. 명시적 throwaway prototype만 예외다.
- `state.source_plan`에 기획서가 있고 계약이 미승인이면 `game-foundation-director`(02)의 `INTAKE` 모드부터 시작한다.
- 기획 계약은 `docs/foundation/GAME_CONTRACT.md`, 프로젝트 전용 스킬은 `.agents/skills/{{project_slug}}-foundation/SKILL.md`다.
- 번호 스킬 본문은 `.agents/skills/<번호>-<이름>/SKILL.md`에 있다(`.game-planner/config.json`의 `skills_installed`가 `true`일 때).
- 스킬을 자동으로 불러오지 않는 도구에서는 해당 파일을 직접 읽고 따른다.
- 빌드·테스트·실행 명령은 `.game-planner/config.json`의 `verification_commands`에 있다. `UNSET`이면 먼저 채운다.
- 세션을 시작할 때 `.game-wiki/current-state.md`를 읽고, 끝낼 때 갱신한다.
- 상태 화면의 `Record warnings`는 파일에서 직접 센 결과다. 이번 요청과 관련된 경고는 먼저 해결하거나 사용자에게 알린다.

검증 명령:

```bash
python .game-planner/tools/validate_work_order.py docs/game-planner/work-orders/<work-order>.json
python .game-planner/tools/wiki_lint.py .game-wiki
python .game-planner/tools/gp.py check
```
<!-- game-planner:end -->
