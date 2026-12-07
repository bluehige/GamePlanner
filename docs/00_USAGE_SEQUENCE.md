# 00. 게임 제작 사용 순서

## 시작: 상태 화면 → 경로표 → 단계 문서 하나

모든 요청은 같은 세 걸음으로 시작한다.

1. `python .game-planner/tools/gp.py status`로 상태 화면을 본다. 설치 상태 뒤에 현재 단계, 계약 상태, 기획서, `UNSET`으로 남은 검증 명령이 나온다. 진입 스킬 `game-planner`로 들어왔다면 스킬의 `scripts/status.py`가 같은 화면을 보여 주고, 프로젝트 폴더 밖에서 시작했어도 프로젝트를 찾아 준다.
2. 경로표에서 요청 유형 행과 규모 열(`lite`, `standard`, `full`)로 칸 하나를 고른다. 경로표는 진입 스킬과 `00` 라우터에 같은 것이 들어 있다. 규모는 이번 요청에서 말한 것, `config.json`의 `profile`(있을 때만), `standard` 순서로 정한다.
3. 칸이 가리키는 단계 문서 하나부터 읽는다. 계약, Work Order, 사건 기록 같은 다른 문서는 칸이나 단계 문서가 요구할 때만 연다.

아래 A~E는 `standard` 규모의 대표 순서다. 규모별 차이와 한 줄 버그 수정, 자산 일괄 제작, 밸런스 조정, 사고 대응 경로는 `00`의 경로표를 따른다.

## A. 새 게임 발굴

```text
00 status → 경로표
→ 01 Idea Portfolio
→ 02 Foundation Grill
→ 03 Project Builder
→ 04 Prototype Gate
→ 05 Game Design Spec
```

- 이미 게임 콘셉트가 확정됐다면 `01`은 생략한다.
- 기존 IP나 계약 프로젝트처럼 핵심 방향이 이미 고정돼도 `02`의 `AUDIT` 모드로 모순과 누락을 검사한다.
- 핵심 재미나 기술 실현 가능성이 불확실하면 `04`를 생략하지 않는다.

## A2. 기획서가 이미 있을 때

```text
bootstrap_project.py --plan <기획서>
→ 00 status → 경로표
→ 02 Foundation INTAKE
→ 03 Project Builder
→ 04 Prototype Gate          조건부
→ 05 Game Design Spec
→ 06 첫 수직 조각 Work Order
→ 이후 B. 기능 제작 반복
```

- `--plan`은 기획서를 `docs/foundation/source/`로 복사하고 `.game-planner/config.json`의 `state.source_plan`에 기록한다.
- `02`의 `INTAKE`는 기획서를 다시 묻지 않는다. 13개 계약 항목을 `stated`, `inferred`, `missing`, `conflict`로 대조하고 비어 있는 것만 질문한다.
- 계약 수준을 넘는 상세 내용은 `PLAN_INTAKE.md`의 이월 목록으로 `05`에 넘긴다.
- `04`는 가장 위험한 가정이 검증되지 않았을 때 수행한다. 생략하려면 사용자 결정과 사유를 `RISK_REGISTER.md`에 남긴다.
- `state.contract_status`가 `approved`가 되기 전에는 제품 코드를 시작하지 않는다.

요청 예시:

```text
docs/foundation/source/기획서.md를 인수해서 Game Contract를 만들어 줘. 기획서에 이미 있는 내용은 다시 묻지 마.
```

## B. 기능 제작 반복

```text
00 status → 경로표
→ 17 Memory PREFLIGHT
→ 06 Work Order
→ 07 Change Impact
→ 08/09/10/11 중 필요한 전문 스킬
→ 12 Implementation
→ 14 Data/Save Validation 조건부
→ 15 Verification
→ 17 Memory RECORD/HANDOFF
```

## C. 오류 수정

원인이 분명한 `low` 한 줄 수정은 이 순서 대신 경로표의 "한 줄 버그 수정" 칸을 따른다(Work Order 없이 고치고, 같은 재현 절차로 확인한 증거를 한 줄 남긴다).

```text
00 status → 경로표
→ 17 관련 사건·활성 규칙 조회
→ 06 버그 수정 Work Order
→ 13 Systematic Debugging
→ 07 수정 영향 분석
→ 12 최소 수정
→ 14 조건부 검증
→ 15 원증상·회귀 검증
→ 17 사건 종결·예방 규칙 승격
```

## D. 플레이테스트와 방향 수정

```text
16 Playtest Experiment
→ 관찰·지표 수집
→ 17 PLAYTEST 기록
→ 02/05 계약 변경 필요성 판정
→ 06 Work Order
→ 이후 제작 반복
```

## E. 출시

```text
15 기능별 최신 증거 확인
→ 16 출시 후보 플레이테스트
→ 18 성능·패키징·플랫폼 검증
→ 17 Release/Handoff 기록
```

## 단계 생략 규칙

단계를 생략할 때는 라우터의 경로 메모에 이유와 위험을 남긴다. `15`는 완료 선언 전 생략할 수 없고, 중요한 결정·사건이 있었던 세션에서 `17`을 생략할 수 없다.
