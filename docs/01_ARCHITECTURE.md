# 01. 아키텍처

GamePlanner는 세 계층을 분리한다.

```text
권위 계층
  GamePlanner 내부 스킬과 프로젝트별 계약

전문 지식 계층
  UI, 엔진, 장르, 아트 도구 등의 외부 스킬

증거·기억 계층
  Work Order, 변경 영향, 테스트, 사건 Wiki, 출시 근거
```

## 권위 순서

```text
저장소 AGENTS.md
> 프로젝트 Game Contract
> 프로젝트 전용 Foundation Skill
> 기능 Work Order
> 활성 전문 스킬
> 범용 외부 스킬
```

외부 스킬은 엔진 API나 세부 방법을 제공하지만, 프로젝트 범위와 완료 기준을 바꾸지 못한다.

## 입구와 도구별 차이

- 입구는 진입 스킬 `game-planner` 하나다(`entry/game-planner/`). 경로표, 하드 게이트, 단계 문서, 상태 화면을 싣고 도구의 사용자 범위 스킬 폴더에 깐다. 번호 스킬 `00`~`18`, `90`(`skills/`)이 원본이고 진입 스킬의 `stages/`는 그 사본이다.
- 도구마다 다른 사실(안내 파일, 스킬 폴더, 상위 폴더 세션, 헤드리스 명령)은 `adapters/tools.json`에만 둔다. 스킬 본문과 템플릿에는 도구 이름을 쓰지 않고, 저장소 검증이 이를 검사한다.
- 생성물은 `python scripts/generate.py all`로 만들고 손으로 고치지 않는다: `entry/game-planner/`의 `stages/`, `templates/`, `scripts/gp.py`, `VERSION`, `SKILL.md`의 생성 구간, 그리고 [08. 도구 대응표](08_TOOL_ADAPTERS.md).
- 진입 스킬의 상태 화면은 프로젝트 안의 코드를 실행하지 않는다. 스킬에 실린 `gp.py` 사본을 쓴다. 설치 기록과 설정 파일, 기록에 적힌 프로젝트 안 일반 파일, 그리고 `docs/game-planner/`와 `.game-wiki/`의 제작 기록만 읽고, 프로젝트 밖을 가리키는 경로와 링크는 읽지 않는다.

## 상태 저장

- 현재 제작 상태: `.game-planner/config.json`
- 승인된 기획: `docs/foundation/`
- 제작 단계 산출물: `docs/game-planner/`
- 장기 기억: `.game-wiki/`
- 프로젝트 전용 스킬: `.agents/skills/<slug>-foundation/`
- 코드·자산 변경 이력: Git

Git은 무엇이 바뀌었는지를 저장하고, Wiki는 왜 바뀌었으며 무엇을 다시 하면 안 되는지를 저장한다.
