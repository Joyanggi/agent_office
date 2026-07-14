# Agent Office Architecture

이 문서는 Agent Office의 런타임 구조와 “왜 이렇게 나눴는가”를 설명합니다.

## 설계 목표

1. 화면의 직원과 실제 세션을 1:1로 대응한다.
2. Claude와 Codex의 강점을 역할별로 분리한다.
3. 웹과 Discord가 같은 상태를 바라보게 한다.
4. 모델 호출이 없어도 살아 있는 사무실처럼 보이되 사용량은 소모하지 않는다.
5. 프로젝트 쓰기는 승인과 격리 경계를 반드시 통과한다.
6. macOS와 Windows에서 같은 코어를 실행한다.

## 비목표

- 새로운 기반 모델 학습
- 모델 API를 이용한 무제한 백그라운드 대화
- 승인 없는 자동 commit, push, PR, 배포
- 특정 저장소나 제품에 종속된 코어
- 화면을 위해 존재하는 가짜 모델 직원

## 컴포넌트

| 컴포넌트 | 책임 |
|---|---|
| FastAPI API | 웹 정적 파일, REST API, WebSocket 제공 |
| Orchestrator | 업무 상태 전이, 배정, 승인, 실행, 리뷰 조율 |
| AgentSessionRegistry | 지속 세션 ID, 상주 프로세스, 재시작과 상태 스냅샷 |
| DynamicAgentPool | SubPM, Codex Worker, Dispatch Bot 점유와 반환 |
| ProviderBundle | mock/live 분기, Claude/Codex CLI 호출 |
| EventBroker | SQLite 기록과 웹·Discord fan-out |
| DiscordOffice | 직원별 12개 봇의 메시지, presence, typing 처리 |
| ProjectRegistry | 범용 Git 프로젝트 등록과 명령 탐지 |
| WorktreeManager | 업무별 격리 브랜치와 worktree 생성 |
| KnowledgeHub | Notion Tasks와 Obsidian 문맥 검색 |
| Model Router | 직원별 모델 목록, 검증, 영구 저장, 안전한 반영 |

## 프로세스 모델

```mermaid
flowchart LR
    subgraph Resident["상주 5개"]
        C["Master Staff"]
        F["Finance Manager"]
        P["PM"]
        S["Sys Engineer"]
        A["Agentic Network"]
    end

    subgraph Dynamic["호출형 최대 7개"]
        SP["SubPM × 4"]
        CX["Codex Worker × 2"]
        D["Dispatch Bot × 1"]
    end

    QUEUE["Shared model job limiter"] --> Resident
    QUEUE --> Dynamic
```

역할의 존재와 모델 동시 실행 수를 분리했습니다. 화면에는 12명의 직원이 유지되지만
저사양 컴퓨터에서는 `max_concurrent_model_jobs`만 낮출 수 있습니다. 이 방식은
UI를 축소하거나 역할을 합치는 것보다 시스템의 의미를 잘 보존합니다.

상주 Claude 직원은 고정된 세션 ID와 백그라운드 프로세스를 가집니다. 호출형
직원은 업무가 생길 때 동적 풀에서 점유되고 완료 후 반환됩니다. Codex Worker는
구현 worktree에 연결된 일회성 실행을 기본으로 합니다.

## 상태 모델

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> planning
    planning --> awaiting_approval: write task
    planning --> executing: read-only task
    awaiting_approval --> executing: approved
    awaiting_approval --> cancelled: rejected
    executing --> verifying
    verifying --> reviewing
    reviewing --> completed
    planning --> failed
    executing --> failed
    verifying --> failed
    reviewing --> failed
```

SQLite의 task와 event가 기준 상태입니다. 픽셀 캐릭터 위치, 상태 배지, 말풍선,
Discord 메시지는 이 이벤트를 표현할 뿐 별도의 진실 원천이 아닙니다.

## 이벤트 흐름

```mermaid
sequenceDiagram
    participant User
    participant API
    participant Orchestrator
    participant DB as SQLite
    participant Broker
    participant Web
    participant Discord

    User->>API: 업무 제출
    API->>Orchestrator: submit
    Orchestrator->>DB: task + event 저장
    Orchestrator->>Broker: event publish
    Broker-->>Web: WebSocket
    Broker-->>Discord: 직원 봇 메시지
    Web-->>User: 상태, 이동, 말풍선
    Discord-->>User: 동일 직원의 발화
```

이벤트에는 `agent_id`, `kind`, `message`, `status`, `location`, 메타데이터가
포함됩니다. UI와 Discord는 발화자를 추측하지 않고 이 ID를 사용합니다.

## Claude와 Codex의 역할 분리

Claude는 프로젝트 문맥을 읽고 계획하거나 결과를 리뷰하는 역할에 사용합니다.
Codex는 승인된 계획을 실제 파일 변경으로 옮기는 구현자입니다.

```text
Claude SubPM: repository read-only analysis -> structured plan
Codex Worker: approved plan + isolated worktree -> implementation
Local QA: deterministic commands -> verification evidence
Claude SubPM: diff read-only review -> acceptance report
```

이 경계 덕분에 “생각하는 모델”과 “쓰는 모델”이 같은 세션에서 권한을 확대하지
않습니다. Provider 계층은 mock과 live를 동일한 오케스트레이션 계약으로 노출합니다.

## 승인과 worktree 안전 경계

쓰기 위험도의 업무는 계획 이후 `awaiting_approval` 상태에서 멈춥니다. 승인 전에는
worktree도 만들지 않고 Codex도 호출하지 않습니다.

승인 후:

1. 등록된 프로젝트와 기준 브랜치를 확인합니다.
2. 업무 ID 기반의 안전한 브랜치와 worktree를 만듭니다.
3. Codex에는 현재 worktree와 승인된 계획만 전달합니다.
4. 등록된 검증 명령만 제한 시간 안에서 실행합니다.
5. SubPM은 diff를 읽기 전용으로 리뷰합니다.

commit, push, PR, 배포는 워크플로에 포함하지 않습니다. 결과물은 사용자가 확인할
수 있는 worktree에 남습니다.

## Discord 정체성 모델

초기 단일 봇 중계 방식은 구현이 간단하지만 다음 문제가 있었습니다.

- 누가 실제로 답했는지 알기 어렵다.
- 직원별 온라인/오프라인 상태를 표현할 수 없다.
- 멘션과 DM의 대화 맥락이 하나의 봇에 섞인다.

현재는 `agent_id -> Discord token -> discord.Client`를 1:1로 연결합니다. 모든
클라이언트는 같은 Orchestrator와 EventBroker를 사용하므로 정체성은 분리하면서
업무 상태는 공유합니다.

Local QA와 Archive는 모델 직원이 아니므로 전용 봇을 만들지 않습니다. 필요한
보고는 각각 Sys Engineer와 Master Staff가 명시적으로 전달합니다.

## 모델 라우팅

모델 목록은 공급자별로 다르게 구성됩니다.

- Claude: CLI가 이해하는 `default`, `haiku`, `sonnet`, `opus` 별칭
- Codex: `~/.codex/models_cache.json`의 공개 모델 + `config.toml`의 기본 모델

모델 ID는 허용된 문자와 실제 목록으로 이중 검증합니다. 변경은
`config/agents.json`에 원자적으로 저장한 뒤 메모리 프로필도 같은 객체에서
갱신합니다.

상주 Claude 직원은 현재 실행 중인 모델 작업이 없을 때만 백그라운드 대기
프로세스를 교체합니다. 호출형 직원은 재시작할 프로세스가 없으므로 다음 점유부터
새 설정을 사용합니다.

## 모델 사용량을 아끼는 방법

“사무실이 살아 있다”는 느낌을 모델의 무한 독백으로 만들지 않습니다.

- 대기 중 이동과 짧은 말풍선: 결정론적 ambience 이벤트
- 계획, 구현, 리뷰, 직접 질문: 실제 모델 호출
- CLI가 제공하는 토큰 데이터: SQLite에 기록
- 5시간/주간 퍼센트: 외부 수집 데이터가 있을 때만 표시
- API 키: 기본적으로 자식 프로세스 환경에서 제거

따라서 사용자가 아무 업무도 주지 않을 때는 화면과 프로세스 상태만 유지하며
실질적인 모델 답변 토큰을 쓰지 않습니다.

## 지식 저장소 분리

Notion과 Obsidian은 같은 용도로 사용하지 않습니다.

| 저장소 | 데이터 |
|---|---|
| Notion | 상태, 담당자, 일정, 우선순위 등 구조화된 Tasks |
| Obsidian | 결정, 문맥, 회고, 설계 기록 등 긴 Markdown |

KnowledgeHub가 두 결과를 하나의 읽기 전용 참고 문맥으로 합칩니다. 지식 연결이
실패해도 업무 엔진 전체가 중단되지 않도록 상태를 별도로 노출합니다.

## 안전 불변식

다음은 UI 옵션이 아니라 코드가 유지해야 하는 불변식입니다.

1. 쓰기 승인이 없으면 프로젝트 변경을 시작하지 않는다.
2. 구현은 등록된 프로젝트의 별도 worktree에서만 실행한다.
3. 실행 중인 직원의 모델을 교체하지 않는다.
4. API 과금은 명시적 허용 없이는 사용하지 않는다.
5. 직원 발화는 해당 `agent_id`의 Discord 봇만 보낸다.
6. 검증 실패를 완료로 기록하지 않는다.
7. 특정 프로젝트 경로를 코어에 하드코딩하지 않는다.
8. 자동 commit, push, PR, 배포를 수행하지 않는다.

## 데이터와 이식성

`config/`는 사무실 구조와 이식 가능한 운영 설정을 담습니다. `data/`는 로컬
이벤트, 업무, 사용량, 세션 상태를 담습니다. 비밀 값은 `.env`에만 두고 Git에서
제외합니다.

코어는 FastAPI와 Python 프로세스이므로 macOS, Windows, Linux에서 같은 구조로
실행할 수 있습니다. 운영체제별 차이는 서비스 등록과 가상환경 경로에 한정합니다.
