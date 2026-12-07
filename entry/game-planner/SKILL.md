---
name: game-planner
description: Start here for every game production request (a new game, turning a design document into an approved contract, adding a feature, fixing a bug, making assets, tuning balance, shipping a release, or handling an incident). Shows the GamePlanner status screen, picks one row and one scale from the route table, then reads only the stage document that cell names, under hard gates that no scale relaxes. 새 게임, 기획서를 계약으로 옮기기, 기능 추가, 버그 수정, 자산 제작, 밸런스, 배포, 사고 대응 같은 게임 제작 요청은 이 스킬로 시작한다.
---

# GamePlanner

게임 제작 요청을 바로 수행하지 않는다. **상태 화면**을 보고 **경로표의 칸 하나**를 고른 뒤 **그 칸의 단계 문서 하나**만 읽는다.

## 사용 시점

- 게임 제작 요청이 들어왔을 때, 작업을 재개하거나 넘겨받을 때. 게임과 무관한 요청에는 쓰지 않는다.

## 입력

- 사용자 원문 요청, `scripts/status.py`의 출력, 고른 칸의 단계 문서 `stages/NN.md` 하나

## 절차

1. **상태 화면**: 작업 폴더에서 `python <이 스킬 폴더>/scripts/status.py`를 실행한다. `python` 명령이 없을 때만 `python3`(Windows에서는 `py -3`)으로 바꾼다. 다른 명령을 이어 붙이거나 출력을 자르지 않고 이 명령 하나만 실행한다. 종료 코드는 출력의 마지막 줄(`Exit code: <숫자>`)에 나온다.
   - `0`: 상태가 나왔다. 설치본이 낡았다는 줄이 있으면 갱신을 권하고 사용자가 정한다. 설치 기록이 없거나 읽지 못했다는 줄, 기록의 경로나 링크를 건너뛰었다는 줄이 있으면 그대로 알리고, 화면의 프로젝트 상태로 2번을 계속한다.
   - `2`: 후보가 여럿이다. 어느 프로젝트인지 묻고 `--root <프로젝트>`로 다시 실행한다. 물을 수 없으면 후보를 보이고 멈춘다.
   - `3`: 프로젝트가 없다(위쪽과 아래 3단계까지 찾았다, `--depth`로 늘린다). 새 게임인지 묻거나 요청에서 판단해 `## 설치`부터 한다.
   - `4`: 상태 화면을 만들지 못했다(스킬 사본이 깨졌거나 예상하지 못한 오류). 화면의 오류를 알리고 스킬 갱신을 권한 뒤, 바로 아래 방법으로 설정 파일을 직접 읽어 계속한다.
   - 실행 자체가 안 되어 마지막 줄에 종료 코드가 없거나(파이썬이 없거나 실행이 막혔다) 위에 없는 종료 코드가 나왔다: 상태 화면을 보려고 다른 파이썬을 찾아 작업 폴더 밖을 뒤지지 않는다. `.game-planner/` 폴더가 있는 프로젝트를 작업 폴더, 그 위, 그 아래 순으로 찾아 `.game-planner/config.json`의 `state`·`profile`·`verification_commands`를 직접 읽고, 상태 화면을 실행하지 못했다고 알린 뒤 2번으로 간다.
2. **칸 고르기**: 경로표에서 요청 유형 행 하나와 규모 열 하나를 고른다.
3. **관문 확인**: 하드 게이트에 걸리면 그 관문을 푸는 행으로 먼저 간다.
4. **단계 문서 하나**: 칸의 첫 단계 번호를 단계 대응표에서 찾아 `stages/<번호>.md`만 읽는다. 다음 문서는 앞 단계의 완료 게이트를 통과한 뒤 읽는다. 템플릿은 프로젝트의 `.game-planner/templates/`, 없으면 이 폴더의 `templates/`에 있다. 경로표와 단계 문서의 `gp.py` 명령(`validate-work-order`, `wiki-lint`)은 `python <이 스킬 폴더>/scripts/gp.py <명령>`으로도 실행된다. 남에게 받은 프로젝트에서는 프로젝트 안의 사본 대신 이것을 쓴다.
5. **경로 알리기**: 고른 행과 규모를 경로표에 적힌 이름 그대로 적고(예: `한 줄 버그 수정 · standard`), 근거와 건너뛴 단계를 사용자에게 한두 줄로 알린다.

## 설치

GamePlanner 저장소가 필요하다. 이 폴더의 `install.json`에 적힌 `source_repo`를 쓰고, 없으면 `https://github.com/bluehige/GamePlanner`에서 받는다(받기 전에 알린다). 파일을 만들기 전에 사용자에게 알린다.

- 새로: `python <저장소>/scripts/bootstrap_project.py <프로젝트 폴더> --slug <id> --title "<제목>"`(쓰는 도구는 `--agents`, 값은 `--help`)
- 갱신: `python <저장소>/scripts/bootstrap_project.py <프로젝트 폴더> --upgrade`
- 이 스킬이 낡았으면: `python <저장소>/scripts/install_user.py --update`

<!-- generated:start (scripts/generate.py entry) -->
<!-- 이 표시 사이는 `python scripts/generate.py entry`가 `skills/00-*/SKILL.md`와 `skills/`에서 만든다. 직접 고치지 않는다. -->

## 경로표

칸은 `읽기 단계 문서; 남김 산출물; 관문` 순서다. 번호는 GamePlanner 단계 문서다: 00 경로 선택, 01 아이디어 후보, 02 기초 계약(`INTAKE` 포함), 03 프로젝트 전용 스킬, 04 프로토타입 판정, 05 상세 설계, 06 Work Order, 07 변경 영향, 08 UI/UX, 09 아트 방향, 10 자산 제작, 11 밸런스, 12 구현, 13 디버깅, 14 콘텐츠·저장 검증, 15 완료 검증, 16 플레이테스트, 17 기록(위키), 18 성능·출시, 90 스킬 점검. 번호 뒤 괄호는 그 단계를 넣는 조건이다(예: `04(가정 미검증)`은 검증하지 못한 가정이 남아 있을 때만 넣는다).

**규모 정하기**: 사용자가 이번 요청에서 말한 규모가 먼저다. 없으면 `.game-planner/config.json`의 `profile` 값(있을 때만), 둘 다 없으면 `standard`.

- `lite`: 혼자 짧게 만드는 작은 게임. 조건부 단계를 건너뛰고, 문서를 한 장으로 모으고, 승인을 한 번으로 줄인다.
- `standard`: 기본 경로.
- `full`: 여러 사람, 긴 기간, 출시 관리. 변경 영향(07), 플레이테스트(16), 출시 게이트(18)를 기본으로 넣는다.
- 어느 규모든 검증과 하드 게이트는 같다. 줄이는 것은 문서의 수와 형식이다.
- 칸의 `남김`이 단계 문서의 산출물 목록보다 짧으면 칸을 따른다(그 규모에서 남길 최소다). 단계 문서의 하드 게이트와 완료 게이트는 그대로 지킨다.

| 요청 유형 | `lite` | `standard` | `full` |
|---|---|---|---|
| 새 게임 | 읽기 01(콘셉트 미정)→02→03; 남김 기초 계약(빈 항목은 `missing`), 전용 스킬; 관문 계약 승인 1회, 04·05 생략 사유를 계약의 미결 목록에 | 읽기 01(콘셉트 미정)→02→03→04(가정 미검증)→05; 남김 `docs/foundation/` 기초 문서, 전용 스킬, Prototype Verdict, GDD; 관문 `contract_status: approved`, 04 생략은 사유를 `RISK_REGISTER.md`에 | standard + 04 필수, 16 계획; 관문 + 프로토타입 `keep` 판정 |
| 기획서 인수 | 읽기 02 `INTAKE`→03; 남김 `PLAN_INTAKE.md`, 계약, `state.source_plan`; 관문 빠진 칸만 묻고 승인 1회, 승인 전 제품 코드 금지 | 읽기 02 `INTAKE`→03→04(가정 미검증)→05→06; 남김 `PLAN_INTAKE.md`, 기초 계약, `state.source_plan`, GDD, 첫 수직 조각 Work Order; 관문 `intake_exit_gate`, 승인 전 제품 코드 금지 | standard + 04 필수, 16 계획; 관문 + 이월 목록이 05 추적표에 모두 연결 |
| 기능 추가 | 읽기 06→12→15; 남김 Work Order 한 장, 15 판정; 관문 중·고위험이면 07 추가 | 읽기 06→07(중·고위험)→08/09/10/11(해당 시)→12→14(데이터·저장)→15→17; 남김 Work Order, Impact Report, 검증 묶음, 위키 기록; 관문 `gp.py validate-work-order` 통과, 15 판정 | standard + 07 항상, 16(체감이 바뀔 때); 남김 + 회귀 계획; 관문 + 회귀 실행 |
| 한 줄 버그 수정 | standard와 같음 | 읽기 15; 남김 확인 증거 한 줄(`.game-wiki/log.md`: 증상, 고친 곳, 재현·테스트 결과); 관문 같은 재현 절차로 수정 전 실패·수정 후 성공, 관련 테스트 새로 실행. Work Order 없음 | standard와 같음. 출시 동결 중이면 Work Order(`low`) |
| 원인 모를 버그 | 읽기 06(중·고위험)→13→15; 남김 사건 기록 하나(재현·원인·수정·회귀), 15 판정; 관문 원인 확정 전 수정 금지 | 읽기 17 `PREFLIGHT`→06→13→07→12→15→17; 남김 Work Order, 사건 폴더, 검증 묶음, 사건 종결; 관문 수정 전 실패·수정 후 성공(E3) | standard + 14(저장), 18(성능); 남김 + 예방 규칙 승격 |
| 자산 일괄 제작 | 읽기 09(스타일 기준 없음)→10→15; 남김 `ASSET_CATALOG.md`, 대표 1~2장; 관문 대표 승인 후 나머지 생산, 엔진 반입 확인 | 읽기 09(스타일 기준 없음)→06→10→15; 남김 Work Order(수량·규격·재생성 한도), Asset Contract, 반입 증거; 관문 대표·수량 승인, 15 실제 화면 확인(E2) | standard + 07, 18 예산; 남김 + 용량·메모리 예산; 관문 + 예산 안 |
| 밸런스 조정 | 읽기 06(중·고위험)→11→15; 남김 바꾼 값·이유, 골든 시나리오 결과; 관문 변경 전·후 시나리오 실행 | 읽기 06→11→07→12→15; 남김 Work Order, Balance Model, Golden Scenarios; 관문 지배 전략 점검, 회귀 | standard + 16; 남김 + 플레이테스트 결정; 관문 + `keep/change` 판정 |
| 배포 | 읽기 15→18; 남김 `RELEASE_VERDICT.md` 한 장(성능·알려진 문제·되돌리기); 관문 최신 빌드의 15 증거, 외부 공개는 사용자 확인 | 읽기 15→16(출시 후보)→18→17; 남김 릴리스 폴더, 위키 Release 기록; 관문 최신 빌드의 15 증거, 18 판정, 외부 공개는 사용자 확인 | standard + 16 필수, 18 전체; 관문 + 설치·업데이트·저장 호환·롤백 실증(E5) |
| 사고 대응 | 읽기 17 `INCIDENT`→06(중·고위험)→13→15; 남김 사건 기록 하나, 수정 증거; 관문 피해 범위 확인 전 추가 변경 금지 | 읽기 17 `INCIDENT`→13→06→07→12→14(저장·데이터)→15→18(배포본)→17; 남김 사건 폴더, Work Order, 재배포 판정; 관문 원증상 해소, 되돌리기 경로 | standard + 예방 규칙 승격, 사후 handoff |

버그를 고쳐 달라는 요청은 **한 줄 버그 수정** 행에서 시작한다. 고치기 전에 조건을 확인한다: 원인이 분명하고, 파일 하나에서 몇 줄이며, 위험도 `low`다(저장, 전투 공식, 구조, 출시 빌드를 건드리지 않는다). 하나라도 어긋나면 **원인 모를 버그** 행으로 옮긴다.

표에 없는 요청은 규모와 무관하게 다음으로 간다.

- 아이디어만 탐색 → 01. 프로토타입 검증 → 04(`throwaway` 선언). 상세 설계(GDD) → 05.
- UI·화면 → 08 다음 기능 추가 행. 아트 방향 → 09. 콘텐츠·데이터·저장 변경 → 14 다음 기능 추가 행.
- 승인된 Work Order 구현 → 12→15. 완료 확인만 → 15.
- 플레이테스트 → 16→17. 작업 재개·인수인계 → 17 `PREFLIGHT`/`HANDOFF`. 스킬 점검 → 90.

## 하드 게이트

어느 규모(`lite`, `standard`, `full`)와 어느 가벼운 경로에서도 아래 관문은 약해지지 않는다. 단계 번호는 GamePlanner 단계 문서다.

- 기획서가 있다는 이유로 `02-game-foundation-director`를 건너뛰지 않는다. 기획서는 `02`의 `INTAKE`를 거쳐야 계약이 된다.
- 승인된 Game Contract 또는 명시적 `throwaway prototype` 선언 없이 제품 코드를 시작하지 않는다. 승인 여부는 `.game-planner/config.json`의 `state.contract_status`가 `approved`인지로 판정한다.
- Work Order(`06-game-work-order`) 없이 중·고위험(`medium`, `high`) 변경을 시작하지 않는다. `low` 변경을 Work Order 없이 할 때도 고친 뒤 확인한 증거(증상, 고친 곳, 실행한 재현·테스트와 결과)를 남긴다.
- `15-game-verification-gate` 없이 완료를 주장하지 않는다. 버그 수정은 같은 재현 절차로 수정 전 실패와 수정 후 성공을 보인다. 규모가 작아도 검증은 줄이지 않는다.
- 사용자 피드백, 실패, 범위 이탈, 중요한 결정이 생기면 `17-game-dev-memory`로 기록한다.
- 미커밋 변경이 있으면 관련성과 소유권을 확인하기 전에 덮어쓰거나 삭제하지 않는다.

## 단계 대응표

경로표와 단계 문서가 `NN-이름`으로 부르는 단계는 이 표에서 파일을 찾는다. 파일은 이 스킬 폴더 기준이다.

| 번호 | 이름 | 파일 |
|---|---|---|
| 00 | `00-game-production-router` | `stages/00.md` |
| 01 | `01-game-idea-portfolio-router` | `stages/01.md` |
| 02 | `02-game-foundation-director` | `stages/02.md` |
| 03 | `03-game-foundation-project-builder` | `stages/03.md` |
| 04 | `04-game-prototype-gate` | `stages/04.md` |
| 05 | `05-game-design-spec` | `stages/05.md` |
| 06 | `06-game-work-order` | `stages/06.md` |
| 07 | `07-game-change-impact-auditor` | `stages/07.md` |
| 08 | `08-game-ui-ux-bridge` | `stages/08.md` |
| 09 | `09-game-art-director` | `stages/09.md` |
| 10 | `10-game-asset-producer` | `stages/10.md` |
| 11 | `11-gameplay-balance-lab` | `stages/11.md` |
| 12 | `12-game-implementation-director` | `stages/12.md` |
| 13 | `13-systematic-game-debugging` | `stages/13.md` |
| 14 | `14-content-save-validator` | `stages/14.md` |
| 15 | `15-game-verification-gate` | `stages/15.md` |
| 16 | `16-playtest-experiment-director` | `stages/16.md` |
| 17 | `17-game-dev-memory` | `stages/17.md` |
| 18 | `18-performance-release-gate` | `stages/18.md` |
| 90 | `90-skill-quality-auditor` | `stages/90.md` |
<!-- generated:end -->

## 산출물

파일을 따로 만들지 않는다. 기록은 칸의 산출물이 맡고, 이 스킬은 응답에 경로 메모(행, 규모와 그 근거, 읽을 단계, 건너뛴 단계, 걸린 관문)만 남긴다.

## 완료 게이트

- 상태 화면을 이번 요청에서 새로 읽었다(후보가 여럿이면 사용자가 고른 프로젝트로).
- 행 하나와 규모 하나를 골랐고 규모의 근거(요청, 설정, 기본값)를 밝혔다.
- 걸린 하드 게이트가 없거나, 그 관문을 푸는 경로로 바꿨다.
- 다음에 읽을 단계 문서 하나와 첫 산출물이 정해졌다. `15`를 생략하지 않았다.
