# Resume & Portfolio Notes

이 문서는 Agent Office를 이력서, 포트폴리오, 면접에서 과장 없이 설명할 수 있도록
문장을 여러 길이로 정리한 자료입니다.

## 프로젝트 제목

### 한국어

**Agent Office — Claude Code와 Codex 기반의 관찰 가능한 멀티 에이전트 개발 사무실**

### English

**Agent Office — An Observable Multi-Agent Development Office Powered by Claude Code and Codex**

## 한 줄 소개

Claude와 Codex를 12개의 역할·세션·Discord 정체성으로 분리하고, 승인 기반
Git worktree 워크플로와 픽셀 대시보드로 업무 전 과정을 관찰할 수 있게 만든
범용 멀티 에이전트 오케스트레이션 시스템입니다.

## 3줄 소개

공개된 픽셀 에이전트 오피스에서 영감을 받아, 화면의 캐릭터와 실제 모델 세션이
1:1로 대응하는 멀티 에이전트 시스템을 설계했습니다. 5개 상주 Claude 역할과
7개 호출형 Claude/Codex 직원을 FastAPI 오케스트레이터, SQLite 이벤트, WebSocket,
직원별 Discord 봇으로 연결했습니다. 쓰기 승인, 격리 worktree, 로컬 검증, 모델별
사용량 제어를 통해 재미있는 데모를 실제 프로젝트에 적용 가능한 구조로 바꿨습니다.

## 이력서용 핵심 bullet

- 5개 상주 역할과 7개 호출형 역할로 구성된 **12-agent orchestration**을 설계하고,
  캐릭터·세션·모델·Discord 봇을 공통 `agent_id`로 1:1 연결
- Claude를 계획/리뷰, Codex를 승인된 구현에 배치하고 **승인 → 격리 Git worktree
  → 검증 → diff 리뷰** 파이프라인 구현
- 단일 중계 봇의 정체성 혼선을 발견해 **직원별 Discord bot 12개** 구조로 전환하고
  메시지, typing, presence, DM/mention 라우팅 분리
- FastAPI, WebSocket, SQLite 기반의 이벤트 중심 백엔드와 픽셀 오피스를 연결해
  웹과 Discord가 동일한 실시간 업무 상태를 공유하도록 구현
- M2 8GB와 구독형 계정 제약을 해결하기 위해 역할 수와 모델 동시성을 분리하고,
  대기 행동은 로컬 이벤트로 처리해 불필요한 모델 사용량 제거
- Claude/Codex **직원별 Model Router**를 구현해 모델 목록 검증, 원자적 저장,
  상주 세션 안전 재시작, 실행 중 변경 차단 지원
- Notion Tasks와 Obsidian Vault를 구조화 업무/장기 지식으로 분리해 계획 단계의
  읽기 전용 문맥 검색에 통합
- roster, 승인 게이트, provider 파싱, Discord 라우팅, 지식 검색, 모델 설정을
  포함한 **자동 테스트 20개** 구축

## 가장 추천하는 5개 bullet

공간이 부족한 이력서에는 아래 다섯 개를 권장합니다.

1. Claude Code와 Codex를 5개 상주 + 7개 호출형 역할로 분리한 12-agent
   orchestration을 설계하고, 세션·UI·Discord 정체성을 1:1 연결
2. 승인 기반 Git worktree 격리, 등록 명령 검증, read-only diff 리뷰로 이어지는
   안전한 AI 개발 파이프라인 구현
3. 단일 Discord relay를 직원별 12개 봇 구조로 재설계해 독립적인 발화, DM/mention,
   typing, presence 지원
4. FastAPI·WebSocket·SQLite 이벤트 아키텍처로 웹 픽셀 오피스와 Discord의 실시간
   상태 일관성 확보
5. 저사양 장비와 구독 사용량 제약을 모델 동시성 제한, 호출형 풀, 결정론적 ambience로
   해결하고 핵심 경계에 대한 자동 테스트 20개 작성

## 포트폴리오 요약

### 문제

기존 멀티 에이전트 데모는 시각적으로 흥미롭지만, 화면의 캐릭터가 실제 프로세스와
일치하는지, 누가 프로젝트를 수정할 권한을 가지는지, 사용량이 언제 발생하는지
확인하기 어려웠습니다. 또한 단일 Discord 봇 중계와 macOS 중심 UI는 역할의
정체성과 운영체제 이식성을 제한했습니다.

### 접근

관찰 가능한 동작을 시스템 요구사항으로 바꿨습니다. 모든 직원에 공통 `agent_id`를
부여하고 세션, 캐릭터, 이벤트, Discord 봇, 모델 설정을 연결했습니다. 모델은 계획,
구현, 리뷰에만 사용하고 대기 상태는 로컬 이벤트로 표현했습니다. 프로젝트 쓰기는
사용자 승인과 별도 Git worktree를 반드시 거치도록 했습니다.

### 결과

12개의 실제 직원 역할, 12개의 Discord 정체성, 직원별 모델 라우팅, 승인 기반 개발
파이프라인, Notion/Obsidian 문맥, 실시간 픽셀 UI를 하나의 범용 웹 시스템으로
통합했습니다. MacBook Air M2 8GB에서는 동시성을 낮춰 개발하고, 설정 변경만으로
더 강한 Windows 호스트에 이전할 수 있는 구조를 확보했습니다.

## STAR 형식

### Situation

Claude와 Codex를 함께 쓰고 있었지만 요청, 계획, 구현, 검증이 여러 채팅과 도구에
흩어져 있었고, 공개된 픽셀 오피스 데모처럼 진행 상황을 직관적으로 보고 싶었습니다.
동시에 M2 8GB 장비와 Claude Pro/ChatGPT Plus 구독만 사용해야 했습니다.

### Task

비싼 API 호출이나 특정 운영체제에 의존하지 않으면서, 여러 에이전트가 실제 역할과
세션을 가지고 협업하고 사용자가 승인과 진행 상태를 통제할 수 있는 범용 시스템을
만드는 것이 목표였습니다.

### Action

- 역할과 물리 동시성을 분리한 5+7 에이전트 구조 설계
- FastAPI, WebSocket, SQLite 이벤트 기반 오케스트레이터 구현
- Claude 계획/리뷰와 Codex 구현을 승인·worktree 경계로 분리
- 직원별 Discord 봇 구조로 정체성과 대화 맥락 분리
- 결정론적 ambience로 idle token 사용 제거
- Notion/Obsidian 문맥 검색과 직원별 모델 라우터 추가
- 핵심 안전 경계를 자동 테스트로 검증

### Result

웹과 Discord에서 같은 12명의 직원이 같은 업무 상태를 표현하고, 승인된 경우에만
격리된 작업 공간에서 구현하는 시스템을 완성했습니다. 저사양 개발 환경과 향후
고성능 호스트를 동일한 코드베이스로 지원하며, 모델 선택과 동시성을 설정으로
조절할 수 있게 했습니다.

## 면접에서 강조할 설계 판단

### “왜 멀티 에이전트인가?”

한 모델에게 긴 프롬프트로 모든 책임을 주는 대신, 계획·구현·검증·리뷰의 권한과
문맥을 분리하기 위해서입니다. 역할 이름 자체보다 승인 경계와 독립 세션이 핵심입니다.

### “왜 Claude와 Codex를 같이 썼나?”

Claude는 프로젝트 문맥을 정리하고 계획·리뷰하는 역할에, Codex는 승인된 계획을
worktree에서 구현하는 역할에 배치했습니다. 모델 선호가 아니라 업무 단계와 권한을
기준으로 선택했습니다.

### “왜 Discord 봇이 12개나 필요한가?”

단일 봇이 이름만 바꿔 말하면 발화 정체성, DM 문맥, typing, presence가 분리되지
않습니다. 에이전트가 실제 직원처럼 느껴지는 경험과 운영 추적성을 위해 클라이언트
정체성도 1:1로 맞췄습니다.

### “토큰 비용은 어떻게 제어했나?”

대기 행동과 말풍선을 모델로 만들지 않고 로컬 이벤트로 생성했습니다. 실질적인
계획, 구현, 리뷰, 질문에만 모델을 호출하며, 직원별 모델과 전역 동시성을 별도로
조절합니다.

### “가장 중요한 안전 장치는?”

쓰기 승인 전 실행 정지, 업무별 격리 worktree, 등록된 검증 명령, read-only 리뷰,
자동 push/배포 금지입니다. 모델 프롬프트뿐 아니라 오케스트레이터 상태 전이로
경계를 강제합니다.

## 기술 스택

| 영역 | 기술 |
|---|---|
| Backend | Python, FastAPI, asyncio, WebSocket |
| State | SQLite, event-driven state projection |
| Models | Claude Code CLI, Codex CLI |
| Collaboration | discord.py, per-agent bot clients |
| Frontend | Vanilla JavaScript, CSS, pixel-art dashboard |
| Safety | approval gate, Git worktree isolation, command allowlist |
| Knowledge | Notion API, Obsidian Markdown |
| Testing | pytest, httpx |
| Operations | launchd, portable configuration |

## English resume bullets

- Designed a 12-agent orchestration system with five resident Claude roles and
  seven on-demand Claude/Codex workers, mapping runtime sessions, UI avatars,
  model assignments, and Discord identities through a shared agent ID.
- Built an approval-gated development pipeline using isolated Git worktrees,
  deterministic verification commands, and read-only diff review before final
  reporting.
- Replaced a single Discord relay with 12 per-agent bot clients to isolate
  messages, DMs, mentions, typing indicators, presence, and conversation context.
- Implemented an event-driven FastAPI/WebSocket/SQLite backend that keeps the
  pixel office and Discord synchronized with the same source of truth.
- Separated logical agent topology from physical model concurrency, enabling
  development on an 8 GB M2 Mac and migration to a higher-performance host
  without changing the product model.

## 숫자로 말할 수 있는 것

- 12 concrete agent identities
- 5 resident roles
- 7 on-demand slots
- 12 Discord bot clients
- 2 model providers
- 3 parallel tasks by default
- 3 concurrent model jobs by default
- 20 automated tests
- 1 approval-gated worktree pipeline

## 과장하지 말아야 할 부분

- 기반 모델을 직접 학습했다고 표현하지 않습니다.
- 12개 모델을 항상 동시에 추론한다고 표현하지 않습니다. 5개는 상주 역할이고
  실제 무거운 호출은 동시성 제한을 공유합니다.
- 무인 자동 배포 시스템이라고 표현하지 않습니다. commit, push, PR, 배포는
  의도적으로 자동화하지 않았습니다.
- 생산 환경 성능을 검증했다고 표현하지 않습니다. 현재는 로컬 운영과 이식 가능한
  구조까지 검증했습니다.
- AI 도움 없이 전부 손으로 작성했다고 표현하지 않습니다. 요구사항 정의, 설계
  판단, 검증을 주도한 AI-assisted development 프로젝트로 설명하는 편이 정확합니다.

## GitHub 소개 문구

### 짧은 버전

Observable multi-agent office for Claude Code and Codex with per-agent Discord
bots, approval-gated Git worktrees, and a real-time pixel dashboard.

### 한국어 버전

Claude Code와 Codex를 직원별 세션과 Discord 봇으로 연결하고, 승인 기반 Git
worktree와 픽셀 대시보드로 실제 업무 상태를 보여주는 범용 멀티 에이전트 사무실.
