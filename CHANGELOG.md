# Changelog

## 0.5.0 - 2026-12-27

다른 프로젝트 네 곳에서 개념을 더 골라 다시 만들었다(출처와 제외한 것은 `docs/04_EXTERNAL_SKILLS_POLICY.md`).

- `gp.py godot-check`가 테스트도 `--fixed-fps 60`으로 실행. 이전에는 PC가 바쁜 정도에 따라 물리 계산 횟수가 달라졌음. **실제 시간에 기대던 테스트는 결과가 달라질 수 있음**
- `gp.py godot-check --twice` 추가: 테스트를 두 번 돌려 출력이 다르면 실패
- `gp.py godot-check`가 다시 돌렸을 때 결과가 달라질 수 있는 곳을 힌트로 표시(실패로 치지 않음)
- 단계 07, 11, 13, 15, 16과 플레이 기록·밸런스 템플릿에 짧은 규칙 추가

## 0.4.0 - 2026-12-27

비슷한 프로젝트 네 곳에서 개념을 골라 다시 만들었다(출처와 제외한 것은 `docs/04_EXTERNAL_SKILLS_POLICY.md`).

- `gp.py check` 추가, `gp.py status`에도 표시: 적힌 단계와 기록의 불일치, 검증기를 통과하지 못하는 Work Order, 빠진 영향 분석과 검증 기록, 사람 플레이 기록 없음, 커진 `current-state.md`를 경고. 파일만 읽고, 기본은 경고만(`--strict`면 종료 코드 1)
- `gp.py godot-check` 추가: 가져오기, 스크립트 컴파일, 첫 장면, 테스트 러너, 내보내기를 헤드리스로 돌리고 종료 코드 0 뒤에 숨은 로그 오류와 시간 초과도 실패로 처리. 직접 부를 때만 프로젝트 코드를 실행
- `validate-work-order`가 필수 칸의 빈말(`x`, `미정`, `TBD`, `정상 동작` 등)을 거부. **이전에 통과하던 계약이 실패할 수 있음**
- `validate-work-order`가 범위 칸이 `null`이거나 위험도가 목록일 때 트레이스백 대신 오류를 출력
- `wiki-lint`가 `current-state.md`의 크기를 경고(통과 여부는 그대로)
- 템플릿 `PLAY_RECORD.template.md` 추가: 한 사람의 플레이를 다섯 칸으로 남김
- 단계 04, 06, 07, 12, 13, 15, 16, 17, 18에 증거와 사람 확인 규칙 보강

## 0.3.0 - 2026-12-07

- 진입 스킬 `game-planner` 추가(`entry/game-planner/`): Claude Code, Codex, Antigravity, Gemini CLI 어느 도구에서 시작해도 상태 화면 → 경로표 → 단계 문서 하나로 들어가는 스킬 하나. 번호 스킬 20개의 본문(`stages/NN.md`), 템플릿, `gp.py` 사본을 함께 싣고 모두 `scripts/generate.py`가 생성
- 진입 스킬의 `scripts/status.py`: 작업 폴더와 그 위, 없으면 아래 3단계까지 프로젝트를 찾아 상태를 표시. 프로젝트 안의 코드는 실행하지 않고(스킬에 실린 `gp.py` 사본 사용), 설치 기록과 설정 파일, 기록에 적힌 프로젝트 안 일반 파일만 읽음. 프로젝트 설치본이나 스킬 사본이 낡았으면 갱신 명령을 안내
- 진입 스킬이 상태 화면을 실행하지 못할 때의 절차 추가: 종료 코드 `4`이거나 실행 자체가 안 되면 `.game-planner/config.json`을 직접 읽고 그 사실을 알린 뒤 계속함
- 상태 화면이 출력의 마지막 줄에 종료 코드를 적음(`Exit code: N`). 진입 스킬은 상태 화면을 `python`으로(`python3`·`py -3`은 `python` 명령이 없을 때만) 명령 하나만 실행하게 하고, 다른 명령을 이어 붙이거나 출력을 자르지 않게 함. 좁은 권한 규칙으로 돌린 `claude -p` 실측에서 종료 코드 출력을 이어 붙인 호출과 `py -3` 호출이 거부됐고, 고친 뒤 다시 돌린 네 번은 첫 호출이 바로 통과함
- 받은 프로젝트의 파일을 믿지 않는 자료로 처리(`status.py`, `gp.py`, `install_user.py`, `bootstrap_project.py`): 설치 기록의 경로가 대상 폴더 밖을 가리키면 읽지도 지우지도 않고, 링크(심볼릭 링크, 정션)를 통해서는 읽지도 쓰지도 않음. 폴더 자리에 파일이 있거나 쓰려는 파일 자리에 폴더가 있으면 쓰기 전에 멈추고, 쓰는 도중의 실패는 실패한 경로와 쓴 파일 수를 알림. 깨진 JSON, UTF-8이 아닌 파일, 이상한 값은 트레이스백 대신 안내와 종료 코드로 알리고, 프로젝트에서 온 글자는 제어 문자를 이스케이프해 출력
- `scripts/install_user.py` 추가: 진입 스킬을 도구별 사용자 스킬 폴더에(또는 `--project`로 프로젝트 범위에) 설치. 설치 기록으로 손댄 파일과 다른 곳에서 깐 폴더를 구분해 `--force` 없이는 덮어쓰지 않음. `--update`, `--status`, `--dry-run` 지원. 도구 설정 파일은 건드리지 않음
- `bootstrap_project.py --agents codex,claude,antigravity,gemini` 추가(기본 `codex`, 이전과 같은 결과): `AGENTS.md` 블록이 정본이고, `AGENTS.md`를 직접 읽지 않는 도구에는 `@AGENTS.md`를 불러오는 짧은 블록을 `CLAUDE.md`·`GEMINI.md`에 추가. 고른 값은 설치 기록에 남고 `--upgrade --agents <값>`으로 바꿈
- `00-game-production-router`를 경로표 하나로 재작성: 요청 유형 9행 × 규모 3열(`lite`, `standard`, `full`), 칸마다 읽을 단계·남길 산출물·관문. 요청마다 읽던 문서 7종을 상태 화면 하나와 단계 문서 하나로 줄이고, 하드 게이트는 규모와 무관하게 유지
- `gp.py status`가 설치 상태 뒤에 프로젝트 상태(단계, 계약, 기획서, 규모, `UNSET` 검증 명령)와 고른 도구, 안내 블록 상태를 표시
- 도구 대응 자료 `adapters/tools.json` 추가: 도구마다 다른 사실(안내 파일, 스킬 폴더, 헤드리스 명령 등)을 한곳에 두고 `docs/08_TOOL_ADAPTERS.md`를 생성
- 도구 대응표에 실측 행 추가(`실측:`으로 시작하는 세 행: 세션을 시작할 때 읽은 안내 파일, 진입 스킬의 동작, 헤드리스 실행). Codex 0.167.0, Claude Code 2.1.319(`claude -p` 세션 포함), Antigravity 1.5.22에서 2026-12-07에 확인했고, Gemini CLI는 미확인
- `scripts/generate.py` 추가: 생성물을 만들고 `--check`로 원본과 어긋났는지 검사
- 저장소 검증에 진입 스킬 검사와 도구 이름 검사 추가: 스킬 본문과 템플릿에 도구 이름이나 도구 전용 경로가 들어가면 실패(`CLAUDE.md`·`GEMINI.md` 블록 템플릿과 `external/UPSTREAMS.lock.json`에 등록된 저장소 이름은 예외)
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
