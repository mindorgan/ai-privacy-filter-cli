# AI Privacy Filter — CLI மட்டும்

[한국어](../README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

Claude Code, OpenAI Codex, Google Antigravity CLI ஆகியவற்றின் HTTPS கோரிக்கைகளை இயல்பாகவே மறுத்து (default deny), மாடல் மற்றும் API செயல்பாடுகளுக்குத் தேவையான பாதைகளை மட்டுமே அனுமதிக்கும் ஒரு உள்ளூர் வடிகட்டி (local filter). டெஸ்க்டாப் மற்றும் இணையச் செயலிகள் பாதுகாக்கப்படுவதில்லை.

Arch Linux-இல் proxy/network isolation self-tests மற்றும் synthetic nested CLI அழைப்புகள் வெற்றியடைந்தன. Windows Ubuntu WSL2-இல் மூன்று CLI-களில் உரையாடல் வெற்றியடைந்ததாக பயனர் தெரிவித்தார்; login வரம்புகள் கீழே உள்ளன.

**macOS v1.9:** முந்தைய வெளிப்புற Seatbelt sandbox, Codex-ன் உள்ளமைந்த sandbox உடன் முரண்பட்டது. இப்போது வெளிப்புற network interface இல்லாத Linux VM பயன்படுத்தப்படுகிறது; HTTPS filter மாறவில்லை. VM-க்கு 4 GiB RAM, 2 vCPU, sparse 20 GiB disk தேவை. Linux/WSL2 தொடர்ந்து bubblewrap பயன்படுத்துகின்றன.

[Mac VM வழிகாட்டி](../macos_vm/README.md)

PATH activation செய்தால் `claude0`, `codex0`, `agy0` ஆகியவையும் உருவாகும். தனியாக நிறுவப்பட்ட host CLI-ஐ **privacy filter அல்லது VM இல்லாமல்** இவை நேரடியாக இயக்கும். பாதுகாப்பான இயக்கத்திற்கு `claude`, `codex`, `agy` பயன்படுத்தவும். ஏற்கனவே பாதுகாக்கப்பட்ட parent process-இலிருந்து 0 aliases இயக்கப்படாது.

## ஆதரிக்கப்படும் இயக்க முறைமைகள்

| OS | தனிமைப்படுத்தும் முறை | சோதனை நிலை |
|---|---|---|
| macOS (Apple Silicon) | வெளிப்புற network interface இல்லாத Linux VM | Seatbelt sandbox முரண்பாடு தீர்க்கப்பட்டது; மூன்று CLI பதில்கள், project sharing, loopback SSH மற்றும் proxy blocking சரிபார்க்கப்பட்டன |
| Linux | bubblewrap network namespace + தனிப்பட்ட UNIX socket relay | Arch Linux-இல் மூன்று வழங்குநர்களுக்குமான proxy மற்றும் network isolation சுயசோதனைகள் வெற்றியடைந்தன; உண்மையான மாடல் உரையாடல் இன்னும் உறுதிப்படுத்தப்படவில்லை. நிறுவன நிர்வாக அமைப்புகளுக்கான கோரிக்கைகளையும் அனுமதிக்கும் வகையில் திருத்தப்பட்டுள்ளது |
| Windows | WSL2-இல் Linux CLI இயக்குதல் | Ubuntu WSL2 நிறுவல் மற்றும் isolation சோதனை வெற்றி; மூன்று CLI-களிலும் உரையாடல் வெற்றியென பயனர் தெரிவித்தார் (முதல் login வரம்புகள் Windows வழிகாட்டியில்) |

Windows-க்கான native executable-கள் ஆதரிக்கப்படவில்லை. WSL2 வழியாகப் பயன்படுத்த [Windows நிறுவல் வழிகாட்டியைப்](../windows/README.ta.md) பார்க்கவும். தனிமைப்படுத்தல் அல்லது proxy சோதனை தோல்வியடைந்தால், பாதுகாப்பற்ற CLI-ஐ மாற்றாகத் தானாக இயக்காது.

### தேவையான கருவிகள்

- Python 3.9+, curl, uv/uvx. Proxy-க்குத் தேவையான Python 3.12 மற்றும் mitmproxy 12.3.2 ஆகியவற்றை uvx அமைக்கும். முதல் முறை இயக்கும்போது தேவையான software dependencies பதிவிறக்கப்படலாம்.
- macOS: Apple Silicon, Virtualization SDK கொண்ட Xcode tools, Python 3.12. [Mac VM வழிகாட்டி](../macos_vm/README.md).
- Linux/WSL2: சமீபத்திய bubblewrap (bwrap; `--disable-userns` ஆதரவு தேவை), சிறப்பு நிர்வாக அனுமதி இல்லாத பயனர்களுக்கான user namespaces-ஐ அனுமதிக்கும் kernel. Linux distribution-ன் கொள்கை இதை மறுத்தால் பாதுகாப்புடன் CLI இயக்கப்படாது.
- பயன்படுத்தவிருக்கும் அதிகாரப்பூர்வ CLI-ஐ **அந்தந்த இயக்க முறைமையிலேயே** நிறுவவும்; முதலில் பாதுகாப்புடன் உள்நுழைய முயலவும். Mac-லிருந்து நகலெடுத்த executable, authentication token அல்லது session-ஐ பயன்படுத்த வேண்டாம். பாதுகாப்பு முறையில் உள்நுழைவு, மீண்டும் உள்நுழைவு அல்லது update சம்பந்தப்பட்ட சில கோரிக்கைகள் மறுக்கப்படலாம்.

## நிறுவல்

புதுப்பிப்பதற்கு முன் ஏற்கெனவே இயங்கும் பாதுகாப்பான sessions அனைத்தையும் `./scripts/stop-filter.sh` கட்டளையால் நிறுத்தவும்.

Mac/Homebrew சூழலுக்கான உதாரணம்:

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
bash install.sh --workspace-root "$HOME/projects"
```

Ubuntu/Debian சூழலுக்கான உதாரணம் (uv நிறுவலுக்கு அதிகாரப்பூர்வ வழிகாட்டியைப் பின்பற்றவும்):

```sh
sudo apt-get update
sudo apt-get install python3 python3-venv curl ca-certificates bubblewrap
# uv는 공식 설치 안내를 참조
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh
```

Arch Linux சூழலுக்கான உதாரணம்:

```sh
sudo pacman -Syu --needed python curl bubblewrap uv
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh --check
```

`pacman -Syu` கணினியின் எல்லா package-களையும் update செய்யும். முக்கிய வேலைகள் எதுவும் இயங்காத பராமரிப்பு நேரத்தில் (maintenance window) இதைச் செய்யவும்; தேவைப்பட்டால் update-க்குப் பிறகு கணினியை மறுதொடக்கம் செய்யவும்.

uv நிறுவல்: https://docs.astral.sh/uv/getting-started/installation/

Install script, திட்டம் தற்போது உள்ள இடத்திலேயே அதை வைத்துக்கொண்டு `~/.local/bin`-இல் CLI இணைப்புகளை மட்டும் உருவாக்கும். வேறு binary-களை மேலெழுதாது; shell அல்லது கணினி அமைப்புகளை மாற்றாது. தேவைப்பட்டால் PATH-இல் `$HOME/.local/bin`-ஐ சேர்க்கவும். நிறுவிய பின் project folder-ஐ அதே இடத்தில் வைத்திருக்கவும். `./install.sh --check` என்ற கட்டளை நிறுவிய பின் மூன்று வழங்குநர்களுக்குமான network சோதனைகளையும் இயக்கும்.

### இயக்குவதற்கு முன் சோதனை

```sh
ai-privacy-filter check claude
ai-privacy-filter check codex
ai-privacy-filter check antigravity
```

மாடல் account அல்லது உண்மையான உரையாடல் எதுவும் இல்லாமலேயே பின்வருவன சோதிக்கப்படும்: தனி network isolation, நேரடி TCP/UDP இணைப்புகள் தடுக்கப்படுதல், உள்ளூர் proxy-ஐ அணுக முடிதல், அறியப்படாத HTTPS இலக்குகள் மற்றும் தெரிந்த analytics பாதைகளுக்கு 403 பதில் கிடைத்தல். **ஒவ்வொரு முறையும் பாதுகாப்புடன் இயக்கும்போது இந்தச் சோதனைகள் வெற்றியடைந்தால் மட்டுமே மாடலின் CLI தொடங்கும்.** சோதனைக்காக மறுக்கப்பட்ட கோரிக்கைகளும் log-இல் இருக்கலாம்; அவை உண்மையில் app தகவல் அனுப்ப முயன்றதைக் குறிக்காது.

### பயன்பாடு

நீங்கள் பயன்படுத்த விரும்பும் project folder-இல்:

```sh
claude-filtered
claude-filtered --resume
codex-filtered
codex-filtered resume --last
agy-filtered
agy-filtered -c
```

முந்தைய `antigravity-filtered` அதே பாதுகாப்புடன் alias ஆகத் தொடர்ந்து செயல்படும். `agy-filter-log`, `agy-filter-stop` ஆகியவையும் கிடைக்கும்.

முதலில் filter உடன் login முயலவும். Claude-ன் இணைப்பு சோதனைக்கான இரண்டு GET பாதைகள் இப்பதிப்பில் query அல்லது body இல்லாமல் இயல்பாக அனுமதிக்கப்படுகின்றன. Windows சோதனையில் Codex Device Code login filter உடன் முடியவில்லை; சாதாரண login-க்குப் பின் பாதுகாக்கப்பட்ட உரையாடல் வெற்றியடைந்தது. [முதல் login மற்றும் பிழைத் தீர்வு](../windows/README.ta.md) பார்க்கவும்.

ஏற்கெனவே உள்ள `scripts/start-claude.sh`, `scripts/start-codex.sh`, `scripts/start-antigravity.sh` script-களையும் பயன்படுத்தலாம். Filter folder-க்கு வெளியில் இருந்து முழுமையான பாதையைக் (absolute path) கொண்டு இயக்கினாலும் தற்போதைய working directory மாறாது. வழக்கமான `claude`, `codex`, `agy` executable-கள் மாற்றப்படவில்லை; இயல்பாக அவற்றை நேரடியாக இயக்கினால் filter செயல்படாது.

SSH/Herdr terminal-இலும் மேலே உள்ள filtered கட்டளைகளை இயக்கலாம். அதிகாரப்பூர்வ Claude Remote Control வசதிக்கு மட்டும் `scripts/start-claude-remote.sh [session name]` என்ற தனிப்பட்ட கட்டளையை வேண்டுமென்றே இயக்க வேண்டும். Remote mode-இல் session தகவல் server-உடன் ஒத்திசைக்கப்படலாம். Codex/Antigravity-ன் பாதுகாப்பு முறையில் shared server, cloud, remote-control mode-கள் அனுமதிக்கப்படுவதில்லை.

### வழக்கமான CLI கட்டளைகளுக்கு filter-ஐப் பயன்படுத்துதல் (விருப்பம்)

தற்போதைய shell-இலும் அதிலிருந்து தொடங்கும் script-களிலும் வழக்கமான `claude`, `codex`, `agy` கட்டளைகளையே பாதுகாப்புடன் பயன்படுத்த விரும்பினால்:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh
```

இந்தக் கட்டளை தற்போதைய shell-இன் PATH-ஐ மட்டுமே மாற்றும்; shell தொடக்க file (startup file) அல்லது கணினி configuration-ஐ மாற்றாது. இதில் நிர்ணயிக்கப்படும் wrapper-கள் கீழிருந்து தொடங்கும் process-களுக்கும் script-களுக்கும் பயன்படும். CLI-யை முழுமையான பாதை (absolute path) கொண்டு அழைத்தால் அது மாறாது; நேரடியாக executable இயங்குவதால் filter பாதுகாப்பு கிடைக்காது. Filter தோல்வியடைந்தால் பாதுகாப்பற்ற CLI-க்கு தானாக மாறாது.

Login, மீண்டும் login அல்லது update செய்ய வேண்டுமெனில் PATH மாற்றத்தை முதலில் நீக்கிவிட்டு அதிகாரப்பூர்வ CLI கட்டளையைப் பயன்படுத்தலாம்:

```sh
source /absolute/path/to/ai-privacy-filter/disable-filter-path.sh
```

ஏற்கெனவே உள்ள shell alias அல்லது function ஒரு wrapper-ஐ மறைத்தால், செயல்படுத்துதல் நிறுத்தப்பட்டு பழைய PATH மீட்டமைக்கப்படும். முரண்படும் alias/function-ஐ முதலில் நீக்கவும். Bash அல்லது Zsh துணைச் செயல்முறை வழியாக அதே வழங்குநரின் CLI-ஐ மீண்டும் அழைத்தால், சரிபார்க்கப்பட்ட பெற்றோர் அமர்வின் proxy மற்றும் CA மீண்டும் பயன்படுத்தப்படும். பெற்றோர் அமர்வு முடிந்தால் அவற்றின் network அணுகல் நிறுத்தப்படும். இயல்பான provider isolation முறையில் வேறு வழங்குநரை உள்ளிருந்து அழைப்பது நிராகரிக்கப்படும்.

வேறு வழங்குநர்களுக்கிடையேயான terminal அழைப்புகள் தேவைப்பட்டால் மட்டுமே (உதாரணமாக Claude, Codex-ஐ இயக்குவது) இந்த விருப்பத்தைச் செயல்படுத்தவும்:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider
claude
# அல்லது ஒருமுறை மட்டும்:
claude-filtered --privacy-cross-provider
```

Shell தொடக்கக் கோப்புகளில் (`.zshrc`, `.bashrc` போன்றவை) வெற்றிகரமான செயல்படுத்தல் செய்திகளை மட்டும் மறைக்க `--quiet` சேர்க்கலாம். உதாரணம்: `source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider --quiet`. பிழைகள் தொடர்ந்து காட்டப்படும்; network policy அல்லது provider scope மாறாது.

ஏற்கெனவே positional arguments உள்ள script-இல் இயல்பான முறைக்கு `--isolated` என்பதையும், செயலிழக்கச் செய்யும் script-க்கு `--` என்பதையும் கொடுக்கலாம்.

இந்த முறை மூன்று வழங்குநர்களின் வழக்கமான API அனுமதிப் பட்டியல்களை ஒரே பெற்றோர் அமர்வில் இணைக்கிறது. அறியப்பட்ட analytics வழிகளும் அனுமதிக்கப்படாத வழிகளும் தொடர்ந்து தடுக்கப்படும்; எனினும் வழங்குநருக்கான network எல்லை விரிவடையும். அணுகலைக் குறைப்பது முக்கியமாயின் இயல்பான முறையைப் பயன்படுத்தவும். இந்த முறையைப் பாதுகாக்கப்பட்ட Remote Control உடன் இணைக்க முடியாது.

இந்த இரு கட்டளைகளிலும் உங்கள் project இருக்கும் உண்மையான முழுப் பாதையைப் பயன்படுத்தவும்.

### Session நிலை, நிறுத்துதல் மற்றும் தடை செய்யப்பட்ட கோரிக்கைகளின் பதிவு

பல பாதுகாப்பான sessions ஒரே நேரத்தில் (ஒரே வழங்குநருக்கே பல என்றாலும்) தனித்தனியாக இயங்கலாம். `status [provider|all]` கட்டளை இயங்கும் session-களின் ID-களைக் காட்டும். வழங்குநரை மட்டும் குறிப்பிடும் stop கட்டளை அந்த வழங்குநரின் எல்லா பாதுகாப்பான sessions-ஐயும் நிறுத்தும்; அதனுடன் status காட்டிய குறிப்பிட்ட session ID-ஐச் சேர்த்தால் அந்த session மட்டும் நிறுத்தப்படும். `stop all` கட்டளை தொடங்கும் தருணத்தில் இயங்கும் sessions அனைத்தையும் (snapshot) நிறுத்தும். CLI-ஐ மூடும்போதோ Ctrl+C அழுத்தும்போதோ அந்த session-க்கான filter தானாகச் சுத்தம் செய்யும். Project-இன் `./scripts/stop-filter.sh`-ஐயும் பயன்படுத்தலாம்.

```sh
ai-privacy-filter status all
ai-privacy-filter status claude
ai-privacy-filter stop claude SESSION_ID
ai-privacy-filter stop claude
ai-privacy-filter stop codex
ai-privacy-filter stop antigravity
ai-privacy-filter stop all
ai-privacy-filter logs claude --summary
ai-privacy-filter logs codex --follow
ai-privacy-filter logs antigravity -n 100
```

ஏற்கெனவே உள்ள `show-*-log.sh`, `stop-*.sh` ஆகிய alias-களும் தொடர்ந்து செயல்படும். Stop கட்டளை இந்த project தொடங்கிய பாதுகாப்பான session-களை மட்டுமே நிறுத்தும்; வழக்கமான app-களையோ பிற terminal-களையோ பாதிக்காது.

மூன்று AI வழங்குநர்களின் ஒவ்வொரு session-க்கும் தனித்தனி தற்காலிக localhost port, certificate authority (CA)/certificate மற்றும் URL கொள்கையின் நிலையான நகல் (policy snapshot) பயன்படுத்தப்படும். ஒவ்வொரு session-க்கும் தனியான proxy மற்றும் தனிமைப்படுத்தல் சூழல் இருப்பதால், ஒரே நேரத்தில் இயங்கும் sessions எண்ணிக்கை அதிகரிக்கும்போது CPU/RAM போன்ற வளங்களின் தேவையும் அதிகரிக்கும். கணினியின் certificate store, global proxy அல்லது firewall அமைப்புகள் மாற்றப்படாது. Proxy தோல்வியடைந்தால் அந்த CLI நிறுத்தப்படும். TLS மூலம் தொடர்புகொள்ளும் upstream server-ன் certificate தொடர்ந்து சரிபார்க்கப்படும். தடை செய்யப்பட்ட கோரிக்கைகளின் பதிவுகள் பயனர் மட்டுமே படிக்கக்கூடிய உள்ளூர் JSONL file-களில் இருக்கும்; ஒரு file-க்கு 1 MiB அளவில் அதிகபட்சம் நான்கு file-கள் rotation முறையில் பராமரிக்கப்படும். நேரம், HTTP method, hostname, மறைக்கப்பட்ட பாதை, தடை செய்வதற்கான காரணம் மட்டுமே பதிவாகும். Request/response body, header, cookie, authentication token, query ஆகியவை சேமிக்கப்படுவதில்லை.

## பாதுகாப்பின் வரம்புகளும் கட்டுப்பாடுகளும்

- சரியான API host, HTTPS port 443, method மற்றும் முழுப் பாதைகளுக்கு மட்டுமே அனுமதி. Claude மற்றும் Codex-ன் நிறுவன நிர்வாக அமைப்புகளைப் பெறும் GET கோரிக்கைகள் பாதுகாப்பு மற்றும் அனுமதிக் கொள்கைகள் நடைமுறைக்கு வருவதற்காக அனுமதிக்கப்படும்; அவை remote-control மற்றும் analytics upload பாதைகளிலிருந்து தனியாகக் கையாளப்படும். நிறுவனம் தானே host செய்யும் நிர்வாக அமைப்புகளுக்கு, administrator-உடன் சரிபார்த்த பின் குறிப்பிட்ட HTTPS GET பாதைகளை மட்டும் அனுமதிக்க வேண்டும். பட்டியலில் இல்லாத பாதைகள் மற்றும் தெரிந்த analytics/events/metrics கோரிக்கைகள் தடுக்கப்படும்.
- URL filter-ஆல் **முறையாக அனுமதிக்கப்பட்ட model request-இன் உள்ளடக்கத்துக்குள்** எந்தத் தகவல் அனுப்பப்பட வேண்டும், எந்தத் தகவல் அனுப்பப்படக் கூடாது என்று தனித்தனியாகப் பிரிக்க முடியாது. சேவை தரப்பில் தகவல் சேமித்தல், நிறுவனத்தின் Compliance API/administrator access, அதே அனுமதிக்கப்பட்ட request-இல் இடம்பெறும் context ஆகியவற்றை இந்த filter தடுக்காது.
- இயக்கச் சூழலைத் தனிமைப்படுத்துவது, அதே பயனர் அனுமதியுடன் இயங்கும் தீங்கிழைக்கும் code வேறு host IPC, file அல்லது OS broker-ஐ பயன்படுத்துவதையும் முழுமையாகத் தடுக்கும் security sandbox அல்ல. Linux-இல் வழக்கமான project file-களை அணுகுவதற்காக host filesystem-ன் ஒரு பகுதி பகிரப்படும்; எனவே Docker socket போன்ற தனி host IPC வழிகளைக் கவனிக்கவும். WSL2-இல் Windows executable-களை இயக்கும் interop வசதியை முடக்க வேண்டும்.
- வழக்கமான API பாதைகளில் இல்லாத login, update, MCP, வெளிப்புற network tool-கள் போன்றவை செயல்படாமல் போகலாம். இதற்காக ஒரு domain முழுவதையோ எல்லா HTTP பாதைகளையோ அனுமதிக்க வேண்டாம். புதிய version-ஐ synthetic request-கள் கொண்டு சோதிக்க வேண்டும்.
- பாதுகாப்பான CLI வழியே மாடலை இயக்குமுன், வழங்குநரின் அதிகாரப்பூர்வ CLI நிறுவப்பட்டுள்ளதா, login செய்யப்பட்டுள்ளதா, OS ஆதரிக்கப்படுகிறதா என்பதைச் சரிபார்க்கவும். Mac-இல் உள்ள `vendor/agy` என்பது அந்தக் கணினியில் சோதிக்கப்பட்ட binary; வேறு கணினிகளுக்காகத் தயாரிக்கப்படும் source package-இல் அது சேர்க்கப்படுவதில்லை.

## உருவாக்கம் / சோதனை

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m unittest discover -s windows -p test_launcher.py -v
python3 policy.py POST https://chatgpt.com/backend-api/wham/analytics-events/events
python3 policy.py POST https://api.openai.com/v1/responses
```

Network socket சோதனைகளுக்கு loopback-ஐ பயன்படுத்தும் அனுமதி தேவை. வெளிப்புறச் சேவைகளுக்கு பயனர் தகவல் அல்லது authentication credentials அனுப்பப்படுவதில்லை. Linux-க்கான integration சோதனைகளை bubblewrap உண்மையில் செயல்படும் Linux சூழலில் இயக்கவும்.

## வெளியீட்டுப் பொதி

`dist/ai-privacy-filter-cli-v1.8.zip` என்பது தேர்ந்தெடுக்கப்பட்ட project source files, tests, நிறுவல் வழிகாட்டிகள் மற்றும் Windows wrapper-களை மட்டுமே கொண்ட, வேறு கணினிக்கு எடுத்துச் செல்லக்கூடிய ZIP. Logs, இயக்க நிலை, certificates, keys, user settings, client binaries இதில் இல்லை. ZIP-ஐ பிரித்தெடுத்த பிறகு அந்தக் கணினியின் OS-க்கு உரிய அதிகாரப்பூர்வ CLI மற்றும் dependencies-ஐ தனியாக நிறுவவும்.

கூடுதல் தகவலுக்கு: [Claude Code அமைப்புகள்](https://code.claude.com/docs/en/env-vars), [OpenAI Codex அமைப்புகள்](https://learn.chatgpt.com/docs/config-file/config-advanced), [mitmproxy](https://docs.mitmproxy.org/stable/), [bubblewrap](https://github.com/containers/bubblewrap), [WSL நிறுவல்](https://learn.microsoft.com/windows/wsl/install).

## MCP/plugin இணக்கத்தன்மை

Claude அமைப்பின் plugin, skill, marketplace, MCP server பட்டியல்கள்; Codex plugin பட்டியல்கள்; Antigravity-இன் Google JSON plugin catalog ஆகியவற்றுக்கான சரிபார்க்கப்பட்ட GET வழிகள் மட்டும் அனுமதிக்கப்படும். Request body, protocol upgrade, சரிபார்க்கப்படாத query parameters மற்றும் opaque page token தடுக்கப்படும். வெளிப்புற MCP கருவிகளுக்கு கீழுள்ள தனி விதிகள் தேவை. Artifacts வெளியீடு, plugin பதிவிறக்கம்/நிறுவல், remote session மற்றும் telemetry அனுமதிக்கப்படுவதில்லை. தனியாகத் தடுக்கப்பட்ட network traffic தேவையில்லாத உள்ளூர் stdio MCP செயல்படலாம்.

## MCP இணைப்பு மற்றும் கருவி கண்டறிதல்

Codex-இன் அதிகாரப்பூர்வ connector பட்டியல், metadata lookup, hosted MCP initialization, tool/resource/prompt பட்டியல், ping மற்றும் transport cleanup ஆகியவை கடுமையான schema வரம்புகளுடன் அனுமதிக்கப்படும். `tools/call`, `resources/read`, prompt உள்ளடக்கம், upload, Artifacts மற்றும் தன்னிச்சையான JSON-RPC தொடர்ந்து தடுக்கப்படும். Directory page token மற்றும் app ID அதிகாரப்பூர்வ server-இலிருந்து அதே proxy-க்கு வந்த மதிப்புகளாக இருக்க வேண்டும்; அவற்றின் hash மட்டும் தற்காலிக நினைவகத்தில் வைக்கப்படும். Request body அல்லது raw metadata பதிவு செய்யப்படுவதில்லை. Claude மற்றும் Antigravity உள்ளூர் plugin மற்றும் stdio MCP ஆதரவு மாறவில்லை. வெளிப்புற MCP கருவிகளுக்கு server மற்றும் தேவையான செயல்பாட்டைத் தனித்தனியாக மதிப்பிட வேண்டும்.

## விருப்பமான வெளிப்புற MCP சேவையகங்கள்

இயல்பாக அனுமதி மறுக்கப்படும். உள்ளூர் stdio MCP-க்கு வெளிப்புற விதி தேவையில்லை; இணைய அணுகல் தொடர்ந்து கட்டுப்படும். நம்பகமான சேவையகத்தின் சரியான **HTTPS Streamable HTTP** முகவரியை CLI-யின் MCP அமைப்பில் பதிவு செய்யவும். கீழுள்ள எடுத்துக்காட்டின் முகவரியையும் கருவிப் பெயர்களையும் மாற்றவும்:

**CLI-யில் பதிவு** (உங்கள் CLI-க்கான ஒரு வரியை மட்டும் இயக்கவும்):

```sh
claude mcp add --transport http my-mcp https://mcp.example.org/mcp
codex mcp add my-mcp --url https://mcp.example.org/mcp
agy mcp add --type http my-mcp https://mcp.example.org/mcp
```

அதே பயனராக இயங்கும் நம்பமுடியாத உள்ளூர் செயலி எதிர்கால அமர்வுகளுக்கான விதிகளை மாற்றலாம்; இது அதற்கு எதிரான முழுமையான பாதுகாப்பு எல்லை அல்ல. Filter விதிகளில் token சேர்க்க வேண்டாம். `agy` PATH-இல் இல்லையெனில் நிறுவப்பட்ட executable அல்லது திட்டத்தின் `vendor/agy`-ஐ பயன்படுத்தவும்.

```sh
ai-privacy-filter mcp add https://mcp.example.org/mcp --tool search --tool lookup
ai-privacy-filter mcp list
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool search
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool upload
ai-privacy-filter logs claude --summary # அல்லது codex / antigravity
ai-privacy-filter mcp remove https://mcp.example.org/mcp --tool lookup
ai-privacy-filter mcp remove https://mcp.example.org/mcp
```

`--tool` இல்லாமல் சேர்த்தால் தொடக்கம் மற்றும் வரையறுக்கப்பட்ட பட்டியல் பார்வை மட்டுமே அனுமதிக்கப்படும். `test` இணையத்தை அணுகாமல் உள்ளூர் விதியை மட்டும் சோதிக்கும். மறைக்கப்பட்ட தடுப்புப் பதிவுகளைப் பார்க்கவும்; சான்றுகள், query அல்லது தனிப்பட்ட தகவல்களை விதிகளில் சேர்க்க வேண்டாம். தனிப்பட்ட `~/.ai-privacy-filter-rules/mcp.json` கோப்பு வெளியிடப்படாது. விதிகள் மூன்று சேவைகளுக்கும், உள்ளமைந்த அழைப்புகளுக்கும் பொருந்தும்; மாற்றத்திற்குப் பிறகு பழைய அமர்வுகளை நிறுத்தி மீண்டும் தொடங்கவும்.

**எச்சரிக்கை:** அனுமதிக்கப்பட்ட கருவியின் உள்ளீடுகள் வெளிப்புற சேவையகத்துக்கு அனுப்பப்படும்; கருவி தரவைப் படிக்கவோ மாற்றவோ முடியும். பெயர் பட்டியல் உள்ளீடு அல்லது பதிலைச் சுத்தப்படுத்தாது. சரியான HTTPS பாதை மட்டும்; wildcard, IP, தனியார் வலை, query, redirect விதிவிலக்கு அல்லது வழங்குநர் domain இல்லை. வழங்குநரின் உள்ளமைந்த கருவிச் செயல்பாடும் telemetry-யும் தொடர்ந்து தடுக்கப்படும். OAuth உள்நுழைவு, பழைய SSE, resource read, prompts/get, பிற MCP முறைகள், pagination மற்றும் விரிவான capability negotiation ஆதரிக்கப்படாது. ஏற்கெனவே அங்கீகாரம் பெற்ற, proxy ஆதரவுள்ள client தேவை. Authentication headers பதிவுசெய்யப்படுவதில்லை. சில இணைப்புகள் செயல்படாமல் போகலாம்.

## கூடுதல் HTTPS பாதைகளுக்கு கைமுறை அனுமதி

`mcp add/remove`, `route add/remove` கட்டளைகளைப் பயனர் தனியான interactive terminal-இல் இயக்க வேண்டும். URL, கருவி/முறை மற்றும் எச்சரிக்கையைப் படித்து `APPROVE` என உள்ளிடவும். Noninteractive மற்றும் பாதுகாக்கப்பட்ட agent மாற்றங்கள் மறுக்கப்படும்; `--yes` இல்லை. Agent கட்டளையைப் பரிந்துரைக்கலாம்; தானே அனுமதிக்கக் கூடாது. `list`, `test` உள்ளூர் read-only சோதனைகள். மாற்றத்திற்குப் பிறகு அனைத்து பழைய அமர்வுகளையும் மீண்டும் தொடங்கவும். விதிகள் எல்லா வழங்குநர்களுக்கும் பொருந்தும்.

MCP விதி போதாதபோது தடுப்புப் பதிவுகளையும் அதிகாரப்பூர்வ ஆவணங்களையும் முதலில் சரிபார்க்கவும். சரியான பாதை விதிவிலக்கு, வழக்கமாகத் தடுக்கப்படும் telemetry உட்பட, எந்த header-ஐயும் 1 MiB வரை request body-யையும் அனுப்பலாம். இது ஆபத்தான விதிவிலக்கு; தனியுரிமை உத்தரவாதம் அல்ல. எடுத்துக்காட்டு முகவரிகள்:

```sh
ai-privacy-filter route add POST https://mcp.example.org/required-endpoint
ai-privacy-filter route add GET https://mcp.example.org/required-callback --allow-query
ai-privacy-filter route list
ai-privacy-filter route test POST https://mcp.example.org/required-endpoint
ai-privacy-filter route remove POST https://mcp.example.org/required-endpoint
```

Query இயல்பாகத் தடுக்கப்படும். `--allow-query` அந்த முறை/பாதையில் எந்த வரையறுக்கப்பட்ட query-யையும் அனுமதிக்கும்; ரகசியங்கள் அனுப்பப்படலாம். மதிப்புகள் சேமிக்கப்படவோ பதிவு செய்யப்படவோ இல்லை. Wildcard, தனியார் வலை, நேரடி இணைப்பு, raw TCP/UDP, WebSocket upgrade இல்லை. அனுமதிக்கப்பட்ட SSE பதில் stream ஆகலாம்; OAuth மற்றும் பழைய SSE முழுமையாக இயங்கும் உத்தரவாதம் இல்லை. தேவைப்படும் பாதையை மட்டும் தனியாக அனுமதிக்கவும். CLI remote/cloud கட்டுப்பாடுகள் மாறாது. தனிப்பட்ட `~/.ai-privacy-filter-rules/routes.json` முதலில் காலி; வெளியிடப்படாது.

ஒவ்வொரு அமர்வும் நிலையான விதி நகலைப் பயன்படுத்தும். macOS VM-இல் host proxy விதிகள் guest-இலிருந்து தனியாக உள்ளன; Linux read-only mounts அமைப்புகளையும் விதி நகலையும் பாதுகாக்கின்றன. The approved API payload is not inspected for sensitive content; same-user host processes are outside the protection boundary.

v1.6 `~/.config/ai-privacy-filter/mcp.json` கோப்பு பாதுகாக்கப்படும், ஆனால் புதிய விதியாக ஏற்றப்படாது. தேவைப்பட்ட விதிகளை `mcp add` மூலம் மீண்டும் அனுமதிக்கவும். எழுதக்கூடிய parent கோப்பகம், மாற்றுப் பாதை, பழைய hardlink அல்லது host IPC ஆகியவை Linux பாதுகாப்பைத் தளர்த்தலாம்.

## திட்ட அமைப்பு மற்றும் v1.8 புதுப்பிப்பு

Python code `src/ai_privacy_filter/`, tests `tests/`, scripts `scripts/`, மொழி ஆவணங்கள் `docs/`, Windows wrapper `windows/` ஆகியவற்றில் உள்ளன. Root README, pyproject.toml, installer மற்றும் PATH compatibility கோப்புகள் மாறாது. நிறுவப்பட்ட CLI கட்டளைகள் மற்றும் PATH scripts மாறாது. நேரடி script பாதைகளுக்கு `scripts/` பயன்படுத்தவும். `python3 scripts/filter_cli.py --help` அல்லது `./install.sh` மூலம் இயக்கலாம்.

v1.8-ஐ தனி கோப்பகத்தில் பிரிக்கவும்; dry run பார்த்து பாதுகாக்கப்பட்ட அமர்வுகளை நீங்களே மூடிய பின்:

```sh
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter --apply
```

சரிபார்க்கப்பட்ட v1.7 source கோப்புகள் மட்டுமே private backup செய்யப்பட்டு நகர்த்தப்படும். தெரியாத முரண்பாடுகள் இருந்தால் நிறுத்தப்படும்; அமர்வுகள் தானாக நிறுத்தப்படாது. Logs, runtime, vendor binaries, பயனர் விதிகள் மற்றும் working directories மாறாது. அறியப்பட்ட இந்த திட்டத்தின் symlinks மட்டும் புதுப்பிக்கப்படும். Backup பாதையைப் பாதுகாக்கவும். பழைய shell-ல் root PATH script-ஐ மீண்டும் source செய்யவும். Repository மட்டும் மாற்ற `--no-links`; WSL2-ல் `windows/install.ps1 -Migrate` பயன்படுத்தவும்.
