# Changelog

## 0.2.0 - 2026-11-30

- `02-game-foundation-director`에 작성된 기획서를 Game Contract로 인수하는 `INTAKE` 모드 추가
- `PLAN_INTAKE` 템플릿과 사용 순서 `A2. 기획서가 이미 있을 때` 추가
- `bootstrap_project.py --plan`으로 기획서를 프로젝트에 편입하고 `state.source_plan`에 기록
- 부트스트랩이 검증 스크립트·스키마·템플릿을 게임 저장소의 `.game-planner/`에 복사
- 부트스트랩이 프로젝트 `AGENTS.md`에 GamePlanner 블록 추가
- `config.json`에 `state`, `documents`, `verification_commands`, `tools` 추가 (`schema_version` 1.1)
- 라우터가 `state.contract_status`로 계약 승인 여부를 판정
- `bootstrap_project.py --install-skills`로 번호 스킬을 프로젝트 `.agents/skills/`에 설치
- `INTAKE`가 기획서 이후의 정정 결정을 함께 대조하고 `PLAN_INTAKE`에 기록

## 0.1.0 - 2026-07-29

- 게임 제작 사용 순서에 맞춘 `00`~`18`, `90` 스킬 체계 추가
- 핵심 기획 질답, 프로젝트 빌더, 프로토타입, 작업 계약, 영향 분석 구현
- UI·아트·자산·밸런스·엔진 구현 어댑터 추가
- 디버깅, 데이터·저장 검증, 완료 증거, 플레이테스트, LLM Wiki, 출시 게이트 추가
- 외부 스킬 버전 고정 manifest와 제3자 고지 추가
- 프로젝트 bootstrap, 저장소 검증, 작업 계약 검증, Wiki lint 스크립트 추가
