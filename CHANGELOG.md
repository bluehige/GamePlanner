# Changelog

## Unreleased

- `bootstrap_project.py --upgrade` 추가: 관리 파일은 설치 원본 그대로일 때만 새 버전으로 바꾸고, `config.json`은 키 단위로 병합하고, 사용자 문서는 쓰지 않음
- 설치 기록 `.game-planner/install.json` 추가: 출처 커밋, 미커밋 여부, 버전, 관리 파일·`AGENTS.md` 블록·`.game-wiki/SCHEMA.md`의 해시, 기획서 해시와 수정 시각
- 설치 기록이 없는 프로젝트는 `v0.2.0` 태그를 `git show`로 읽어 원본과 비교
- `--upgrade`와 `--force`가 바꾸기 전 파일을 `.game-planner/backups/<시각>/`에 백업하고 경로를 출력 (`--force`가 교체하는 범위는 그대로)
- `--dry-run` 추가: 바뀔 파일, 백업될 파일, 손으로 옮길 문서만 출력
- 템플릿이 바뀐 문서를 "이미 채운 문서에는 반영되지 않는다"는 안내와 함께 목록으로 표시
- 검사 로직을 `gp.py`로 옮기고 `status`, `validate-work-order`, `wiki-lint` 하위 명령 추가 (`validate_work_order.py`, `wiki_lint.py`는 진입점으로 유지)
- 해시 계산을 한 함수로 통일 (CRLF·CR을 LF로 바꾼 뒤 SHA-256)
- `PLAN_INTAKE`의 기획서 버전 칸을 기획서 해시와 수정 시각으로 채움
- 새로 만드는 파일은 LF로 쓰고 기존 `AGENTS.md`·`.gitattributes`는 원래 줄바꿈을 유지. `--gitattributes`로 게임 저장소에 LF 고정 블록 추가 (선택)
- Windows 파이프 출력에서도 한글이 깨지지 않도록 모든 스크립트의 출력을 UTF-8로 설정
- `install_upstreams.py --dry-run`이 `installed` 대신 `would install`을 출력
- 저장소에 `.gitattributes`(`* text=auto eol=lf`) 추가
- CI를 Windows·Ubuntu와 Python 3.10·3.12에서 실행하고 한글 경로, 명령줄 실행, 실패 사례 테스트 추가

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
