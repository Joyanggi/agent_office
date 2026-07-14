# Agent Office

> Claude Code와 Codex를 실제 직원처럼 배치하고, Discord와 픽셀 오피스에서 같은 업무 상태를 관찰하는 범용 멀티 에이전트 오케스트레이션 시스템

`Python 3.9+` · `FastAPI` · `WebSocket` · `SQLite` · `Claude Code` · `Codex` · `Discord`

![Agent Office 전체 화면](docs/images/agent-office-overview.jpg)

Agent Office는 단순한 AI 채팅 UI가 아닙니다. 요청 접수, 계획, 승인, 격리 구현,
검증, 리뷰, 보고를 서로 다른 역할이 이어받고, 웹과 Discord가 동일한 이벤트와
상태를 공유합니다. 화면에 보이는 직원은 장식용 캐릭터가 아니라 실제 세션과
1:1로 대응합니다.

특정 프로젝트에 종속되지 않도록 만들었기 때문에 TrustBite를 비롯한 Git
저장소를 실행 중 등록해 사용할 수 있습니다. 프로젝트 경로와 명령은 코어 코드가
아니라 로컬 레지스트리에 저장됩니다.

## 한눈에 보기

| 항목 | 구현 |
|---|---|
| 실제 에이전트 | 상주 5명 + 호출형 7명 |
| 모델 실행 | Claude Code Pro와 ChatGPT Plus 로그인 세션 |
| 모델 라우팅 | 직원별 Claude/Codex 모델 선택 및 영구 저장 |
| 외부 채널 | 직원별 Discord 봇 12개 |
| 실행 격리 | 업무별 Git worktree |
| 안전 장치 | 쓰기 전 승인, 명령 allowlist, 자동 push/배포 금지 |
| 상태 동기화 | SQLite 이벤트 로그 + WebSocket |
| 지식 저장소 | Notion Tasks + Obsidian Vault |
| 운영 방식 | FastAPI가 호스팅하는 범용 웹 앱 |
| 검증 | 자동 테스트 20개 |

## 왜 만들었나

공개된 멀티 에이전트 픽셀 오피스 시연은 재미있었지만, 화면만 비슷하게 만드는
것으로는 부족했습니다.

- 캐릭터 수와 실제 모델 프로세스 수가 다르면 상태 화면을 신뢰할 수 없습니다.
- 한 Discord 봇이 모든 직원의 말을 대신하면 역할별 정체성과 대화 맥락이 섞입니다.
- 계속 모델을 호출해 혼잣말을 만들면 구독 사용량이 불필요하게 소모됩니다.
- 프로젝트 폴더에서 바로 코드를 수정하면 실험적인 에이전트에게 너무 큰 권한을
  주게 됩니다.
- macOS 네이티브 앱에 묶이면 더 강한 Windows PC로 이전하기 어렵습니다.

그래서 원본의 내부 구현을 추측해 복제하기보다, 관찰 가능한 동작을 요구사항으로
재정의했습니다. 화면, Discord, 세션, 작업 큐, 승인 상태가 같은 사실을 말하도록
하되 모델과 운영 환경은 사용자의 현실적인 구독과 장비에 맞췄습니다.

구체적인 의사결정 과정은 [프로젝트 히스토리](docs/PROJECT_HISTORY.md)에 정리했습니다.

## 직원 구성

### 상주 직원

| 직원 | 책임 | 기본 모델 |
|---|---|---|
| Master Staff | 요청 접수, 승인 조율, 최종 보고 | Claude Sonnet |
| Finance Manager | 비용, 시장 조사, 사용량 감시 | Claude Haiku |
| PM | 우선순위, 일정, 프로젝트 배정 | Claude Sonnet |
| Sys Engineer | 세션, 스케줄러, worktree, 장애 대응 | Claude Haiku |
| Agentic Network | Discord, 조사, 반복 업무 디스패치 | Claude Haiku |

### 호출형 직원

| 직원 | 책임 | 기본 모델 |
|---|---|---|
| SubPM 1~4 | 프로젝트 분석, 계획, 결과 리뷰 | Claude Sonnet |
| Codex Worker 1~2 | 승인된 범위의 병렬 구현 | Codex 계정 기본값 |
| Dispatch Bot | 조사, 전달, 반복 업무 | Claude Haiku |

Local QA와 SQLite Archive는 모델 직원이 아니라 로컬 인프라입니다. 화면에 없는
가상의 직원을 만들지 않고, 12명의 캐릭터·세션·Discord 정체성을 동일한
`agent_id`로 연결했습니다.

## 업무 흐름

```mermaid
flowchart LR
    U["사용자<br/>Web 또는 Discord"] --> C["Master Staff<br/>요청 접수"]
    C --> P["PM<br/>우선순위와 배정"]
    P --> S["SubPM<br/>분석과 계획"]
    S --> A{"쓰기 승인"}
    A -- 거절 --> R["범위 수정 또는 종료"]
    A -- 승인 --> W["Sys Engineer<br/>격리 worktree"]
    W --> X["Codex Worker<br/>구현"]
    X --> Q["Local QA<br/>등록 명령 검증"]
    Q --> V["SubPM<br/>diff 리뷰"]
    V --> D["Archive + Master Staff<br/>기록과 보고"]
```

1. Master Staff가 요청을 접수합니다.
2. PM이 빈 SubPM을 프로젝트에 배정합니다.
3. SubPM은 저장소와 Notion/Obsidian 문맥을 읽고 계획을 만듭니다.
4. 쓰기 작업은 웹 또는 Discord에서 승인을 기다립니다.
5. 승인 후 Sys Engineer가 별도 Git worktree를 만듭니다.
6. Codex Worker가 승인된 범위만 구현합니다.
7. Local QA가 프로젝트에 등록된 검증 명령을 실행합니다.
8. 같은 SubPM이 diff를 리뷰하고 Master Staff가 결과를 보고합니다.

정기 업무는 시작 10분 전에 SubPM을 미리 배정할 수 있습니다. 기본 설정은 모델
작업 3개, 전체 업무 3개까지 병렬 실행하며 필요하면 설정만 낮출 수 있습니다.

## 직원별 모델 라우터

![직원별 모델 설정](docs/images/model-router.jpg)

왼쪽 `⚙ 모델 설정`에서 직원마다 모델을 바꿀 수 있습니다.

- Claude: 계정 기본값, Haiku, Sonnet, Opus
- Codex: 로컬 `models_cache.json`에서 현재 선택 가능한 모델을 동적으로 로드
- 상주 Claude 직원: 대기 세션을 안전하게 재시작하고 다음 대화부터 적용
- 호출형 직원: 다음 업무부터 적용
- 실행 중인 직원: 작업이 끝날 때까지 모델 변경 차단
- 저장 위치: `config/agents.json`

모델 선택과 상태 애니메이션만으로는 모델을 호출하지 않습니다. 계획, 구현, 리뷰,
직접 메시지처럼 답변이 필요한 업무에서만 구독 사용량을 사용합니다.

## Discord: 직원마다 자기 목소리로

각 직원은 별도의 Discord 애플리케이션과 봇 정체성을 사용합니다.

- Master Staff는 지정 채널의 일반 업무를 접수합니다.
- 다른 직원은 멘션 또는 DM을 받았을 때 자기 세션으로 답합니다.
- 타이핑, 온라인 상태, 메시지 발화도 해당 직원 봇이 직접 담당합니다.
- 쉬는 호출형 직원은 오프라인, 배정된 직원은 온라인으로 표시됩니다.
- 전용 토큰이 없는 직원의 말을 Master Staff가 몰래 대신하지 않습니다.

지원 명령:

- `/office_task project request`
- `/office_status`
- `/office_approve approval_id`

Discord와 웹은 같은 SQLite 이벤트, 승인 대기열, 에이전트 상태를 사용합니다.

## 아키텍처

```mermaid
flowchart TB
    subgraph Clients["사용자 인터페이스"]
        WEB["Pixel Office Web UI"]
        DISCORD["12 Discord Bots"]
    end

    API["FastAPI + WebSocket"]
    ORCH["Orchestrator"]
    EVENTS["Event Broker"]
    DB[("SQLite")]
    RUNTIME["Session Registry<br/>5 resident + 7 on-demand"]
    CLAUDE["Claude Code CLI"]
    CODEX["Codex CLI"]
    WORKTREE["Git Worktree Manager"]
    KNOWLEDGE["Notion + Obsidian"]

    WEB <--> API
    DISCORD <--> API
    API --> ORCH
    ORCH <--> EVENTS
    EVENTS <--> DB
    EVENTS --> WEB
    EVENTS --> DISCORD
    ORCH --> RUNTIME
    RUNTIME --> CLAUDE
    RUNTIME --> CODEX
    ORCH --> WORKTREE
    ORCH --> KNOWLEDGE
```

세부 설계, 상태 전이, 안전 불변식은
[아키텍처 문서](docs/ARCHITECTURE.md)에서 확인할 수 있습니다.

## 빠른 시작

### 1. 설치

```bash
git clone https://github.com/Joyanggi/agent-office.git
cd agent-office
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
cp .env.example .env
```

Windows에서는 가상환경 실행 경로만 `.venv\Scripts\python.exe`로 바뀝니다.

### 2. 안전한 mock 모드

기본 설정은 모델과 프로젝트 파일을 건드리지 않습니다.

```dotenv
AGENT_OFFICE_PROVIDER_MODE=mock
AGENT_OFFICE_ALLOW_MODEL_EXECUTION=false
AGENT_OFFICE_ALLOW_API_BILLING=false
AGENT_OFFICE_RESIDENT_PROCESSES=true
```

```bash
.venv/bin/agent-office
```

브라우저에서 <http://127.0.0.1:8765>를 엽니다.

### 3. 구독 계정으로 live 모드

Claude Code와 Codex CLI가 각각 Claude Pro, ChatGPT Plus 계정으로 로그인되어
있어야 합니다.

```dotenv
AGENT_OFFICE_PROVIDER_MODE=live
AGENT_OFFICE_ALLOW_MODEL_EXECUTION=true
AGENT_OFFICE_ALLOW_API_BILLING=false
AGENT_OFFICE_RESIDENT_PROCESSES=true
```

API 키 환경변수는 모델 자식 프로세스에서 제거합니다. 별도 API 과금 대신 현재
로그인된 구독 세션을 사용하며, `AGENT_OFFICE_ALLOW_API_BILLING=false`가 기본
안전선입니다.

## 프로젝트 등록

웹의 프로젝트 메뉴에서 로컬 Git 경로를 입력하거나 CLI를 사용합니다.

```bash
.venv/bin/python scripts/register_project.py /path/to/project --name sample
```

저장소에서 빌드·테스트 명령을 감지해 로컬 레지스트리에 저장합니다. 프로젝트별
경로, 기본 브랜치, 허용 명령은 코어에 하드코딩하지 않습니다.

## Notion과 Obsidian

- Notion: 업무 상태, 담당자, 일정처럼 구조화된 Tasks 데이터
- Obsidian: 프로젝트 문맥, 의사결정, 회고처럼 긴 Markdown 지식

```dotenv
NOTION_API_TOKEN=secret_...
NOTION_WORKSPACE_ID=...
NOTION_TASKS_DATABASE_ID=...
OBSIDIAN_VAULT_PATH=/path/to/Agent Office Vault
```

SubPM은 계획 전에 두 저장소를 검색해 관련 문맥을 프롬프트에 포함합니다.

## 안전 원칙

- 승인 전에는 프로젝트 파일을 수정하지 않습니다.
- 기존 작업 폴더가 아닌 별도 Git worktree에서 구현합니다.
- `--dangerously-skip-permissions`, `--yolo`, 파괴적 Git 명령을 금지합니다.
- 자동 commit, push, PR, 배포, 운영 접근을 하지 않습니다.
- 모델 API 과금은 명시적으로 허용하지 않는 한 차단합니다.
- 검증 실패를 성공으로 보고하지 않습니다.
- 프로젝트별 설정을 코어에 하드코딩하지 않습니다.

## 성능과 이식성

웹 대시보드는 FastAPI가 직접 호스팅합니다. macOS WebKit 래퍼는 호환용이며
코어는 macOS와 Windows에서 동일합니다.

저사양 호스트에서는 역할이나 UI를 지우지 않고 동시성만 낮춥니다.

```json
{
  "max_concurrent_model_jobs": 1,
  "resident_processes_enabled": false
}
```

더 강한 PC로 옮길 때는 코드와 `config/`를 복사하고, 기록까지 보존하려면 서버를
끈 상태에서 `data/office.db*`와 `data/agent-sessions.json`도 옮깁니다.

## 테스트

```bash
.venv/bin/pytest -q
```

현재 자동 테스트 20개가 다음 경계를 검증합니다.

- 5개 상주 + 7개 호출형 roster
- 동적 에이전트 풀 배정과 반환
- 쓰기 승인 전 대기 및 승인 후 실행
- Discord 직원별 발화자 라우팅
- Claude/Codex 사용량 파싱
- Notion/Obsidian 지식 검색
- 모델 목록, 저장, 유효성 검사
- 프로젝트 등록과 worktree 정책

## 문서

- [설치와 운영 가이드](docs/SETUP.md)
- [아키텍처와 안전 불변식](docs/ARCHITECTURE.md)
- [문제 정의와 의사결정 히스토리](docs/PROJECT_HISTORY.md)
- [이력서·포트폴리오용 문장](docs/RESUME_NOTES.md)

## 현재 범위

Agent Office는 모델 자체를 새로 학습한 프로젝트가 아닙니다. 핵심은 기존 Claude
Code와 Codex를 역할, 상태, 권한, 비용, 채널 관점에서 운영 가능한 하나의 시스템으로
묶은 것입니다. 자동 commit/push/deploy는 의도적으로 범위에서 제외했습니다.
