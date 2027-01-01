# AI Privacy Filter — CLI only

[한국어](README.md) · [English](docs/README.en.md) · [Deutsch](docs/README.de.md) · [தமிழ்](docs/README.ta.md)

Claude Code, OpenAI Codex, Google Antigravity CLI의 HTTPS 요청을 기본 차단(default deny)하고 필요한 모델/API 경로만 허용하는 로컬 필터입니다. 데스크톱 앱과 웹은 보호 대상이 아닙니다.

**v1.9 macOS 변경:** 기존 프로세스별 Seatbelt 방식은 Codex 자체 샌드박스와 중첩될 때 실패할 수 있어, 외부 네트워크 카드가 없는 Linux VM으로 교체했습니다. 필터 정책은 기존 HTTPS 프록시를 그대로 사용합니다. 4 GiB RAM, 2 vCPU, 20 GiB 희소 디스크가 필요하며 VM에 공유한 프로젝트만 접근합니다. Linux/WSL2는 기존 bubblewrap 방식을 유지합니다.

[Mac VM 상세 안내](macos_vm/README.md)

PATH를 활성화하면 `claude0`, `codex0`, `agy0`도 함께 생성됩니다. 이 이름은 호스트에 별도로 설치된 원본 CLI를 직접 실행하며 **개인정보 필터나 VM을 적용하지 않습니다**. 보호 실행은 계속 `claude`, `codex`, `agy`를 사용하세요. 기존 보호 부모 안에서는 0 명령이 거부됩니다. Mac에서 원본 CLI가 설치되어 있지 않다면 별도 설치가 필요합니다.

## 지원 OS

| OS | 격리 방식 | 검증 상태 |
|---|---|---|
| macOS (Apple Silicon) | 외부 NIC 없는 Linux VM | 기존 Seatbelt 중첩 충돌 해결; 세 CLI 인증 응답, 프로젝트 공유·로컬 SSH·프록시 차단 검증 |
| Linux | bubblewrap 네트워크 네임스페이스 + 비공개 UNIX 소켓 릴레이 | Arch Linux에서 6개 동시 프록시·격리 자체 검사 및 중첩 호출 합성 테스트 통과; 실제 대화 검증 필요 |
| Windows | WSL2에서 Linux용 CLI 실행 | Ubuntu WSL2 설치·격리 검사 통과; 세 CLI 대화 성공 사용자 보고 (초기 로그인 제한은 Windows 안내 참조) |

Windows 네이티브 실행 파일은 지원하지 않습니다. WSL2를 이용하는 방법은 [Windows 설치 안내](windows/README.md)를 보세요. 격리나 프록시 검사 실패 시 보호되지 않은 CLI로 대체 실행하지 않습니다.

### 필요한 도구

- Python 3.9+, curl, uv/uvx. 프록시는 uvx로 Python 3.12 및 mitmproxy 12.3.2를 준비합니다. 처음 실행 시 의존성 다운로드가 발생할 수 있습니다.
- macOS: Apple Silicon, Apple Virtualization SDK를 포함한 Xcode 도구, Python 3.12. [Mac VM 설치와 한계](macos_vm/README.md).
- Linux/WSL2: 최신 bubblewrap (bwrap, `--disable-userns` 지원), unprivileged user namespaces를 허용하는 커널. 배포판 정책으로 거부되면 보호 실행도 중단합니다.
- 사용할 공식 CLI를 **해당 운영체제에서** 설치하세요. 로그인은 보호 실행으로 먼저 시도합니다. 복사한 Mac 실행 파일, 인증 토큰이나 세션은 사용하지 않습니다. 인증/재로그인/업데이트 요청 중 일부는 보호 모드에서 거절될 수 있습니다.

## 설치

Mac/Homebrew 환경의 예:

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
bash install.sh --workspace-root "$HOME/projects"
```

Ubuntu/Debian의 예:

```sh
sudo apt-get update
sudo apt-get install python3 python3-venv curl ca-certificates bubblewrap
# uv는 공식 설치 안내를 참조
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh
```

Arch Linux의 예 (전체 업데이트도 수행하므로 재부팅 가능한 시점에):

```sh
sudo pacman -Syu --needed python curl bubblewrap uv
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh --check
```

uv 설치: https://docs.astral.sh/uv/getting-started/installation/

설치 스크립트는 현재 프로젝트 위치를 그대로 사용하여 `~/.local/bin`에 CLI 전용 링크를 만듭니다. 다른 바이너리를 덮어쓰거나 셸/시스템 설정을 수정하지 않습니다. 필요하면 PATH에 `$HOME/.local/bin`을 추가하세요. 프로젝트는 설치 후 같은 위치에 두세요. `./install.sh --check`는 설치 후 세 제공자의 네트워크 검사도 실행합니다.

### 실행 전 점검

```sh
ai-privacy-filter check claude
ai-privacy-filter check codex
ai-privacy-filter check antigravity
```

모델 계정이나 실제 대화 없이 다음 사항을 시험합니다: 별도의 네트워크 격리, 직접 TCP/UDP 차단, 로컬 프록시 접근, 미지의 HTTPS 대상 및 알려진 분석 경로에 대한 403 응답. **매번 보호 실행할 때도 통과해야만 모델 CLI가 시작됩니다.** 점검용 차단 요청도 로그에 포함될 수 있으며 실제 앱의 전송 시도를 뜻하지 않습니다.

### 사용

원하는 프로젝트 폴더에서:

```sh
claude-filtered
claude-filtered --resume
codex-filtered
codex-filtered resume --last
agy-filtered
agy-filtered -c
```

기존 `antigravity-filtered`도 동일한 보호 명령으로 유지됩니다. `agy-filter-log`, `agy-filter-stop`도 사용할 수 있습니다.

최초 로그인은 보호 실행으로 먼저 시도하세요. Claude의 연결 확인용 두 GET 경로는 본 버전부터 본문·쿼리 없이 기본 허용합니다. Codex Device Code의 보호 로그인은 Windows 시험에서 완료되지 않았고, 일반 로그인 후 보호 대화는 성공했습니다. [초기 로그인과 오류 대응](windows/README.md#5-첫-로그인과-오류-대응)을 참고하세요.

기존 스크립트도 사용 가능합니다: `scripts/start-claude.sh`, `scripts/start-codex.sh`, `scripts/start-antigravity.sh`. 해당 필터 폴더 밖에서는 절대경로로 실행해도 작업 디렉터리는 유지됩니다. 평소의 `claude`, `codex`, `agy`는 변경하지 않으며 필터가 적용되지 않습니다.

SSH/Herdr 터미널 내부에서 위의 filtered 명령을 실행해도 됩니다. 공식 Claude Remote Control은 별도 명시적 실행 `scripts/start-claude-remote.sh [session name]`으로만 사용하도록 유지했습니다. 원격 모드는 서버에 세션 정보가 동기화될 수 있습니다. Codex/Antigravity의 보호 모드에서는 공유 서버/클라우드/원격 제어 모드를 허용하지 않습니다.

### 기존 CLI 이름을 보호 실행으로 연결 (선택 사항)

일반 `claude`, `codex`, `agy` 호출을 필터로 연결하려면 Bash/Zsh 세션에서 다음 스크립트를 읽어들입니다.

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh
claude
codex
agy
# 현재 셸에서 원래 명령으로 돌아가려면:
source /absolute/path/to/ai-privacy-filter/disable-filter-path.sh
```

이미 같은 이름의 셸 별칭(alias)이나 함수가 래퍼보다 우선하면 활성화를 중단하고 원래 PATH를 복원합니다. 그 별칭/함수를 먼저 정리하세요. 보호 CLI에서 Bash/Zsh를 통해 같은 공급자의 CLI를 다시 실행하면 부모 세션의 검증된 프록시와 인증서를 재사용합니다. 부모 종료 시 함께 네트워크 접근을 잃습니다. 다른 공급자를 중첩 호출하는 것은 기본 공급자별 격리 모드에서 거절됩니다.

교차 호출이 필요한 경우(예: Claude가 터미널에서 Codex를 호출)만 선택적으로 다음 모드를 활성화합니다.

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider
claude
# 또는 일회성 실행:
claude-filtered --privacy-cross-provider
```

셸 시작 파일(`.zshrc`, `.bashrc` 등)에서 자동 활성화할 때 정상 안내만 생략하려면 `--quiet`를 추가하세요. 예: `source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider --quiet`. 오류는 계속 표시되며 네트워크 정책 또는 공급자 범위는 변경하지 않습니다.

인자 있는 셸 스크립트에서는 기본 모드를 명시하려면 `source enable-filter-path.sh --isolated`, 해제할 때는 `source disable-filter-path.sh --`를 사용할 수 있습니다.

이 모드는 한 부모 세션에서 Claude·Codex·Antigravity의 일반 API 허용 목록을 합칩니다. 알려진 분석 경로와 미등록 경로는 계속 차단하지만 각 CLI의 공급자별 네트워크 경계는 넓어집니다. 개인정보 보호를 우선할 때에는 기본 모드를 사용하세요. 보호 중인 원격 제어 세션과는 함께 사용할 수 없습니다.

원본 CLI 바이너리는 변경하지 않습니다. 현재 셸과 그 자식 프로세스가 상속받는 PATH에만 래퍼를 추가합니다. 셸 시작 설정을 수정하지 않으며, 이미 실행 중인 프로그램이나 절대경로로 실행한 원본 바이너리에는 적용되지 않습니다. 로그인/업데이트 등 원본 실행이 필요한 경우 명시적으로 해제하세요. 래퍼가 실패하면 보호되지 않은 실행으로 대체하지 않습니다.

### 여러 보호 세션 동시 실행

세 제공자 모두 한 번에 여러 보호 세션을 실행할 수 있습니다. 각 세션의 프록시 포트, 임시 CA, 정책 사본, 종료 마커는 분리됩니다. 제공자별 차단 로그는 동시 쓰기에 안전하도록 회전시키며, 메모리와 프로세스 사용량은 세션 수에 따라 늘어납니다.

```sh
ai-privacy-filter status all
ai-privacy-filter status claude
# 출력된 SESSION_ID를 사용해 선택한 세션만 종료:
ai-privacy-filter stop claude SESSION_ID
# 제공자별 모든 보호 세션 종료:
ai-privacy-filter stop claude
# 현재 모든 보호 세션 종료:
ai-privacy-filter stop all
```

업그레이드하기 전 기존 보호 세션을 먼저 종료하세요. 각 실행은 새 정책 사본을 사용하며, 이미 실행 중인 세션의 규칙을 조용히 변경하지 않습니다.

### 종료 및 차단 기록

```sh
# CLI 종료 또는 Ctrl+C 시 자동 정리
ai-privacy-filter stop claude
ai-privacy-filter stop codex
ai-privacy-filter stop antigravity
ai-privacy-filter stop all
# 또는 프로젝트의 ./scripts/stop-filter.sh
ai-privacy-filter logs claude --summary
ai-privacy-filter logs codex --follow
ai-privacy-filter logs antigravity -n 100
```

기존 `show-*-log.sh`, `stop-*.sh` 별칭도 유지합니다. 중지 명령은 선택된 보호 세션만 종료하며 일반 CLI나 다른 터미널에 영향이 없습니다. 제공자 또는 all을 지정하면 해당 범위의 현재 세션 전체를 중지합니다.

프록시는 세션별 임시 인증서를 앱 환경에서만 사용합니다. 시스템 인증서 저장소/전역 프록시/방화벽 수정 없이 운영하고 프록시가 실패하면 해당 CLI를 종료합니다. TLS 상위 서버 인증서 검증은 유지합니다. 차단 로그는 사용자만 읽을 수 있는 로컬 JSONL로 제한, 1MiB씩 최대 4개 회전. 시각·HTTP 메서드·호스트명·가려진 경로·차단 이유만 저장하고 요청/응답 본문, 헤더, 쿠키, 인증 토큰, 쿼리를 저장하지 않습니다.

## 보호 범위와 한계

- 정확한 API 호스트, HTTPS 포트 443, 메서드, 전체 경로만 허용합니다. Claude 및 Codex의 조직 관리 설정 조회(GET)는 보안/권한 정책 적용을 위해 허용하고, 원격 제어 및 분석 전송 경로와 구분합니다. 자체 호스팅 조직 관리 설정은 관리자에게 확인하여 정확한 HTTPS 조회 경로만 검토 후 허용해야 합니다. 미등록 경로 및 알려진 분석/이벤트/메트릭 요청은 차단합니다.
- URL 필터는 **정상적으로 허용된 모델 요청의 내용**까지 분리하지 못합니다. 서비스 측 저장, 조직의 Compliance API/관리자 조회, 동일 요청에 포함된 컨텍스트를 차단하지 않습니다.
- 실행 환경 격리는 임의의 악성 코드가 동일 사용자 권한으로 다른 호스트 IPC·파일·OS 브로커를 사용하는 것까지 막는 보안 샌드박스가 아닙니다. Linux에서는 일반 프로젝트 파일 접근을 유지하기 위해 호스트 파일시스템을 일부 공유하므로 Docker 소켓 등의 별도 호스트 IPC에 유의하세요. WSL2에서는 Windows 실행 파일 실행(interop)을 비활성화해야 합니다.
- 정상 API에 없는 로그인, 업데이트, MCP, 외부 네트워크 도구 등은 실패할 수 있습니다. 이 때문에 전체 도메인이나 모든 HTTP 경로를 허용하지 마세요. 새 버전은 실제 합성 요청으로 검사해야 합니다.
- 보호 CLI에서 모델을 실행하기 전 원본 공급자 명령의 설치/로그인과 OS 지원 상태를 확인하세요. Mac의 기존 `vendor/agy`는 로컬 검증된 바이너리지만 다른 컴퓨터용 소스 패키지에는 담지 않습니다.

## 개발/검증

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m unittest discover -s windows -p test_launcher.py -v
python3 policy.py POST https://chatgpt.com/backend-api/wham/analytics-events/events
python3 policy.py POST https://api.openai.com/v1/responses
```

네트워크 소켓 시험은 루프백 사용 권한이 필요합니다. 외부 서비스에 사용자 데이터나 인증정보를 보내지 않습니다. Linux 전용 통합 검사는 실제 bubblewrap 동작 환경에서 실행하세요.

## 배포

`dist/ai-privacy-filter-cli-v1.8.zip`은 명시적으로 선택된 프로젝트 소스, 테스트, 설치 안내, Windows 래퍼만 포함하는 이식용 ZIP입니다. 로그, 실행 상태, 인증서, 키, 사용자 설정, 클라이언트 바이너리는 포함하지 않습니다. 압축을 푼 대상 컴퓨터에서 해당 OS의 공식 CLI와 의존성을 별도로 설치하세요.

참고: [Claude Code 설정](https://code.claude.com/docs/en/env-vars), [OpenAI Codex 설정](https://learn.chatgpt.com/docs/config-file/config-advanced), [mitmproxy](https://docs.mitmproxy.org/stable/), [bubblewrap](https://github.com/containers/bubblewrap), [WSL 설치](https://learn.microsoft.com/windows/wsl/install).

## MCP·플러그인 호환성

Claude Code의 조직 플러그인·스킬·마켓플레이스·MCP 서버 목록, Codex의 설치·추천·공유 플러그인 카탈로그, Antigravity의 공식 Google 플러그인 JSON 카탈로그에 대해 검증된 GET 조회 경로만 허용합니다. 요청 본문, 프로토콜 업그레이드, 미확인 쿼리와 페이지 토큰은 차단합니다. 외부 MCP 도구는 아래 별도 선택 허용 규칙을 통해서만 사용할 수 있으며, Artifacts 게시, 플러그인 다운로드/설치, 원격 세션, 텔레메트리는 이 조회 규칙으로 허용되지 않습니다. 로컬 stdio MCP는 별도로 차단된 네트워크에 접근하지 않는 한 사용할 수 있습니다.

## MCP 연결 및 도구 탐색

Codex의 공식 커넥터 디렉터리와 메타데이터 조회, hosted MCP의 초기화·도구/리소스/프롬프트 목록·ping·세션 정리만 허용합니다. 실제 `tools/call`, `resources/read`, 프롬프트 본문 조회, 업로드, Artifacts 및 임의 JSON-RPC는 허용하지 않습니다. 디렉터리 페이지 토큰과 앱 ID는 같은 프록시가 공식 서버에서 받은 값만 재사용할 수 있으며 해시만 일시 메모리에 보관합니다. 요청 본문이나 메타데이터는 기록하지 않습니다. Claude와 Antigravity의 로컬 플러그인 및 stdio MCP는 기존 정책대로 사용 가능합니다. 외부 MCP 도구는 해당 서버와 필요한 동작을 개별적으로 검토해야 합니다.

## 외부 MCP 서버 선택 허용

기본 차단 정책은 유지됩니다. 로컬 stdio MCP 자체는 외부 규칙이 필요 없지만 네트워크는 계속 제한됩니다. 신뢰하는 원격 서버의 정확한 **HTTPS Streamable HTTP** 주소를 실제 CLI의 MCP 설정에 먼저 등록한 뒤 아래와 같이 허용하세요. 예시 URL과 도구 이름은 실제 값으로 바꾸세요.

**CLI 자체 등록 예시** (사용할 CLI에 맞게 한 줄 실행):

```sh
claude mcp add --transport http my-mcp https://mcp.example.org/mcp
codex mcp add my-mcp --url https://mcp.example.org/mcp
agy mcp add --type http my-mcp https://mcp.example.org/mcp
```

설정 파일은 같은 사용자로 실행되는 로컬 프로그램이 변경할 수 있으므로, 신뢰할 수 없는 로컬 프로세스에 대한 보안 경계가 아닙니다. 필터의 규칙에는 토큰을 넣지 마세요. Antigravity 실행 파일이 PATH에 없다면 설치된 `agy` 또는 해당 프로젝트의 `vendor/agy`를 이용하세요.

```sh
ai-privacy-filter mcp add https://mcp.example.org/mcp --tool search --tool lookup
ai-privacy-filter mcp list
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool search
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool upload  # 차단
ai-privacy-filter logs claude --summary # 또는 codex / antigravity
ai-privacy-filter mcp remove https://mcp.example.org/mcp --tool lookup
ai-privacy-filter mcp remove https://mcp.example.org/mcp
```

`--tool` 없이 추가하면 초기화와 제한된 목록 조회만 허용합니다. `test`는 실제 서버 접속 없는 오프라인 규칙 검사입니다. 차단 로그에서 목적지를 확인하되 인증정보, 쿼리 또는 개인정보를 규칙에 넣지 마세요. 개인 설정 파일은 `~/.ai-privacy-filter-rules/mcp.json`이며 배포하지 않습니다. 규칙은 세 공급자(중첩/교차 호출 포함)에 적용되고 최상위 보호 세션이 시작될 때 고정됩니다. 변경·삭제 후 기존 세션을 재시작해야 합니다.

**주의:** 허용 도구의 인자는 외부 서버에 전송되고 도구가 원격 데이터를 읽거나 수정할 수 있습니다. 도구 이름 제한은 인자나 응답의 내용을 정제하지 않습니다. 정확한 HTTPS 경로만 지원하고 와일드카드, IP, 사설망, 쿼리, 리디렉션 예외, 공급자 도메인은 허용하지 않습니다. 공급자의 내장 MCP 도구 실행과 텔레메트리는 계속 차단합니다. OAuth 검색/로그인, 기존 SSE 전송, 리소스 읽기, prompts/get, 기타 MCP 메서드, 페이지네이션 및 확장 기능 협상은 지원하지 않습니다. 클라이언트가 프록시를 지원하고 인증이 미리 되어 있어야 하며, 인증 헤더는 필터에서 저장하거나 기록하지 않습니다. 일부 조합은 작동하지 않을 수 있습니다.

## 추가 HTTPS 경로 수동 승인

`mcp add/remove`와 `route add/remove`는 사용자가 별도의 일반 대화형 터미널에서 직접 실행하세요. 정확한 URL, 도구/메서드와 경고를 검토한 후 `APPROVE`를 입력합니다. 비대화형 실행 및 보호된 에이전트의 변경은 거부하며 `--yes`는 없습니다. 에이전트는 명령을 제안할 수 있지만 대신 승인할 수 없습니다. `list`와 `test`는 읽기 전용 오프라인 검사입니다. 변경 후 기존 세션을 모두 재시작하세요. 규칙은 중첩 호출을 포함해 모든 공급자에 공통 적용됩니다.

MCP 선택 허용만으로 부족하다면 먼저 차단 로그와 공식 문서를 확인하세요. 경로 예외는 원래 텔레메트리로 차단된 경우에도 해당 경로에 임의 헤더와 최대 1MiB의 요청 본문을 전송하도록 허용합니다. 위험한 예외이며 개인정보 보호를 보장하지 않습니다. 아래는 예시 주소입니다.

```sh
ai-privacy-filter route add POST https://mcp.example.org/required-endpoint
ai-privacy-filter route add GET https://mcp.example.org/required-callback --allow-query
ai-privacy-filter route list
ai-privacy-filter route test POST https://mcp.example.org/required-endpoint
ai-privacy-filter route remove POST https://mcp.example.org/required-endpoint
```

쿼리는 기본 차단합니다. `--allow-query`는 정확한 메서드/경로에 제한된 길이의 임의 쿼리를 허용하므로 비밀정보가 전송될 수 있습니다. 쿼리 값은 저장하거나 기록하지 않습니다. 와일드카드, 사설망, 직접 연결, raw TCP/UDP, WebSocket 업그레이드는 허용하지 않습니다. 승인된 SSE 응답은 스트리밍할 수 있으나 전체 OAuth/기존 SSE 연결이 동작한다는 보장은 없습니다. 필요한 경로만 개별 검토 후 승인하세요. CLI 원격 제어/클라우드 제한은 유지됩니다. `~/.ai-privacy-filter-rules/routes.json`은 개인 설정이며 기본 비어 있고 배포하지 않습니다.

세션마다 고정 정책 사본을 사용합니다. macOS VM의 호스트 프록시 규칙은 게스트와 분리되고, Linux는 읽기 전용 마운트로 소스와 규칙 사본을 보호합니다. 같은 사용자 권한의 호스트 프로세스나 허용된 API에 보내는 데이터의 내용까지 보호하지는 않습니다.

업데이트: 기존 v1.6 `~/.config/ai-privacy-filter/mcp.json`은 그대로 두되 불러오지 않습니다. 필요한 규칙만 다시 `mcp add`로 검토·승인하세요. 홈 바로 아래 전용 디렉터리를 사용해 중간 설정 디렉터리 변경 위험을 줄였습니다. Linux에서 쓰기 가능한 상위 디렉터리나 다른 파일 경로 별칭, 이미 존재하는 하드링크, 호스트 IPC를 이용한 우회까지 막지는 못합니다.

## 프로젝트 구조 및 v1.8으로 이동

```text
ai-privacy-filter/
├── README.md, pyproject.toml, install.sh
├── enable-filter-path.sh, disable-filter-path.sh, filter_cli.py  # 기존 PATH 호환
├── src/ai_privacy_filter/       # Python 구현
├── tests/                       # 테스트
├── scripts/                     # 실행/중지/로그, 설치·배포·마이그레이션
├── docs/                        # 영어·독일어·타밀어 문서
└── windows/                     # WSL2 설치/실행
```

일반 `ai-privacy-filter`, `claude-filtered`, `codex-filtered`, `agy-filtered` (호환용 `antigravity-filtered`) 명령과 루트의 PATH 활성화 스크립트는 그대로 사용합니다. 개발은 Python src 레이아웃이며, 별도 설치 없이 `python3 scripts/filter_cli.py --help` 또는 `./install.sh`로 실행합니다. `PYTHONPATH=src python3 -m unittest discover -s tests -v`로 테스트하세요. 기존 직접 호출 `start-*.sh`, `stop-*.sh`, `show-*-log.sh`는 `scripts/` 경로로 변경합니다.

v1.7 프로젝트를 업데이트하려면 v1.8 ZIP을 다른 디렉터리에 먼저 풀고 아래 명령을 실행하세요. 먼저 dry-run 결과를 확인하고 모든 보호 세션을 직접 닫은 뒤 `--apply`를 실행합니다. 진행 중인 세션은 자동 종료하지 않습니다.

```sh
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter --apply
```

검증된 v1.7 소스만 비공개 백업하고 이동하며, 알 수 없는 변경 파일이나 충돌은 그대로 두고 중단합니다. 기존 `logs/`, `runtime*/`, `vendor/`, 개인 규칙과 작업 디렉터리는 이동하지 않습니다. 기존 설치 링크는 같은 프로젝트의 알려진 대상만 업데이트합니다. 보고된 백업 경로를 보관하세요. 기존 셸은 `source ~/llm-workspace/ai-privacy-filter/enable-filter-path.sh --cross-provider` 등으로 다시 활성화하세요. 저장소만 수정하려면 `--no-links`를 추가할 수 있습니다. WSL2의 기존 v1.7 설치는 `windows/install.ps1 -Migrate`를 사용합니다.
