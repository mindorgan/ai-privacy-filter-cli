# Windows 설치 및 실행 (WSL2)

[한국어](README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

Windows 네이티브 앱/CLI는 지원하지 않습니다. **Windows의 Ubuntu 또는 Debian WSL2에 Linux용 CLI와 필터를 함께 설치**해 실행합니다. 별도 Linux 네트워크 네임스페이스를 사용하기 때문에 Windows 시스템 전체 방화벽, 인증서 저장소 또는 네트워크 설정을 바꾸지 않습니다. WSL2 자체를 사용할 수 없거나 네트워크 격리 검사가 실패하면 CLI가 실행되지 않습니다. 보호되지 않은 Windows CLI로 자동 전환하지 않습니다.

## 1. WSL2 준비

PowerShell에서:

```powershell
wsl --list --verbose
```

배포판이 없다면 [Microsoft 공식 WSL 설치 안내](https://learn.microsoft.com/windows/wsl/install)에 따라 직접 설치합니다.

```powershell
wsl --install -d Ubuntu
```

필요하면 Windows를 재시작하고 Ubuntu를 실행해 일반 Linux 사용자 계정을 만들고, `wsl --list --verbose`에서 VERSION이 **2**인지 확인하세요. 다른 이름(예: `Ubuntu-24.04`, `Debian`)으로 설치한 경우 아래 명령에 `-Distro` 옵션을 지정합니다. WSL1은 지원하지 않습니다.

## 2. WSL에서 Windows 프로그램 실행(interop) 비활성화

Windows 실행 파일은 Linux 네트워크 격리를 우회할 수 있으므로 해당 WSL 배포판에서 반드시 interop을 끕니다.

Ubuntu/Linux 터미널에서 `sudoedit /etc/wsl.conf`를 실행해 기존 설정을 보존하면서 다음 항목을 설정합니다.

```ini
[interop]
enabled=false
appendWindowsPath=false
```

같은 섹션이 이미 있으면 새로 만들지 말고 기존 항목 값을 바꿉니다. 이 설정은 해당 배포판의 모든 WSL 작업에 영향을 줍니다. 예를 들어 Linux에서 `notepad.exe`, `powershell.exe`, Windows용 VS Code 명령 같은 프로그램을 직접 호출하는 기능이 중단됩니다. 기존 작업에 영향이 걱정되면 전용 WSL2 배포판을 사용하세요.

실행 중인 WSL 작업을 저장하고, Windows PowerShell에서 해당 배포판만 종료했다가 다시 실행합니다.

```powershell
wsl --terminate Ubuntu
wsl -d Ubuntu
```

WSL 전체 재시작이 필요한 경우에는 모든 작업을 먼저 저장한 다음 `wsl --shutdown`을 사용하세요. 설치 스크립트가 이 설정을 쓰거나 WSL을 강제 종료하지는 않습니다.

설정과 재시작 후에도 `Windows interop is still active`가 표시될 수 있습니다. 실제 상태를 Ubuntu 터미널에서 확인하고, 모든 `WSLInterop*` 항목이 비활성 상태여야 합니다. Microsoft의 [세션 단위 비활성화 방법](https://learn.microsoft.com/en-us/windows/wsl/filesystems#disable-interop)을 적용할 수 있습니다. 현재 배포판의 WSL 작업에 영향을 주며 재시작 후에는 다시 상태를 확인해야 합니다. 검사 코드를 제거하거나 우회하지 마세요.

```bash
for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do
  [ -f "$f" ] || continue
  printf '%s: ' "$f"; head -n 1 "$f"
done
sudo sh -c 'for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do [ -f "$f" ] || continue; echo 0 > "$f" || exit 1; done'
```

## 3. 설치

Linux 배포판 안에서 Python 3.9 이상, bubblewrap, uv, 그리고 사용할 **Linux용** Claude Code/Codex/Antigravity CLI가 필요합니다. uv는 [공식 설치 방법](https://docs.astral.sh/uv/getting-started/installation/)으로 설치하세요. AI 공급자의 공식 문서에서 각 Linux CLI를 설치하세요. 로그인은 5절에서 설명합니다. Windows용 실행 파일은 대신 사용할 수 없습니다.

Ubuntu 터미널에서 필요한 CLI만 공식 설치합니다. 처음에는 Windows용 uv/CLI가 아니라 WSL 내부에 설치해야 합니다.

```bash
sudo apt-get update
sudo apt-get install -y curl ca-certificates
curl -LsSf https://astral.sh/uv/install.sh | sh
# Install only the desired CLI(s):
curl -fsSL https://claude.ai/install.sh | bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
curl -fsSL https://antigravity.google/cli/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"
```

[uv](https://docs.astral.sh/uv/getting-started/installation/) · [Claude](https://code.claude.com/docs/en/setup) · [Codex](https://github.com/openai/codex#quickstart) · [Antigravity](https://antigravity.google/docs/getting-started/?tab=cli)

필터 프로젝트를 Windows의 일반 로컬 드라이브에 풀어 둡니다. PowerShell에서 프로젝트 폴더로 이동한 후:

```powershell
.\windows\install.ps1 -Distro Ubuntu
```

Python이나 bubblewrap 등 기본 Linux 패키지가 아직 없다면 명시적으로:

```powershell
.\windows\install.ps1 -Distro Ubuntu -InstallPrerequisites
```

이 옵션을 사용했을 때만 Linux의 `sudo apt-get`을 실행하며, Linux 사용자 암호가 필요할 수 있습니다. Windows 기능/WSL을 자동 설치하거나 시스템 인증서, 방화벽을 변경하지 않습니다. 스크립트 실행 정책 때문에 파일 실행이 차단되면 파일을 검토한 후 실행하거나 해당 조직의 정책에 따라 Linux 터미널에서 설치하세요. Windows 실행 정책을 전역으로 변경할 필요는 없습니다.

설치 위치는 WSL 배포판의 `~/.local/share/ai-privacy-filter`입니다. 배포 전 소스 목록에 명시된 파일만 Linux 홈으로 복사하며 **기존 Mac의 로그, 세션, 키, 인증서, 실행 파일, vendor 디렉터리, runtime 데이터는 복사하지 않습니다.** 설치 실패 후 같은 패키지로 다시 실행해도 됩니다. 기존 설치와 소스가 다르면 덮어쓰지 않고 중단합니다. 업그레이드 시 먼저 보호 세션을 모두 종료하고 기존 설치 폴더를 백업 이름으로 옮긴 다음 설치하세요.

검사까지 한 번에 실행하고 싶다면 `-Check`를 추가할 수 있습니다. 설치 후에도 실제 CLI가 시작할 때는 네트워크 격리 및 프록시 검사에 실패하면 종료됩니다.

## 4. 실행 및 기록 보기

Linux 프로젝트가 홈의 `~/my-project`에 있을 때 PowerShell에서:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider codex -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider antigravity -WorkingDirectory '~/my-project'
```

CLI 인자는 명시적인 배열로 전달합니다.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -ArgumentList @('--resume')
.\windows\run.ps1 -Distro Ubuntu -Provider codex -ArgumentList @('resume','--last')
```

`-WorkingDirectory`는 Linux 경로로 지정하며 기본은 WSL 사용자의 홈입니다. Windows의 현재 폴더로 자동 전환되지 않습니다. 프로젝트도 WSL Linux 홈에 두는 것이 권장됩니다. Linux 터미널에서 직접 `claude-filtered`, `codex-filtered`, `agy-filtered`를 실행할 수도 있습니다. `antigravity-filtered`는 기존 호환 명령입니다.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action check -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider claude -ArgumentList @('--summary')
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex -ArgumentList @('--follow')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider all
```

동시에 여러 CLI 세션을 실행할 수 있습니다. 각각 독립적인 프록시 포트, 임시 인증서, 정책 사본을 사용합니다. 상태 확인 및 특정 세션만 종료:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action status -Provider all
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude -ArgumentList @('SESSION_ID')
```

WSL Linux 셸에서 일반 명령 이름으로 필터를 사용하려면 `source ~/.local/share/ai-privacy-filter/enable-filter-path.sh`를 실행하고, 원래 상태로 돌아가려면 `source ~/.local/share/ai-privacy-filter/disable-filter-path.sh`를 실행하세요. 이 설정은 현재 셸과 자식 프로세스에만 적용되며 Windows 네이티브 CLI나 절대경로 호출에는 적용되지 않습니다.

중지 명령은 필터가 감독하는 CLI 세션을 종료하는 용도입니다. 일반 Windows 앱이나 WSL 전체를 종료하지 않습니다. 프록시 차단 로그는 Linux 설치 환경에 보관됩니다.

WSL Linux 셸에서 다른 CLI를 중첩 호출해야 한다면 `source ~/.local/share/ai-privacy-filter/enable-filter-path.sh --cross-provider`를 명시적으로 사용하세요. PowerShell에서 일회성으로 실행할 때는 `-Action run -Provider claude -ArgumentList @('--privacy-cross-provider')`를 전달할 수 있습니다. 이 선택은 세 공급자의 일반 API 허용 목록을 합치므로 공급자 간 경계를 넓히지만 분석 및 미등록 경로는 계속 차단합니다.

WSL의 Bash/Zsh 시작 파일에서도 `--quiet`를 추가할 수 있습니다. 정상 안내만 생략하며 오류와 보호 정책은 그대로 유지됩니다.

## 5. 첫 로그인과 오류 대응

각 CLI는 먼저 보호 상태에서 로그인해 보세요. 브라우저 자동 실행이 안 되면 표시된 인증 URL을 Windows 브라우저에서 직접 열고, 코드는 공유하지 마세요.

- **Claude:** `claude-filtered`의 최초 연결 확인에서 관찰된 `GET https://api.anthropic.com/api/hello` 및 `GET https://platform.claude.com/v1/oauth/hello`는 v1.8.1부터 정확한 경로, GET, 본문·쿼리 없음으로 기본 허용합니다. 과거 수동 예외를 추가했다면 아래 명령을 일반 Ubuntu 터미널에서 실행해 각각 `APPROVE`로 제거하고 세션을 재시작하세요.
- **Codex:** 보호 상태 Device Code 로그인에서 최초 요청이 차단됐고, 두 인증 경로를 수동 허용해도 브라우저 성공 뒤 CLI가 완료되지 않았습니다. 정확한 원인은 미확인입니다. Device Code 활성화 여부를 ChatGPT 보안 설정 또는 조직 관리자 정책에서 확인하세요. 일반 Ubuntu 셸에서 아래 로그인 전용 명령을 수동 실행하는 방법은 시험에서 성공했지만 그 로그인 통신은 보호되지 않습니다. 필터를 끈 채로 대화하지 마세요. 두 Device Code POST 경로는 기본 허용하지 않습니다.
- **Antigravity:** `agy login --help`로 옵션을 확인한 뒤 `agy-filtered login --no-browser`를 사용하고, 인증 후 `agy-filtered`로 대화를 시작하세요. 사용자 시험에서 동작한다고 보고했습니다.

이전 수동 Claude 예외 제거 (해당 예외가 있는 경우에만):

```bash
ai-privacy-filter route remove GET https://api.anthropic.com/api/hello
ai-privacy-filter route remove GET https://platform.claude.com/v1/oauth/hello
```

Codex 최초 인증 문제 시 수동 로그인 (보호되지 않는 단계):

```bash
# Ensure this shell is not using the filter PATH shims:
source ~/.local/share/ai-privacy-filter/disable-filter-path.sh
codex login --device-auth
codex-filtered
```

이전 테스트에서 Codex Device Code 예외를 추가한 경우 필요 없으면 아래 두 경로도 같은 방식으로 제거합니다. 모든 세션을 재시작해야 적용됩니다.

```bash
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/usercode
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/token
```

403 등 오류가 발생하면 해당 CLI의 차단 로그에서 실제 요청을 확인하세요. 미등록 경로를 무조건 허용하거나 전체 필터를 해제하지 마세요.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex
```

2027-01-01 Ubuntu WSL2 실기기 시험: 설치 및 격리 자체 검사 통과, Claude Code 2.1.358 연결 확인 예외 적용 후 사용 가능 보고, Codex 일반 로그인 후 보호 대화 성공 보고, Antigravity 사용 성공 보고. WSL 전체 재시작 후 지속성, 보호된 Codex 최초 로그인, 본 업데이트의 실제 Windows 재시험은 미확인입니다. 자체 검사 로그는 합성 요청이므로 실제 분석 전송과 구분하세요.

## 제한 사항

- Windows 네이티브 CLI 및 데스크톱 앱은 이 필터의 보호 대상이 아닙니다.
- WSL2의 커널, 배포판 및 user namespace 지원 여부에 따라 bubblewrap이 동작하지 않을 수 있습니다. 격리 실패 시 보호되지 않은 실행을 시도하지 마세요.
- 필터는 허용 목록 외의 HTTP(S) 경로와 직접 연결을 차단하려는 장치이지, 정상 모델 요청에 포함된 정보 또는 서비스 측 보관/조직 감사 기록을 삭제하거나 차단하는 장치가 아닙니다.
- Ubuntu WSL2에서 실제 실행 시험은 확인했지만 모든 Windows/WSL 배포판 조합을 보장하지 않습니다. 위 시험 결과 및 미확인 항목을 참조하세요.
