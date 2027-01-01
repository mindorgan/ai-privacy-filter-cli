# Windows-இல் நிறுவுவதும் இயக்குவதும் (WSL2)

[한국어](README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md) · [முதன்மை வழிகாட்டி](../docs/README.ta.md)

Windows native app/CLI-க்கு ஆதரவு இல்லை. **Windows-இல் உள்ள Ubuntu அல்லது Debian WSL2 சூழலில் Linux CLI-யையும் filter-ஐயும் சேர்த்து நிறுவி** இயக்க வேண்டும். தனி Linux network namespace பயன்படுத்தப்படுவதால் Windows முழுவதற்குமான firewall, certificate store அல்லது network settings மாற்றப்படுவதில்லை. WSL2-ஐப் பயன்படுத்த முடியாவிட்டாலோ network isolation சோதனை தோல்வியடைந்தாலோ CLI தொடங்காது. பாதுகாப்பற்ற Windows CLI-க்கு தானாக மாறாது.

## 1. WSL2 தயார் செய்தல்

PowerShell-இல்:

```powershell
wsl --list --verbose
```

எந்த Linux distribution-உம் நிறுவப்படவில்லை என்றால் [Microsoft-ன் அதிகாரப்பூர்வ WSL நிறுவல் வழிகாட்டியின்படி](https://learn.microsoft.com/windows/wsl/install) நீங்களே நிறுவவும்.

```powershell
wsl --install -d Ubuntu
```

தேவைப்பட்டால் Windows-ஐ மறுதொடக்கம் செய்யவும். Ubuntu-ஐத் திறந்து ஒரு வழக்கமான Linux பயனர் account-ஐ உருவாக்கவும். `wsl --list --verbose` கட்டளையின் வெளியீட்டில் VERSION **2** என உள்ளதா என்பதைச் சரிபார்க்கவும். வேறு பெயரில் (எ.கா. `Ubuntu-24.04`, `Debian`) நிறுவியிருந்தால் கீழே உள்ள கட்டளைகளில் `-Distro` option-இல் அந்தப் பெயரைக் குறிப்பிடவும். WSL1 ஆதரிக்கப்படவில்லை.

## 2. WSL-இல் இருந்து Windows program இயக்கும் வசதியை (interop) முடக்குதல்

Windows executable-கள் Linux network isolation-ஐத் தவிர்த்துச் செல்லக்கூடும். எனவே பயன்படுத்தும் WSL distribution-இல் interop வசதியைக் கட்டாயம் முடக்க வேண்டும்.

Ubuntu/Linux terminal-இல் `sudoedit /etc/wsl.conf` கட்டளையை இயக்கி, ஏற்கெனவே உள்ள அமைப்புகளைப் பாதுகாத்தபடி கீழ்க்கண்டவற்றைச் சேர்க்கவும்:

```ini
[interop]
enabled=false
appendWindowsPath=false
```

இதே section ஏற்கெனவே இருந்தால் புதிதாக உருவாக்காமல் இருக்கும் value-களை மாற்றவும். இந்த அமைப்புகள் அந்த distribution-இன் எல்லா WSL வேலைகளையும் பாதிக்கும். உதாரணமாக, Linux-இல் இருந்து `notepad.exe`, `powershell.exe`, Windows VS Code கட்டளை போன்ற program-களை நேரடியாக அழைக்க முடியாது. ஏற்கெனவே செய்யும் வேலைகளுக்கு இது பாதிப்பாக இருந்தால் அதற்கென்று ஒரு தனி WSL2 distribution-ஐப் பயன்படுத்தலாம்.

தொடர்ந்து இயங்கும் WSL வேலைகளைச் சேமித்து விட்டு, Windows PowerShell-இல் அந்த distribution-ஐ மட்டும் நிறுத்தி மீண்டும் தொடங்கவும்.

```powershell
wsl --terminate Ubuntu
wsl -d Ubuntu
```

WSL முழுவதையும் மறுதொடக்கம் செய்ய வேண்டியிருந்தால், எல்லா வேலைகளையும் முதலில் சேமித்த பின் `wsl --shutdown` கட்டளையைப் பயன்படுத்தவும். Install script இந்த அமைப்புகளைத் தானாக எழுதாது; WSL-ஐ வலுக்கட்டாயமாக நிறுத்தவும் செய்யாது.

அமைப்பை மாற்றி restart செய்த பிறகும் `Windows interop is still active` என்ற பிழை வந்தால் Ubuntu-வில் உண்மையான நிலையைச் சரிபார்க்கவும். அனைத்து `WSLInterop*` பதிவுகளும் முடக்கப்பட்டிருக்க வேண்டும். [Microsoft-ன் session-level முறை](https://learn.microsoft.com/en-us/windows/wsl/filesystems#disable-interop) பயன்படுத்தலாம். இது WSL பணிகளைப் பாதிக்கும்; restart செய்ததும் மீண்டும் சரிபார்க்கவும். பாதுகாப்புச் சோதனையைத் தவிர்க்க வேண்டாம்.

```bash
for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do
  [ -f "$f" ] || continue
  printf '%s: ' "$f"; head -n 1 "$f"
done
sudo sh -c 'for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do [ -f "$f" ] || continue; echo 0 > "$f" || exit 1; done'
```

## 3. நிறுவல்

Linux distribution-க்குள் Python 3.9 அல்லது அதற்கு மேற்பட்ட version, bubblewrap, uv மற்றும் பயன்படுத்தவிருக்கும் Claude Code/Codex/Antigravity-ன் **Linux CLI** தேவை. uv-ஐ அதன் [அதிகாரப்பூர்வ நிறுவல் முறையின்படி](https://docs.astral.sh/uv/getting-started/installation/) நிறுவவும். AI வழங்குநர்களின் அதிகாரப்பூர்வ வழிகாட்டிகளைப் பின்பற்றி அந்தந்த Linux CLI-ஐ நிறுவி login செய்யவும். மாற்றாக Windows executable-ஐ பயன்படுத்த முடியாது.

Ubuntu-வில் தேவையான அதிகாரப்பூர்வ Linux CLI-களை மட்டும் நிறுவவும். Windows-இல் நிறுவிய uv மற்றும் CLI-களை WSL-இல் பதிலாகப் பயன்படுத்த முடியாது.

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

Filter project ZIP-ஐ Windows-ன் ஒரு வழக்கமான local drive-இல் பிரித்தெடுக்கவும். PowerShell-இல் project folder-க்குச் சென்று:

```powershell
.\windows\install.ps1 -Distro Ubuntu
```

Python, bubblewrap போன்ற அடிப்படை Linux package-கள் இன்னும் நிறுவப்படவில்லை என்றால், இந்த option-ஐ வெளிப்படையாகக் கொடுக்கவும்:

```powershell
.\windows\install.ps1 -Distro Ubuntu -InstallPrerequisites
```

இந்த option பயன்படுத்தப்பட்டால் மட்டுமே Linux-இல் `sudo apt-get` இயங்கும்; Linux பயனர் password தேவைப்படலாம். Windows features/WSL-ஐ தானாக நிறுவாது; system certificate அல்லது firewall-ஐ மாற்றாது. PowerShell execution policy காரணமாக script-ஐ இயக்க முடியாவிட்டால், file-ஐப் பரிசீலித்த பிறகு இயக்கவும் அல்லது நிறுவனக் கொள்கையின் படி Linux terminal-இல் நிறுவவும். Windows முழுவதற்குமான execution policy-ஐ மாற்ற வேண்டியதில்லை.

நிறுவல் இடம்: WSL distribution-ன் `~/.local/share/ai-privacy-filter`. வெளியீட்டுக்காகக் குறிப்பிட்ட source files மட்டுமே Linux home-க்கு நகலெடுக்கப்படும். **ஏற்கெனவே உள்ள Mac logs, sessions, keys, certificates, executables, vendor directory மற்றும் runtime data ஆகியவை நகலெடுக்கப்படுவதில்லை.** நிறுவல் தோல்வியடைந்தால் அதே package கொண்டு மீண்டும் முயலலாம். ஏற்கெனவே நிறுவியதிலிருந்து source files வேறுபட்டால் அவற்றை மேலெழுதாமல் நிறுத்திக்கொள்ளும். Upgrade செய்வதற்கு முன் பாதுகாப்பான sessions அனைத்தையும் நிறுத்திவிட்டு, முந்தைய install folder-க்கு backup பெயர் கொடுத்து வேறு இடத்தில் வைத்த பிறகு நிறுவவும்.

நிறுவலுடன் சேர்த்துச் சோதனைகளையும் இயக்க `-Check` option-ஐச் சேர்க்கலாம். நிறுவிய பிறகும், ஒவ்வொரு முறை CLI தொடங்கும்போதும் network isolation அல்லது proxy சோதனை தோல்வியடைந்தால் அது தொடங்காது.

## 4. இயக்குதல் மற்றும் பதிவுகளைப் பார்ப்பது

Linux project, home folder-இன் `~/my-project` பாதையில் இருக்கும்போது PowerShell-இல்:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider codex -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider antigravity -WorkingDirectory '~/my-project'
```

CLI arguments-ஐ explicit array ஆக அனுப்பவும்.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -ArgumentList @('--resume')
.\windows\run.ps1 -Distro Ubuntu -Provider codex -ArgumentList @('resume','--last')
```

`-WorkingDirectory`-ஐ Linux path ஆகக் குறிப்பிட வேண்டும்; குறிப்பிடாவிட்டால் WSL பயனரின் home folder பயன்படுத்தப்படும். Windows-ன் தற்போதைய folder-க்கு தானாக மாறாது. Project-ஐயும் WSL Linux home-இல் வைத்திருப்பது பரிந்துரைக்கப்படுகிறது. Linux terminal-இல் `claude-filtered`, `codex-filtered`, `agy-filtered` கட்டளைகளை நேரடியாகவும் இயக்கலாம். முந்தைய `antigravity-filtered` கட்டளையும் அதே பாதுகாப்புடன் alias ஆகச் செயல்படும்.

தற்போதைய WSL Linux shell-இல் வழக்கமான `claude`, `codex`, `agy` கட்டளைகளையே filter wrapper வழியாக இயக்க விரும்பினால், Linux shell-இலிருந்து (PowerShell-இல் அல்ல) பின்வரும் கட்டளையைப் பயன்படுத்தலாம்:

```sh
source "$HOME/.local/share/ai-privacy-filter/enable-filter-path.sh"
```

அதே shell-இல் மாற்றத்தை நீக்க (எடுத்துக்காட்டாக login அல்லது update-க்கு முன்):

```sh
source "$HOME/.local/share/ai-privacy-filter/disable-filter-path.sh"
```

இது தற்போதைய shell மற்றும் அதிலிருந்து தொடங்கும் script-களின் PATH-ஐ மட்டுமே பாதிக்கும். Start-up அல்லது configuration file-கள் மாற்றப்படாது. முழுமையான பாதை (absolute path) மூலம் அழைக்கும் Linux executable-கள் மாறாது; filter தோல்வியடைந்தால் பாதுகாப்பற்ற CLI-க்கு தானாக மாறாது.

பல sessions-ஐ இயக்க முடியும்; ஒவ்வொன்றுக்கும் தனிப்பட்ட தற்காலிக localhost port, CA/certificate மற்றும் URL கொள்கையின் நகல் (policy snapshot) இருக்கும். Sessions அதிகரிக்கும்போது CPU/RAM போன்ற வளங்களின் தேவையும் அதிகரிக்கும்.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action check -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action status -Provider all
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude -ArgumentList @('SESSION_ID')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider claude -ArgumentList @('--summary')
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex -ArgumentList @('--follow')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider all
```

Status கட்டளை session ID-களைக் காட்டும். `SESSION_ID`-க்குப் பதிலாக status காட்டிய ID-ஐக் குறிப்பிடினால் அந்த session மட்டும் நிறுத்தப்படும்; வழங்குநரை மட்டும் குறிப்பிட்டால் அந்த வழங்குநரின் பாதுகாப்பான sessions அனைத்தும் நிறுத்தப்படும். `-Action stop -Provider all` கட்டளை தொடங்கும் தருணத்தில் இயங்கும் sessions அனைத்தையும் நிறுத்தும். Stop கட்டளை filter கண்காணிக்கும் CLI session-களை மட்டுமே நிறுத்துவதற்கானது. வழக்கமான Windows செயலிகளையோ WSL முழுவதையுமோ நிறுத்தாது. Proxy தடை செய்த கோரிக்கைகளின் logs Linux நிறுவல் சூழலில் சேமிக்கப்படும்.

WSL Linux shell-இல் வேறு வழங்குநரை உள்ளிருந்து அழைக்க வேண்டுமெனில், `source ~/.local/share/ai-privacy-filter/enable-filter-path.sh --cross-provider` என்பதை வெளிப்படையாகப் பயன்படுத்தவும். ஒருமுறை PowerShell வழியாக இயக்க `-Action run -Provider claude -ArgumentList @('--privacy-cross-provider')` வழங்கவும். மூன்று வழங்குநர்களின் வழக்கமான API அனுமதிப் பட்டியல்கள் இணைக்கப்படுவதால் வழங்குநர் எல்லை விரிவடைகிறது; analytics மற்றும் பட்டியலில் இல்லாத வழிகள் தொடர்ந்து தடுக்கப்படும்.

WSL Bash/Zsh தொடக்கக் கோப்புகளிலும் `--quiet` சேர்க்கலாம்; வெற்றி அறிவிப்புகள் மட்டும் மறைக்கப்படும். பிழைகளும் பாதுகாப்புக் கொள்கையும் மாறாது.

## 5. முதல் login மற்றும் பிழைத் தீர்வு

முதலில் பாதுகாப்புடன் login செய்ய முயலவும். Browser தானாகத் திறக்காவிட்டால் காட்டப்படும் URL-ஐ Windows browser-இல் திறக்கவும்; code-ஐ யாருடனும் பகிர வேண்டாம்.

- **Claude:** முதல் இணைப்புச் சோதனையில் கண்ட `GET https://api.anthropic.com/api/hello`, `GET https://platform.claude.com/v1/oauth/hello` ஆகியவை v1.8.1 முதல் சரியான பாதையில் GET மட்டும், query/body இல்லாமல் அனுமதிக்கப்படும். முன்பு manual exception சேர்த்திருந்தால் கீழே உள்ள கட்டளைகளை சாதாரண Ubuntu terminal-இல் இயக்கி `APPROVE` கொடுத்து நீக்கவும்; session-களை restart செய்யவும்.
- **Codex:** filter உடன் Device Code login-இல் இரண்டு authentication பாதைகளையும் அனுமதித்த பிறகும் browser வெற்றி பெற்றபின் CLI login முடியவில்லை. காரணம் உறுதிப்படுத்தப்படவில்லை. ChatGPT Security settings அல்லது நிறுவன policy-யைச் சரிபார்க்கவும். கீழே உள்ள சாதாரண login வெற்றி பெற்றது; அந்த login traffic பாதுகாக்கப்படாது. பின்னர் filter உடன் மட்டும் உரையாடவும். இரண்டு Device Code POST பாதைகளும் இயல்பாகத் தடுக்கப்படும்.
- **Antigravity:** `agy login --help` பார்க்கவும்; `agy-filtered login --no-browser` மூலம் உள்நுழைந்து `agy-filtered` மூலம் உரையாடவும். பயனர் வெற்றியென தெரிவித்தார்.

முன்னர் Claude manual exception சேர்த்திருந்தால் மட்டும் நீக்கவும்:

```bash
ai-privacy-filter route remove GET https://api.anthropic.com/api/hello
ai-privacy-filter route remove GET https://platform.claude.com/v1/oauth/hello
```

முதல் Codex login தோல்வியுற்றால் மட்டும் சாதாரண login (பாதுகாப்பற்ற படி):

```bash
# Ensure this shell is not using the filter PATH shims:
source ~/.local/share/ai-privacy-filter/disable-filter-path.sh
codex login --device-auth
codex-filtered
```

முன்னர் Codex Device Code exception சேர்த்திருந்தால் தேவையில்லாதபோது நீக்கவும். பாதிக்கப்பட்ட session-களை மீண்டும் தொடங்கவும்.

```bash
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/usercode
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/token
```

403 அல்லது பிற பிழை வந்தால் தடுக்கப்பட்ட கோரிக்கைகளின் log பார்க்கவும்; தெரியாத பாதைகளைச் சரிபார்க்காமல் அனுமதிக்கவோ filter முழுவதையும் நிறுத்தவோ வேண்டாம்.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex
```

2027-01-01 உண்மையான Ubuntu WSL2 சோதனை: நிறுவல் மற்றும் isolation self-test வெற்றி. Claude Code 2.1.358 இணைப்பு exception-களுக்குப் பின் இயங்கியது; சாதாரண login-க்குப் பின் பாதுகாக்கப்பட்ட Codex உரையாடலும் Antigravity-யும் வெற்றி என பயனர் தெரிவித்தார். WSL முழு restart-க்குப் பின் நிலை, பாதுகாக்கப்பட்ட முதல் Codex login, இந்த update-ன் Windows மறுசோதனை இன்னும் உறுதிப்படுத்தப்படவில்லை. Self-test log என்பது synthetic request; உண்மையான analytics கோரிக்கை அல்ல.

## கட்டுப்பாடுகள்

- Windows native CLI மற்றும் desktop app-கள் இந்த filter-ன் பாதுகாப்பு வரம்பில் இல்லை.
- WSL2-ன் kernel, Linux distribution மற்றும் user namespace ஆதரவைப் பொறுத்து bubblewrap வேலை செய்யாமல் போகலாம். தனிமைப்படுத்தல் தோல்வியடைந்தால் பாதுகாப்பற்ற முறையில் CLI இயக்க முயல வேண்டாம்.
- அனுமதிப் பட்டியலில் இல்லாத HTTP(S) பாதைகளையும் நேரடி இணைப்புகளையும் தடுப்பதே இந்த filter-ன் நோக்கம்; முறையாக அனுமதிக்கப்பட்ட model request-இன் உள்ளடக்கத்தையோ சேவை தரப்பில் தகவல் சேமித்தலையோ நிறுவன audit logs-ஐயோ இது அழிக்காது அல்லது தடுக்காது.
- மேலே குறிப்பிடப்பட்ட ஒரு உண்மையான Ubuntu WSL2 சோதனை வெற்றியடைந்தது; மற்ற Windows/WSL அமைப்புகளுக்கு உத்தரவாதம் இல்லை.
