# Setup & Operations

이 문서는 로컬 설치, 구독 모델 연결, Discord·Notion·Obsidian 설정, 운영 점검과
다른 PC 이전 방법을 설명합니다.

## 요구 사항

- Python 3.9 이상
- Git
- 선택 사항: Claude Code CLI
- 선택 사항: Codex CLI
- 선택 사항: Discord 봇 12개
- 선택 사항: Notion integration과 Obsidian vault

mock 모드는 Claude와 Codex 없이도 UI와 전체 상태 전이를 시험할 수 있습니다.

## 설치

### macOS / Linux

```bash
git clone https://github.com/Joyanggi/agent-office.git
cd agent-office
./scripts/bootstrap.sh
cp .env.example .env
./scripts/run.sh
```

또는 수동으로 설치합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/agent-office
```

### Windows

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\agent-office.exe
```

브라우저에서 <http://127.0.0.1:8765>를 엽니다.

## 실행 전 점검

```bash
.venv/bin/python scripts/doctor.py
```

다음 항목을 확인합니다.

- Python 버전
- Claude/Codex CLI 탐지 여부
- mock/live 공급자 모드
- 모델 실행과 API 과금 허용 여부
- 데이터베이스와 worktree 위치
- Discord 기본 봇 설정 여부

## 실행 모드

### 안전한 mock 모드

```dotenv
AGENT_OFFICE_PROVIDER_MODE=mock
AGENT_OFFICE_ALLOW_MODEL_EXECUTION=false
AGENT_OFFICE_ALLOW_API_BILLING=false
AGENT_OFFICE_RESIDENT_PROCESSES=true
AGENT_OFFICE_HOST=127.0.0.1
AGENT_OFFICE_PORT=8765
```

모델을 호출하지 않고 프로젝트도 변경하지 않습니다. 전체 직원, 업무 상태,
승인 대기, UI 이벤트를 로컬 응답으로 확인할 수 있습니다.

### Claude Pro + ChatGPT Plus live 모드

먼저 각 CLI에서 구독 계정 로그인을 완료합니다. 별도 API 키를 넣지 않아도 됩니다.

```dotenv
AGENT_OFFICE_PROVIDER_MODE=live
AGENT_OFFICE_ALLOW_MODEL_EXECUTION=true
AGENT_OFFICE_ALLOW_API_BILLING=false
AGENT_OFFICE_RESIDENT_PROCESSES=true
```

`AGENT_OFFICE_ALLOW_API_BILLING=false`이면 모델 자식 프로세스에서 API 키 환경변수를
제거하고 현재 CLI 로그인 세션을 사용합니다.

## Discord 연결

Discord Developer Portal에서 직원마다 별도의 애플리케이션과 봇을 만들고 같은
서버에 초대합니다. 모든 봇에서 Message Content Intent를 켭니다.

```dotenv
DISCORD_BOT_TOKEN=                       # Master Staff
DISCORD_BOT_TOKEN_FINANCE=
DISCORD_BOT_TOKEN_PM=
DISCORD_BOT_TOKEN_SYSTEM=
DISCORD_BOT_TOKEN_AGENCY=
DISCORD_BOT_TOKEN_SUBPM_1=
DISCORD_BOT_TOKEN_SUBPM_2=
DISCORD_BOT_TOKEN_SUBPM_3=
DISCORD_BOT_TOKEN_SUBPM_4=
DISCORD_BOT_TOKEN_CODEX_1=
DISCORD_BOT_TOKEN_CODEX_2=
DISCORD_BOT_TOKEN_DISPATCH_1=
DISCORD_GUILD_ID=
DISCORD_CHANNEL_ID=
DISCORD_OWNER_USER_ID=
DISCORD_RELAY_UNCONFIGURED_AGENTS=false
```

토큰은 Git에 포함되지 않는 로컬 `.env`에만 저장합니다. macOS에서는 토큰을
클립보드에 복사한 뒤 키 이름을 지정해 화면에 노출하지 않고 저장할 수 있습니다.

```bash
.venv/bin/python scripts/store_discord_token.py DISCORD_BOT_TOKEN_SYSTEM
```

`DISCORD_RELAY_UNCONFIGURED_AGENTS=false`가 기본입니다. 직원 토큰이 빠진 경우
Master Staff가 그 직원인 척 대신 말하지 않습니다.

연결 상태:

```bash
curl -s http://127.0.0.1:8765/api/health
```

`discord.ready_agent_ids`에 설정한 직원이 표시되고 `errors`가 비어 있어야 합니다.

## Notion과 Obsidian

```dotenv
NOTION_API_TOKEN=
NOTION_WORKSPACE_ID=
NOTION_TASKS_DATABASE_ID=
OBSIDIAN_VAULT_PATH=/absolute/path/to/Agent Office Vault
KNOWLEDGE_RESULT_LIMIT=6
```

Notion integration에 Tasks 데이터베이스 접근 권한을 부여해야 합니다. Obsidian
경로는 로컬에서 읽고 쓸 수 있는 vault여야 합니다.

상태 확인:

```bash
curl -s http://127.0.0.1:8765/api/knowledge/status
curl -s 'http://127.0.0.1:8765/api/knowledge/search?query=architecture'
```

## 프로젝트 등록

```bash
.venv/bin/python scripts/register_project.py /absolute/path/to/project --name sample
```

또는 왼쪽 프로젝트 메뉴에서 등록합니다. Agent Office는 Git 저장소 여부, 기준
브랜치, 일반적인 테스트·빌드 명령을 감지해 SQLite에 저장합니다.

프로젝트 경로는 개인 컴퓨터마다 다르므로 코어 설정에 하드코딩하지 않습니다.

## 모델 설정

왼쪽 `⚙ 모델 설정`에서 직원별 모델을 선택합니다.

- Claude 모델은 CLI 별칭을 사용합니다.
- Codex 모델은 로컬 모델 캐시에서 읽습니다.
- 실행 중인 직원은 모델을 변경할 수 없습니다.
- 상주 Claude 직원은 대기 프로세스를 교체합니다.
- 설정은 `config/agents.json`에 원자적으로 저장됩니다.

## 사용량 스냅샷

CLI 결과에 토큰 정보가 있으면 호출별로 자동 기록됩니다. 구독 서비스의 5시간/주간
퍼센트는 임의로 계산하지 않고 외부 수집기가 보낸 값만 표시합니다.

```bash
curl -X POST http://127.0.0.1:8765/api/usage/quota \
  -H 'Content-Type: application/json' \
  -d '{"provider":"claude","window":"weekly","percent_used":42,"recommended_percent":36,"source":"quota-bot"}'
```

권장 페이스보다 10%p 이상 빠르면 Finance Manager가 경고 이벤트를 만듭니다.

## macOS에서 로그인 시 자동 실행

템플릿의 자리표시자를 현재 경로로 바꿔 사용자 LaunchAgents에 설치합니다.

```bash
ROOT="$(pwd)"
HOME_DIR="$HOME"
sed \
  -e "s|__AGENT_OFFICE_ROOT__|$ROOT|g" \
  -e "s|__HOME__|$HOME_DIR|g" \
  launchd/com.agent-office.local.plist.template \
  > "$HOME/Library/LaunchAgents/com.agent-office.local.plist"
launchctl bootstrap "gui/$(id -u)" \
  "$HOME/Library/LaunchAgents/com.agent-office.local.plist"
```

이미 등록되어 있다면 재시작합니다.

```bash
launchctl kickstart -k "gui/$(id -u)/com.agent-office.local"
```

로그는 로컬 `data/agent-office.log`와 `data/agent-office-error.log`에 저장되며
Git에는 포함되지 않습니다.

## 상태 점검

```bash
curl -s http://127.0.0.1:8765/api/health
curl -s http://127.0.0.1:8765/api/office
.venv/bin/pytest -q
```

live 상태에서 확인할 핵심 값:

- `status: ok`
- `provider_mode: live`
- `runtime.running_residents: 5`
- `runtime.active_jobs`와 `waiting_jobs`
- `discord.ready_agent_ids`
- `discord.errors: {}`

## 성능 조절

`config/office.json`에서 역할 수를 바꾸지 않고 물리 실행량만 조절합니다.

```json
{
  "max_concurrent_model_jobs": 1,
  "max_parallel_tasks": 1,
  "resident_processes_enabled": false
}
```

고성능 호스트에서는 기본값인 모델 작업 3개, 전체 업무 3개, 상주 프로세스 5개를
사용할 수 있습니다.

## 다른 PC로 이전

1. 서버를 종료합니다.
2. 코드와 `config/`를 복사합니다.
3. 기록이 필요하면 `data/office.db*`와 `data/agent-sessions.json`도 복사합니다.
4. 새 컴퓨터에서 Python 환경과 CLI 로그인을 다시 구성합니다.
5. 로컬 경로가 달라진 프로젝트는 다시 등록합니다.
6. Discord와 지식 연결 상태를 `/api/health`에서 확인합니다.

세션 ID는 사무실과 역할 ID를 기준으로 만들기 때문에 launchd나 macOS 전용 경로에
의존하지 않습니다.

## 외부 접근 주의

신뢰할 수 있는 집 LAN에서만 `AGENT_OFFICE_HOST=0.0.0.0`을 사용할 수 있습니다.
현재 사용자 인증이 없으므로 공용 인터넷에 직접 노출하면 안 됩니다.
