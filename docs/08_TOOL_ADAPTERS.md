# 08. 도구 대응표

> 이 파일은 `adapters/tools.json`에서 만든다. 직접 고치지 않는다.
> 사실을 고칠 때는 `adapters/tools.json`을 고친 뒤 `python scripts/generate.py tool-adapters`로 다시 만든다.
> 만든 결과와 이 파일이 같은지는 `python scripts/generate.py all --check`로 확인한다.

도구마다 다른 사실(안내 파일, 스킬 폴더, 헤드리스 실행 등)을 한곳에 모은 표다.
모르는 칸은 "미확인"으로 둔다. 칸마다의 확인 날짜, 버전, 출처는 아래 "확인 기록"에 있다.
출처가 "실측"인 칸은 적힌 버전을 실제로 돌려 본 결과다. 문서와 실측이 다르면 실측을 따른다.

## 대응표

| 사실 | Codex | Claude Code | Antigravity | Gemini CLI |
|---|---|---|---|---|
| 안내 파일(프로젝트) | 저장소 루트에서 작업 폴더까지 폴더마다 `AGENTS.md` 하나(`AGENTS.override.md`가 있으면 그것)를 이어 붙인다. 가까운 파일이 뒤에 와서 우선하고, 합산 한도는 기본 32 KiB(`project_doc_max_bytes`)다. | 작업 폴더와 모든 상위 폴더의 `CLAUDE.md`와 `CLAUDE.local.md`를 루트에서 작업 폴더 순으로 이어 붙인다. 하위 폴더 것은 필요할 때 읽는다. 크기는 권장 200줄 이내. | 작업 폴더에서 저장소 루트까지의 `AGENTS.md`, `GEMINI.md`, `.agents/rules/*.md`(옛 `.agent/rules`도). `.agents/AGENTS.md`도 지원한다. | 작업 폴더와 그 위 폴더의 `GEMINI.md`, 그리고 도구가 접근한 하위 폴더의 `GEMINI.md`(필요할 때)를 이어 붙인다. `@파일`로 다른 파일을 불러올 수 있다. 파일 이름은 `context.fileName`(문자열 또는 배열)으로 바꾼다. |
| 안내 파일(전역) | `~/.codex`의 `AGENTS.md`(`AGENTS.override.md` 우선) | `~/.claude/CLAUDE.md` | `~/.gemini/GEMINI.md`, `~/.gemini/AGENTS.md`, `~/.gemini/config/AGENTS.md`, `~/.gemini/config/GEMINI.md`, `~/.gemini/config/rules/*.md`. 둘 다 있을 때의 병합 순서는 미확인. | `~/.gemini/GEMINI.md` |
| `AGENTS.md`를 스스로 읽는지 | 예. `CLAUDE.md`는 읽지 않고, 다른 이름은 `project_doc_fallback_filenames`에 적어야 읽는다. | 작업 폴더나 그 위에 `CLAUDE.md`가 하나도 없을 때만 읽는다(2.1.277부터). `CLAUDE.md`가 있으면 그 안에 `@AGENTS.md` 불러오기를 둔다(중복 로드되지 않는다, 불러오기는 최대 4단계). | 예. 작업 폴더에서 저장소 루트까지의 `AGENTS.md`를 읽는다. | 기본은 아니다. `context.fileName`에 더하거나 `GEMINI.md`에서 `@AGENTS.md`로 불러오면 읽는다. |
| 스킬 폴더(프로젝트) | 작업 폴더에서 저장소 루트까지 모든 폴더의 `.agents/skills`. 심볼릭 링크 폴더를 따라간다. | 시작 폴더에서 저장소 루트까지의 `.claude/skills`, 하위 폴더의 `.claude/skills`, `--add-dir` 폴더의 `.claude/skills`. `.agents/skills`는 문서에 없다. | 작업 폴더에서 저장소 루트까지의 `.agents/skills/<폴더>/SKILL.md`(옛 `.agent/skills`도). | `.gemini/skills`와 별칭 `.agents/skills`. 같은 단계에서는 `.agents/skills`가 우선한다. |
| 스킬 폴더(사용자) | `~/.agents/skills`(관리자용은 `/etc/codex/skills`). 옛 이름 `~/.codex/skills`는 문서 본문에 없고 메인테이너가 legacy라고 밝혔다. | `~/.claude/skills` | `~/.gemini/config/skills`. IDE는 옛 `~/.gemini/antigravity/skills`도, CLI는 `~/.gemini/antigravity-cli/skills`와 `~/.gemini/skills`도 읽는다(App은 읽지 않는다). | `~/.gemini/skills`와 `~/.agents/skills` |
| 상위 폴더에서 시작한 세션에서 보이는지 | 보이지 않는다. 안내 파일은 저장소 루트에서 작업 폴더까지만, 스킬은 작업 폴더에서 저장소 루트까지만 찾으므로 작업 폴더 아래의 프로젝트는 읽지 않는다. | 보인다(늦게). 하위 폴더의 `CLAUDE.md`와 `.claude/skills`는 시작할 때가 아니라 그 폴더의 파일을 처음 읽거나 고칠 때 로드한다(스킬은 2.1.257부터, `/add-dir`로 앞당길 수 있다). | 문서대로라면 보이지 않는다. 안내 파일과 스킬을 작업 폴더에서 저장소 루트 쪽으로만 찾는다. | 안내 파일은 보인다(하위 폴더의 `GEMINI.md`는 도구가 그 폴더에 접근할 때 로드). 스킬은 미확인. |
| 헤드리스 실행(작업 폴더, 권한) | `codex exec -C <폴더>`. 권한은 `-s read-only\|workspace-write\|danger-full-access`(기본 read-only). 프롬프트는 인자로 주고, 생략하거나 `-`이면 stdin에서 읽는다. Git 저장소 밖에서는 `--skip-git-repo-check`가 필요하다. `--json`(JSONL), `-o <파일>`(마지막 메시지), `-m <모델>`. | `claude -p`. 작업 폴더 옵션이 없어 프로세스의 작업 폴더를 쓰고, 폴더는 `--add-dir`로 더한다. 권한은 `--permission-mode`와 `--allowedTools`로 정하며, 2.1.302부터는 지정하지 않으면 수동 승인 모드로 시작해 승인이 필요한 호출은 거부된다. `--bare`는 `CLAUDE.md`와 스킬을 읽지 않으므로 쓰지 않는다. | `agy -p`. 출력은 `--output-format text\|json\|stream-json`, 권한은 `--mode accept-edits\|auto\|plan`과 `--dangerously-skip-permissions`, `--sandbox`(기본 꺼짐). 1.5.7부터 `-p`는 가능하면 auto 모드다. 작업 폴더 옵션은 문서에 없고 도움말(1.5.17)에 `--add-dir`이 있다. 승인할 수 없는 동작은 거절하고도 종료 코드 0으로 끝난다. | `gemini -p`(stdin 파이프도 된다). 권한은 `--approval-mode default\|auto_edit\|yolo\|plan`, 출력은 `--output-format text\|json\|stream-json`. 종료 코드는 0, 1, 42, 53. 작업 폴더 옵션은 문서에서 찾지 못했다. |
| 쓰기 허용 범위를 넓히는 법 | `-s workspace-write`(작업 폴더 쓰기) 또는 `-s danger-full-access`. 폐지된 `--full-auto` 대신 `--sandbox workspace-write`와 `--approve-for-me`를 쓴다. | `--add-dir <폴더>`로 접근할 폴더를 더하고, `--permission-mode` 또는 `--allowedTools`로 허용할 동작을 정한다. | 도움말에 `--add-dir`, `--mode accept-edits\|auto`, `--dangerously-skip-permissions`가 있다. `--add-dir`의 공식 설명과 쓰기가 그 폴더 안에 묶이는지는 미확인. | `--include-directories`로 폴더를 더하고, `--approval-mode auto_edit` 또는 `yolo`로 승인 없이 쓰게 한다. |
| 긴 작업을 기다리는 법 | 미확인 | 미확인 | `-p` 실행에 `--print-timeout` 옵션이 있다. 그 밖의 기다리는 법은 미확인. | 미확인 |
| 하위 에이전트에 맡기는 법 | 멀티 에이전트 기능(`multi_agent`, stable)이 있다. 맡기는 구체적인 방법은 미확인. | 서브에이전트(`.claude/agents`, `--agents`). Claude Code 전용 기능이다. | 미확인 | 미확인 |
| 실측: 세션을 시작할 때 읽은 안내 파일 | 프로젝트 폴더에서 시작한 세션은 그 폴더의 `AGENTS.md`를 처음부터 안다(명령을 실행하지 않고 내용에 답했다). 상위 폴더에서 시작한 세션은 하위 프로젝트의 `AGENTS.md`를 모른다. | 프로젝트 폴더에서 시작한 세션은 `CLAUDE.md`와, 그 안의 `@AGENTS.md`가 불러온 `AGENTS.md`를 처음부터 안다(도구를 쓰지 않고 `AGENTS.md`의 내용에 답했다). `CLAUDE.md`에서 `@AGENTS.md` 줄을 빼면 `AGENTS.md`를 모르고, `CLAUDE.md`를 지우면 `AGENTS.md`를 직접 읽는다. 상위 폴더에서 시작한 세션은 하위 프로젝트의 안내 파일을 처음에는 모른다. 하위 프로젝트의 파일을 읽은 뒤에는 안내 파일을 읽는 도구 호출 없이도 `AGENTS.md`의 지시를 따랐다. | 프로젝트 폴더에서 시작한 세션은 `AGENTS.md`와 `GEMINI.md`를 둘 다 읽는다. `GEMINI.md` 안의 `@AGENTS.md`는 펼치지 않는다(`GEMINI.md`를 지워도 입력이 약 300토큰만 줄었다). 상위 폴더에서 시작한 세션은 하위 프로젝트의 안내 파일을 읽지 않는다. | 미확인. 설치하지 않은 환경이라 재지 못했다. |
| 실측: 진입 스킬 `game-planner`의 동작 | 사용자 스킬 폴더의 `game-planner`가 스킬 목록에 한 번 나온다(옛 폴더 `~/.codex/skills`의 스킬도 목록에 나온다). "이 게임 버그 고쳐 줘" 요청에 프로젝트 폴더·상위 폴더 세션 모두 `SKILL.md`를 읽고 상태 화면부터 실행했고, 경로표의 `한 줄 버그 수정` × `standard` 칸을 골라 단계 문서 `15` 하나만 읽었다. 프로젝트 폴더 세션은 `AGENTS.md` 블록대로 프로젝트의 `gp.py status`를 먼저 실행했다. 시험한 Windows PC에서는 기본 파이썬이 샌드박스에서 실행되지 않아(헤드리스 행 참고) 상태 화면이 뜨지 않았고, 두 세션 모두 스킬의 절차대로 `.game-planner/config.json`을 직접 읽고 그 사실을 알린 뒤 같은 칸으로 갔다. 다른 위치의 파이썬으로는 상태 화면이 종료 코드 0으로 떴다. | 스킬 목록(CLI 초기화 이벤트)에 GamePlanner 스킬은 프로젝트 폴더·상위 폴더 세션 모두 `game-planner` 하나만 나온다. `claude -p`에 "이 게임 버그 고쳐 줘"를 다섯 번 줬을 때(프로젝트 폴더 넷, 상위 폴더 하나, 권한을 달리함) 모두 `Skill` 도구로 `game-planner`를 먼저 부르고 이어서 스킬의 상태 화면을 실행하려 했다. 권한 옵션이 없는 실행에서는 그 명령이 거부되어 스킬의 절차대로 `.game-planner/config.json`을 읽었고, 규칙을 준 네 번은 상태 화면이 떴다. 고칠 권한까지 준 세 번(상위 폴더 포함)은 단계 문서 `15` 하나만 읽고 한 줄을 고쳤고, 세션 밖에서 돌린 테스트가 통과했다. 네 번은 `한 줄 버그 수정` × `standard` 칸을 답에 적었고 한 번은 칸 이름 없이 경로만 설명했다. 수정 권한이 없던 두 번 중 한 번은 단계 문서를 읽지 않고 수정을 시도했다(거부됨). 상위 폴더에서는 상태 화면이 아래쪽 프로젝트를 찾았다. 프로젝트의 `gp.py status`는 실행하지 않았다. 스킬의 상태 화면 단계를 고친 뒤(헤드리스 행 참고) 고칠 권한까지 준 규칙으로 일곱 번 더 줬을 때(프로젝트 폴더 넷, 상위 폴더 셋)도 모두 `Skill` 호출이 먼저였고, 단계 문서는 `15`만 읽고(한 번은 앞 80줄만) 같은 한 줄을 고쳤으며, 일곱 번 모두 칸 이름을 답에 적었고 세션 밖 테스트가 통과했다. 그 가운데 한 번은 프로젝트의 `gp.py status`를 먼저 실행했다. 데스크톱 앱의 하위 에이전트에 두 폴더를 각각 작업 폴더로 주고 맡겼을 때도 스킬 호출 → 상태 화면 → 같은 칸 → 단계 문서 `15` 순이었다. | `~/.gemini/config/skills/game-planner`가 `skills.json`에 등록하지 않아도 `/skills` 목록에 한 번 나온다. "이 게임 버그 고쳐 줘" 요청에 프로젝트 폴더·상위 폴더 세션 모두 `SKILL.md` → 상태 화면 → `한 줄 버그 수정` × `standard` 칸 → 단계 문서 `15` 하나 순이었다. 상위 폴더에서는 상태 화면이 아래쪽 프로젝트를 찾았다(종료 코드 0). 프로젝트 폴더 세션은 `AGENTS.md` 블록대로 프로젝트의 `gp.py status`를 먼저 실행하고 스킬의 상태 화면도 실행했다(둘 다 종료 코드 0). 고른 칸은 마지막 답에만 적었다. | 미확인. 설치하지 않은 환경이라 재지 못했다. |
| 실측: 헤드리스 실행 | `codex exec -C <폴더> --skip-git-repo-check -s <권한> --json "<요청>" < /dev/null`. stdin을 닫지 않으면 추가 입력을 기다린다. 조사와 상태 화면은 `-s read-only`로 되고(고칠 내용은 제안만 한다), 파일을 고치려면 `-s workspace-write`가 필요하다. 시험한 Windows PC에서는 사용자 폴더에 설치된 기본 파이썬이 샌드박스 안에서 액세스 거부로 실행되지 않았다(원인 미확인). 다른 위치에 설치된 파이썬은 실행됐다. | `claude -p --output-format stream-json --verbose --allowedTools <규칙들> < 요청.txt`를 프로젝트 폴더나 그 상위 폴더에서 실행한다. 프롬프트를 `--allowedTools` 뒤에 두면 도구 이름으로 읽히므로 옵션 앞에 두거나 stdin으로 준다. 권한 옵션이 없으면 스킬 호출과 작업 폴더 안의 읽기만 되고, 상태 화면 실행, 스킬 폴더의 단계 문서 읽기, 테스트 실행, 파일 수정은 거부됐다. 상태 화면과 단계 문서에는 `"Bash(python *status.py*)"`와 `"Read(~/.claude/skills/game-planner/**)"`가, 고치고 검증하는 데는 `Edit`와 검증 명령마다의 규칙(시험에서는 `"Bash(python -m unittest *)"` 등)이 더 필요했다. Windows에서는 모델이 `Bash`와 `PowerShell` 도구를 번갈아 써서 명령 규칙을 두 도구 이름으로 줬다. 스킬이 상태 화면의 종료 코드를 보라고만 했을 때는 명령 뒤에 종료 코드 출력을 이어 붙인 호출(`…; echo "EXIT=$?"`)이 매번 거부된 뒤에야 단독 명령이 통과했다. 상태 화면이 마지막 줄에 종료 코드를 적고(`Exit code: 0`) 스킬이 `python`으로 그 명령 하나만 실행하라고 한 뒤에는, 다시 돌린 네 번(프로젝트 폴더 둘, 상위 폴더 둘) 모두 첫 호출이 단독 명령이었고 바로 통과했다(`PowerShell` 도구). 그 문장을 다듬기 전의 세 번에서는 종료 코드 출력을 이어 붙이지는 않았지만, 한 번은 `py -3`으로 실행하려다 규칙에 없어 거부되어 상태 화면 없이 스킬의 대체 절차로 갔고, 한 번은 다른 명령과 묶은 호출이 한 차례 거부됐다. 상위 폴더 세션은 프로젝트 폴더로 옮겨 가며 실행하는 명령이 여러 번 거부된 뒤 끝까지 갔다. 시험한 모델은 `claude-opus-5-5`다. | `agy -p "<요청>" --output-format stream-json --sandbox`. 기본 모드와 `--sandbox`만으로 명령 실행과 파일 수정이 승인 거부 없이 됐다. 시험한 실행은 모두 종료 코드 0으로 끝났으므로 성공 여부는 이벤트로 판단한다. `agy -p "/skills"`는 모델을 부르지 않고 스킬 목록을 출력한다. `skills.json`에서 `~/`로 시작하는 경로는 무시된다(절대 경로만 받는다). | 미확인. 설치하지 않은 환경이라 재지 못했다. |

## 공통 규칙

- 도구 순서: `codex`, `claude`, `antigravity`, `gemini`. 사용자 범위의 스킬 폴더를 찾을 때 이 순서를 쓴다.
- 도구 전용 경로: `.claude/`, `.codex/`, `.gemini/`, `.agent/`
- 여러 도구가 함께 쓰는 이름(허용): `AGENTS.md`, `.agents/`

| 도구 ID | 이름 | 도구 이름으로 찾는 낱말 | 프로젝트에 만드는 안내 블록 |
|---|---|---|---|
| `codex` | Codex | `Codex` | 없음 |
| `claude` | Claude Code | `Claude Code`, `Claude` | `CLAUDE.md` (템플릿 `CLAUDE_BLOCK.template.md`) |
| `antigravity` | Antigravity | `Antigravity`, `agy` | 없음 |
| `gemini` | Gemini CLI | `Gemini CLI`, `Gemini` | `GEMINI.md` (템플릿 `GEMINI_BLOCK.template.md`) |

## 확인 기록

### Codex (`codex`)

| 사실 | 확인 날짜 | 버전 | 출처 |
|---|---|---|---|
| 안내 파일(프로젝트) | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> |
| 안내 파일(전역) | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> |
| `AGENTS.md`를 스스로 읽는지 | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> |
| 스킬 폴더(프로젝트) | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/build-skills> |
| 스킬 폴더(사용자) | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/build-skills> |
| 상위 폴더에서 시작한 세션에서 보이는지 | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> |
| 헤드리스 실행(작업 폴더, 권한) | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/non-interactive-mode> |
| 쓰기 허용 범위를 넓히는 법 | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/non-interactive-mode> |
| 긴 작업을 기다리는 법 | 2026-11-30 | 문서 | <https://learn.chatgpt.com/docs/non-interactive-mode> |
| 하위 에이전트에 맡기는 법 | 2026-11-30 | 0.167.0 | 실측 |
| 실측: 세션을 시작할 때 읽은 안내 파일 | 2026-12-07 | 0.167.0 | 실측 |
| 실측: 진입 스킬 `game-planner`의 동작 | 2026-12-07 | 0.167.0 | 실측 |
| 실측: 헤드리스 실행 | 2026-12-07 | 0.167.0 | 실측 |

### Claude Code (`claude`)

| 사실 | 확인 날짜 | 버전 | 출처 |
|---|---|---|---|
| 안내 파일(프로젝트) | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/memory> |
| 안내 파일(전역) | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/memory> |
| `AGENTS.md`를 스스로 읽는지 | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/memory> |
| 스킬 폴더(프로젝트) | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/skills> |
| 스킬 폴더(사용자) | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/skills> |
| 상위 폴더에서 시작한 세션에서 보이는지 | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/skills> |
| 헤드리스 실행(작업 폴더, 권한) | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/headless> |
| 쓰기 허용 범위를 넓히는 법 | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/headless> |
| 긴 작업을 기다리는 법 | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/headless> |
| 하위 에이전트에 맡기는 법 | 2026-11-30 | 문서 | <https://code.claude.com/docs/en/plugins> |
| 실측: 세션을 시작할 때 읽은 안내 파일 | 2026-12-07 | 2.1.319 | 실측 |
| 실측: 진입 스킬 `game-planner`의 동작 | 2026-12-07 | 2.1.319 | 실측 |
| 실측: 헤드리스 실행 | 2026-12-07 | 2.1.319 | 실측 |

### Antigravity (`antigravity`)

| 사실 | 확인 날짜 | 버전 | 출처 |
|---|---|---|---|
| 안내 파일(프로젝트) | 2026-11-30 | 문서 | <https://antigravity.google/docs/rules> |
| 안내 파일(전역) | 2026-11-30 | 문서 | <https://antigravity.google/docs/rules> |
| `AGENTS.md`를 스스로 읽는지 | 2026-11-30 | 문서 | <https://antigravity.google/docs/rules> |
| 스킬 폴더(프로젝트) | 2026-11-30 | 문서 | <https://antigravity.google/docs/skills> |
| 스킬 폴더(사용자) | 2026-11-30 | 문서 | <https://antigravity.google/docs/skills> |
| 상위 폴더에서 시작한 세션에서 보이는지 | 2026-11-30 | 문서 | <https://antigravity.google/docs/rules> |
| 헤드리스 실행(작업 폴더, 권한) | 2026-11-30 | 문서 | <https://antigravity.google/docs/cli/headless> |
| 쓰기 허용 범위를 넓히는 법 | 2026-11-30 | 1.5.17 | 실측 |
| 긴 작업을 기다리는 법 | 2026-11-30 | 문서 | <https://antigravity.google/docs/cli/headless> |
| 하위 에이전트에 맡기는 법 | 2026-11-30 | 1.5.17 | 실측 |
| 실측: 세션을 시작할 때 읽은 안내 파일 | 2026-12-07 | 1.5.22 | 실측 |
| 실측: 진입 스킬 `game-planner`의 동작 | 2026-12-07 | 1.5.22 | 실측 |
| 실측: 헤드리스 실행 | 2026-12-07 | 1.5.22 | 실측 |

### Gemini CLI (`gemini`)

| 사실 | 확인 날짜 | 버전 | 출처 |
|---|---|---|---|
| 안내 파일(프로젝트) | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/gemini-md/> |
| 안내 파일(전역) | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/gemini-md/> |
| `AGENTS.md`를 스스로 읽는지 | 2026-11-30 | 문서 | <https://geminicli.com/docs/reference/configuration/> |
| 스킬 폴더(프로젝트) | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/skills/> |
| 스킬 폴더(사용자) | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/skills/> |
| 상위 폴더에서 시작한 세션에서 보이는지 | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/gemini-md/> |
| 헤드리스 실행(작업 폴더, 권한) | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/cli-reference/> |
| 쓰기 허용 범위를 넓히는 법 | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/cli-reference/> |
| 긴 작업을 기다리는 법 | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/headless/> |
| 하위 에이전트에 맡기는 법 | 2026-11-30 | 문서 | <https://geminicli.com/docs/cli/cli-reference/> |
| 실측: 세션을 시작할 때 읽은 안내 파일 | 2026-12-07 | 미설치 | 없음 |
| 실측: 진입 스킬 `game-planner`의 동작 | 2026-12-07 | 미설치 | 없음 |
| 실측: 헤드리스 실행 | 2026-12-07 | 미설치 | 없음 |
