# AI Privacy Filter – nur für CLI

[한국어](../README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

Ein lokaler Netzwerkfilter für Claude Code, OpenAI Codex und Google Antigravity (CLI). HTTPS-Anfragen werden standardmäßig blockiert (Default Deny); nur die benötigten Modell- und API-Endpunkte sind erlaubt. Desktop- und Web-Anwendungen sind nicht geschützt.

**v1.9 unter macOS:** Die äußere Seatbelt-Sandbox konnte mit der internen Codex-Sandbox kollidieren. Sie wurde durch eine Linux-VM ohne externe Netzwerkschnittstelle ersetzt; der HTTPS-Filter bleibt gleich. Die VM nutzt 4 GiB RAM, 2 vCPUs und ein dünn provisioniertes 20-GiB-Laufwerk. Linux/WSL2 verwenden weiterhin bubblewrap.

[Mac-VM-Anleitung](../macos_vm/README.md)

Die PATH-Aktivierung erstellt auch `claude0`, `codex0` und `agy0`. Diese starten die separat installierten nativen CLI **ohne Datenschutzfilter oder VM**. Für geschützte Arbeit weiter `claude`, `codex` und `agy` verwenden. Die 0-Aliasse verweigern den Start innerhalb eines bestehenden geschützten Elternprozesses.

## Unterstützte Betriebssysteme

| Betriebssystem | Isolierung | Teststatus |
|---|---|---|
| macOS (Apple Silicon) | Linux-VM ohne externe Netzwerkschnittstelle | Seatbelt-Konflikt behoben; Modellantworten aller drei CLIs, Freigaben, lokales SSH und Proxy-Blockierung geprüft |
| Linux | bubblewrap-Netzwerk-Namensraum + privater UNIX-Socket-Relay | Unter Arch Linux haben sechs parallele Netzwerk-Selbsttests und synthetische verschachtelte Aufrufe bestanden. Eine tatsächliche Modellunterhaltung ist noch nicht bestätigt. |
| Windows | Linux-CLI unter WSL2 | Ubuntu-WSL2-Installation und Isolationsprüfung bestanden; Nutzer meldet erfolgreiche Gespräche mit allen drei CLI (Anmeldegrenzen siehe Windows-Anleitung) |

Native Windows-Programme werden nicht unterstützt. Die Anleitung zur Nutzung mit WSL2 findet sich unter [Windows-Installation](../windows/README.de.md). Scheitert die Isolierungs- oder Proxyprüfung, wird die CLI **nicht** ungeschützt gestartet.

### Voraussetzungen

- Python 3.9+, curl, uv/uvx. Der Proxy stellt über uvx Python 3.12 und mitmproxy 12.3.2 bereit. Beim ersten Start werden gegebenenfalls Abhängigkeiten heruntergeladen.
- macOS: Apple Silicon, Xcode-Werkzeuge mit Virtualization SDK, Python 3.12. [Mac-VM-Anleitung und Grenzen](../macos_vm/README.md).
- Linux/WSL2: aktuelles bubblewrap (bwrap, mit Unterstützung für `--disable-userns`) und ein Kernel, der unprivilegierte User-Namespaces zulässt. Verhindert die Richtlinie der Linux-Distribution dies, wird auch der geschützte Start abgebrochen.
- Die offizielle CLI des gewünschten Anbieters **für das jeweilige Betriebssystem** installieren; die Anmeldung zuerst geschützt versuchen. Aus macOS kopierte Programme, Anmeldetoken oder Sitzungen werden nicht verwendet. Einzelne Anmelde-, erneute Anmelde- oder Update-Anfragen können im geschützten Modus abgewiesen werden.

## Installation

Beispiel für macOS mit Homebrew:

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
bash install.sh --workspace-root "$HOME/projects"
```

Beispiel für Ubuntu/Debian:

```sh
sudo apt-get update
sudo apt-get install python3 python3-venv curl ca-certificates bubblewrap
# uv gemäß offizieller Anleitung installieren
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh
```

Beispiel für Arch Linux:

```sh
sudo pacman -Syu --needed python curl bubblewrap uv
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh --check
```

Dieser Befehl führt ein vollständiges System-Upgrade durch. Dafür ein Wartungsfenster ohne aktive Arbeiten wählen und gegebenenfalls danach neu starten. Keine Teil-Upgrades durchführen.

uv installieren: https://docs.astral.sh/uv/getting-started/installation/

Vor einem Upgrade alle bisherigen geschützten Sitzungen beenden.

Das Installationsskript erstellt CLI-Verknüpfungen in `~/.local/bin`, die auf den aktuellen Projektordner verweisen. Es überschreibt keine anderen Programme und ändert keine Shell- oder Systemeinstellungen. Falls nötig, `$HOME/.local/bin` zum PATH hinzufügen. Den Projektordner nach der Installation an seinem Platz lassen. `./install.sh --check` führt nach der Installation außerdem die Netzwerkprüfungen für alle drei Anbieter aus.

### Vor dem Start prüfen

```sh
ai-privacy-filter check claude
ai-privacy-filter check codex
ai-privacy-filter check antigravity
```

Ohne Modellkonto und ohne echte Unterhaltung prüft der Selbsttest die separate Netzwerkisolierung, die Blockierung direkter TCP- und UDP-Verbindungen, die Erreichbarkeit des lokalen Proxys sowie HTTP-403-Antworten für unbekannte HTTPS-Ziele und bekannte Analyse-Endpunkte. **Auch jeder geschützte CLI-Start setzt einen erfolgreichen Test voraus.** Blockierte Testanfragen können im Protokoll erscheinen; sie belegen keinen tatsächlichen Übertragungsversuch der Anwendung.

### Benutzung

Im gewünschten Projektordner:

```sh
claude-filtered
claude-filtered --resume
codex-filtered
codex-filtered resume --last
agy-filtered
agy-filtered -c
```

Der bisherige Befehl `antigravity-filtered` bleibt als Alias mit identischem Schutz erhalten. Auch `agy-filter-log` und `agy-filter-stop` sind verfügbar.

Zuerst die geschützte Anmeldung versuchen. Die zwei Claude-Verbindungsprüfungen per GET sind nun standardmäßig ohne Query und Body erlaubt. Die geschützte Codex-Gerätecode-Anmeldung blieb im Windows-Test offen; normale Anmeldung und danach geschützter Chat funktionierten. Siehe [Erstanmeldung und Fehlerbehebung](../windows/README.de.md#5-erstanmeldung-und-fehlerbehebung).

Die Skripte `scripts/start-claude.sh`, `scripts/start-codex.sh` und `scripts/start-antigravity.sh` sind verfügbar. Beim Aufruf über einen absoluten Pfad außerhalb des Filterordners bleibt das aktuelle Arbeitsverzeichnis erhalten. Die ursprünglichen Programme `claude`, `codex` und `agy` werden nicht verändert. Standardmäßig sind die normalen Befehle nicht durch den Filter geschützt; mit der optionalen PATH-Aktivierung unten lassen sich die vertrauten Befehlsnamen über den Filter ausführen.

Die filtered-Befehle funktionieren auch in einem SSH-/Herdr-Terminal. Offizielles Claude Remote Control ist nur über den separaten, expliziten Aufruf `scripts/start-claude-remote.sh [session name]` vorgesehen. Im Remote-Modus können Sitzungsinformationen mit dem Server synchronisiert werden. Im geschützten Codex-/Antigravity-Modus sind gemeinsame Server-, Cloud- und Remote-Control-Modi nicht erlaubt.

### Optional: gewohnte Befehle mit dem Filter ausführen

Im gewünschten Shell-Terminal kann die PATH-Integration explizit aktiviert werden:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh
claude
codex
agy
```

Damit verwenden die Befehle `claude`, `codex` und `agy` in der aktuellen Shell und in Skripten, die deren PATH erben, die geschützten Wrapper. Ein absoluter Pfad ist als Beispiel angegeben und muss zum tatsächlichen Installationsort passen. Shell-Startdateien oder dauerhafte Konfigurationen werden nicht geändert. Es gibt keinen automatischen Rückfall auf ein ungeschütztes Programm, wenn die Schutzprüfung fehlschlägt. Direkte Aufrufe der Originalprogramme über deren absoluten Pfad sowie andere, unabhängige Shell-Sitzungen bleiben unverändert.

Die PATH-Integration lässt sich in der aktuellen Shell jederzeit rückgängig machen, etwa wenn eine Anmeldung oder ein Update im Filtermodus nicht möglich ist:

```sh
source /absolute/path/to/ai-privacy-filter/disable-filter-path.sh
```

Wenn ein vorhandener Shell-Alias oder eine Funktion einen Wrapper verdeckt, wird die Aktivierung abgebrochen und der vorherige PATH wiederhergestellt. Entfernen Sie zuerst den Konflikt. Verschachtelte Aufrufe derselben CLI über einen Bash- oder Zsh-Unterprozess verwenden den geprüften Proxy und die CA der Elternsitzung. Endet die Elternsitzung, verlieren sie den Netzzugriff. Verschachtelte Aufrufe eines anderen Anbieters werden im standardmäßigen, anbieterspezifisch isolierten Modus abgewiesen.

Nur wenn Terminalaufrufe zwischen unterschiedlichen Anbietern benötigt werden (z. B. Claude startet Codex), kann dieser Modus ausdrücklich aktiviert werden:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider
claude
# Oder für einen einmaligen Start:
claude-filtered --privacy-cross-provider
```

In Startdateien der Shell (`.zshrc`, `.bashrc` usw.) unterdrückt `--quiet` nur Meldungen bei erfolgreicher Aktivierung, z. B. `source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider --quiet`. Fehler bleiben sichtbar; Netzwerkregeln und Anbietergrenzen bleiben unverändert.

In Skripten mit Positionsargumenten kann der Standardmodus ausdrücklich mit `--isolated` aktiviert oder das Deaktivierungsskript mit `--` aufgerufen werden.

Dieser Modus kombiniert die gewöhnlichen API-Freigabelisten der drei Anbieter innerhalb einer Elternsitzung. Bekannte Analysepfade und nicht freigegebene Routen bleiben blockiert, aber die anbieterspezifische Netzwerkgrenze wird erweitert. Wenn möglichst geringer Zugriff wichtiger ist, den Standardmodus verwenden. Dieser Modus kann nicht mit geschützter Remote Control kombiniert werden.

### Parallele Sitzungen verwalten

Mehrere geschützte Sitzungen können gleichzeitig laufen, auch für denselben Anbieter. Jede Sitzung verfügt über einen eigenen temporären Proxy-Port, eine eigene temporäre CA und eine eigene Momentaufnahme der Filterregeln. Der Ressourcenverbrauch (CPU, Arbeitsspeicher und Speicherplatz) steigt mit der Anzahl aktiver Sitzungen. Beim Start wird eine Sitzungs-ID ausgegeben. Der Status lässt sich auf einen Anbieter beschränken; zum Beenden kann zusätzlich eine einzelne Sitzungs-ID angegeben werden.

### Beenden und blockierte Anfragen anzeigen

```sh
# Automatische Bereinigung beim Beenden der CLI oder mit Ctrl+C
ai-privacy-filter status all
ai-privacy-filter status claude
# Alle Sitzungen des jeweiligen Anbieters beenden
ai-privacy-filter stop claude
ai-privacy-filter stop codex
ai-privacy-filter stop antigravity
# Nur die Sitzung mit der beim Start angezeigten ID beenden
ai-privacy-filter stop claude SESSION_ID
# Alle zum Zeitpunkt des Befehls erfassten Sitzungen beenden
ai-privacy-filter stop all
# Alternativ im Projektordner: ./scripts/stop-filter.sh
ai-privacy-filter logs claude --summary
ai-privacy-filter logs codex --follow
ai-privacy-filter logs antigravity -n 100
```

Die Alias-Skripte `show-*-log.sh` und `stop-*.sh` sind verfügbar. Die Stop-Befehle beenden ausschließlich geschützte Sitzungen, die dieses Projekt gestartet hat; normale Anwendungen und andere Terminals bleiben unberührt. `status [provider|all]` zeigt aktive Sitzungen an; ohne Angabe gelten alle Anbieter. `stop provider` beendet alle geschützten Sitzungen dieses Anbieters, `stop provider SESSION_ID` hingegen nur die angegebene Sitzung. `stop all` arbeitet mit einer Momentaufnahme der zu diesem Zeitpunkt erfassten Sitzungen; später gestartete Sitzungen bleiben unberührt. `SESSION_ID` durch die tatsächlich ausgegebene ID ersetzen.

Jeder Proxy verwendet pro Sitzung eine eigene temporäre CA, das nur in der Umgebung der Anwendung genutzt wird. Es werden weder der systemweite Zertifikatsspeicher noch die globalen Proxy- oder Firewallregeln verändert. Bei einem Proxyfehler wird die zugehörige CLI beendet. Die TLS-Zertifikatsprüfung gegenüber dem Zielserver bleibt aktiv. Blockierungsprotokolle sind lokale JSONL-Dateien, die nur der Benutzer lesen kann (bis zu vier rotierende Dateien mit je 1 MiB). Erfasst werden lediglich Zeitpunkt, HTTP-Methode, Hostname, maskierter Pfad und Blockierungsgrund. Anfragen- und Antwortinhalte, Header, Cookies, Anmeldetoken und Query-Parameter werden nicht gespeichert.

## Schutzumfang und Grenzen

- Erlaubt sind nur exakt festgelegte API-Hosts, HTTPS-Port 443, HTTP-Methoden und vollständige Pfade. Abrufe organisationsverwalteter Einstellungen (GET) in Claude und Codex sind zulässig, damit Sicherheits- und Berechtigungsrichtlinien angewandt werden können. Sie sind von Remote-Control- und Analyse-Übertragungsendpunkten getrennt. Bei selbst gehosteten Organisationseinstellungen den Administrator fragen und nur den exakten HTTPS-Abrufpfad nach Prüfung freigeben. Unbekannte Pfade sowie bekannte Analyse-, Event- und Metrikanfragen werden blockiert.
- Der URL-Filter kann nicht auch den **Inhalt regulär erlaubter Modellanfragen** unterscheiden. Er verhindert weder serverseitige Speicherung noch Zugriffe über die Compliance API oder durch Organisationsadministratoren noch die Übertragung von Kontextinformationen innerhalb einer erlaubten Anfrage.
- Die Netzwerkisolierung ist keine Sicherheitssandbox gegen beliebigen Schadcode, der mit denselben Benutzerrechten andere Host-IPC-Verbindungen, Dateien oder Betriebssystem-Broker verwendet. Unter Linux wird ein Teil des Host-Dateisystems weiterhin genutzt, damit Projektdateien zugänglich bleiben. Daher sind zusätzliche Host-IPC-Schnittstellen, etwa Docker-Sockets, zu beachten. Unter WSL2 muss die Ausführung von Windows-Programmen (Interop) deaktiviert werden.
- Anmeldungen, Updates, MCP und externe Netzwerktools, die nicht Teil der freigegebenen API sind, können fehlschlagen. Deshalb nicht pauschal ganze Domains oder alle HTTP-Pfade freigeben. Neue Versionen müssen mit tatsächlichen synthetischen Testanfragen überprüft werden.
- Vor der Verwendung eines Modells über die geschützte CLI sicherstellen, dass der originale Anbieterbefehl installiert, die Anmeldung erfolgt und das Betriebssystem unterstützt ist. Das vorhandene `vendor/agy` auf macOS ist ein lokal geprüftes Binärprogramm; es ist nicht im Quellcodepaket für andere Geräte enthalten.

## Entwicklung und Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m unittest discover -s windows -p test_launcher.py -v
python3 policy.py POST https://chatgpt.com/backend-api/wham/analytics-events/events
python3 policy.py POST https://api.openai.com/v1/responses
```

Für Netzwerk-Socket-Tests sind Loopback-Berechtigungen erforderlich. Es werden dabei keine Benutzerdaten oder Anmeldedaten an externe Dienste gesendet. Linux-spezifische Integrationstests in einer Umgebung ausführen, in der bubblewrap tatsächlich verfügbar ist.

## Weitergabe

`dist/ai-privacy-filter-cli-v1.8.zip` ist ein portables ZIP-Archiv. Es enthält nur die ausdrücklich ausgewählten Projektquellen, Tests, Installationsanleitungen und Windows-Wrapper. Protokolle, Laufzeitstatus, Zertifikate, Schlüssel, Benutzereinstellungen und CLI-Binärprogramme sind nicht enthalten. Nach dem Entpacken auf dem Zielgerät die offizielle Anbieter-CLI und ihre Abhängigkeiten für das jeweilige Betriebssystem separat installieren.

Weitere Informationen: [Claude-Code-Einstellungen](https://code.claude.com/docs/en/env-vars), [OpenAI-Codex-Einstellungen](https://learn.chatgpt.com/docs/config-file/config-advanced), [mitmproxy](https://docs.mitmproxy.org/stable/), [bubblewrap](https://github.com/containers/bubblewrap), [WSL-Installation](https://learn.microsoft.com/windows/wsl/install).

## MCP-/Plugin-Kompatibilität

Nur geprüfte, lesende GET-Pfade für Claude-Organisationslisten (Plugins, Skills, Marktplätze, MCP-Server), installierte, empfohlene und geteilte Codex-Plugin-Kataloge sowie offizielle Antigravity-JSON-Plugin-Kataloge von Google werden freigegeben. Anfrage-Body, Protokoll-Upgrades, nicht geprüfte Query-Parameter und undurchsichtige Seitentoken bleiben gesperrt. Externe MCP-Werkzeugaufrufe benötigen die unten beschriebenen separaten Regeln. Artifacts-Veröffentlichung, Plugin-Downloads/Installation, Remote-Sitzungen und Telemetrie werden dadurch nicht freigegeben. Lokales stdio-MCP funktioniert, sofern es keinen separat gesperrten Netzwerkzugriff benötigt.

## MCP-Verbindung und Erkennung

Das offizielle Codex-Konnektorverzeichnis sowie Metadatenabfragen, MCP-Initialisierung, Werkzeug-/Ressourcen-/Prompt-Auflistung, Ping und Transportbereinigung sind mit strikten Schemata erlaubt. `tools/call`, `resources/read`, Abruf von Prompt-Inhalten, Uploads, Artifacts und beliebige JSON-RPC-Aufrufe bleiben gesperrt. Seitentoken und App-IDs müssen vom offiziellen Server an denselben Proxy geliefert worden sein; nur deren Hashes werden vorübergehend im Speicher gehalten, und weder Anfrage-Body noch rohe Metadaten werden protokolliert. Lokale Claude-/Antigravity-Plugins und stdio-MCP bleiben unverändert. Externe MCP-Werkzeuge erfordern eine individuelle Prüfung des Servers und der benötigten Aktion.

## Optionale externe MCP-Server

Standardmäßig bleibt der Zugriff gesperrt. Lokale stdio-MCP-Server brauchen keine externe Regel; ihr Netzwerkzugriff bleibt eingeschränkt. Trage die genaue **HTTPS Streamable HTTP**-URL eines vertrauenswürdigen Servers in die MCP-Konfiguration des jeweiligen CLI ein. Ersetze die Beispiel-URL und Toolnamen durch die tatsächlichen Werte:

**Registrierung im jeweiligen CLI** (nur die passende Zeile ausführen):

```sh
claude mcp add --transport http my-mcp https://mcp.example.org/mcp
codex mcp add my-mcp --url https://mcp.example.org/mcp
agy mcp add --type http my-mcp https://mcp.example.org/mcp
```

Dies ist keine Sicherheitsgrenze gegen nicht vertrauenswürdige lokale Prozesse desselben Benutzers: Sie könnten Regeln für künftige Sitzungen ändern. Keine Token in den Filterregeln speichern. Falls `agy` nicht im PATH liegt, das installierte Programm oder `vendor/agy` des Projekts verwenden.

```sh
ai-privacy-filter mcp add https://mcp.example.org/mcp --tool search --tool lookup
ai-privacy-filter mcp list
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool search
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool upload  # gesperrt
ai-privacy-filter logs claude --summary # oder codex / antigravity
ai-privacy-filter mcp remove https://mcp.example.org/mcp --tool lookup
ai-privacy-filter mcp remove https://mcp.example.org/mcp
```

Ohne `--tool` sind nur Initialisierung und eingeschränkte Katalogabfragen erlaubt. `test` prüft Regeln offline; keine Anfrage an den Server. Prüfe bereinigte Blockprotokolle; keine Zugangsdaten, Abfrageparameter oder persönlichen Daten in Regeln aufnehmen. Die private Datei `~/.ai-privacy-filter-rules/mcp.json` wird nicht verteilt. Die Regeln gelten für alle drei Anbieter, auch bei verschachtelten Aufrufen; laufende Sitzungen müssen nach Änderungen neu gestartet werden.

**Achtung:** Argumente zugelassener Tools werden an den externen Server gesendet. Tools können entfernte Daten lesen oder verändern; die Namensliste bereinigt weder Argumente noch Antworten. Nur exakte HTTPS-Pfade: keine Wildcards, IP-Adressen, privaten Netze, Query-Parameter, Umleitungsausnahmen oder Anbieterdomänen. Anbieterinterne Tool-Ausführung und Telemetrie bleiben gesperrt. OAuth-Erkennung/Anmeldung, altes SSE, Ressourcenlesen, prompts/get, sonstige MCP-Methoden, Pagination und erweiterte Fähigkeiten werden nicht unterstützt. Proxy-Unterstützung und vorhandene Authentifizierung sind notwendig; Authentifizierungsheader werden nicht gespeichert oder protokolliert. Manche Kombinationen funktionieren nicht.

## Manuelle Freigabe weiterer HTTPS-Pfade

`mcp add/remove` und `route add/remove` selbst in einem separaten normalen interaktiven Terminal ausführen. URL, Tools/Methode und Warnung prüfen; dann `APPROVE` eingeben. Nichtinteraktive Änderungen und Änderungen durch geschützte Agenten werden verweigert; kein `--yes`. Agenten dürfen Befehle vorschlagen, nicht selbst freigeben. `list` und `test` sind lesend und offline. Laufende Sitzungen neu starten. Regeln gelten für alle Anbieter, auch verschachtelt.

Falls die enge MCP-Regel nicht genügt, zuerst bereinigte Protokolle und offizielle Dokumentation prüfen. Eine exakte Pfadausnahme erlaubt beliebige Header und bis zu 1 MiB Anfrageinhalt, auch für normalerweise gesperrte Telemetrie. Riskante Ausnahme, keine Datenschutzgarantie. Beispieladressen:

```sh
ai-privacy-filter route add POST https://mcp.example.org/required-endpoint
ai-privacy-filter route add GET https://mcp.example.org/required-callback --allow-query
ai-privacy-filter route list
ai-privacy-filter route test POST https://mcp.example.org/required-endpoint
ai-privacy-filter route remove POST https://mcp.example.org/required-endpoint
```

Query-Parameter sind standardmäßig gesperrt; `--allow-query` erlaubt beliebige begrenzte Werte für genau diese Methode und diesen Pfad, auch Geheimnisse. Werte werden nicht gespeichert oder protokolliert. Keine Wildcards, privaten Netze, direkten Verbindungen, raw TCP/UDP oder WebSocket-Upgrades. Genehmigte SSE-Antworten können streamen, vollständige OAuth-/alte SSE-Abläufe sind nicht garantiert. Nur benötigte Pfade einzeln prüfen. CLI-Remote-/Cloud-Beschränkungen bleiben unverändert. `~/.ai-privacy-filter-rules/routes.json` ist privat, zunächst leer und wird nicht verteilt.

Jede Sitzung nutzt eine feste Kopie. Die macOS-VM trennt Host-Proxyregeln vom Gast; unter Linux schützen schreibgeschützte Mounts die Konfiguration. The approved API payload is not inspected for sensitive content; same-user host processes are outside the protection boundary.

Upgrade: Die v1.6-Datei `~/.config/ai-privacy-filter/mcp.json` bleibt erhalten, wird aber nicht geladen. Gewünschte Regeln manuell mit `mcp add` erneut genehmigen. Das eigene Verzeichnis liegt direkt im Home. Beschreibbare übergeordnete Verzeichnisse, alternative Dateipfade, bestehende Hardlinks oder Host-IPC können Linux-Schutzmechanismen schwächen.

## Projektstruktur und Upgrade auf v1.8

Python-Code: `src/ai_privacy_filter/`, Tests: `tests/`, Start-/Wartungsskripte: `scripts/`, Sprachdokumentation: `docs/`, Windows-Wrapper: `windows/`. README, pyproject.toml, Installer und kompatible PATH-/Launcher-Dateien bleiben im Hauptordner. Installierte Befehle und die PATH-Skripte bleiben gleich; direkte Skriptpfade laufen nun über `scripts/`. Start: `python3 scripts/filter_cli.py --help` oder `./install.sh`.

v1.8 separat entpacken, zuerst Trockenlauf prüfen und alle geschützten Sitzungen selbst schließen:

```sh
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter --apply
```

Nur verifizierte v1.7-Quellen werden privat gesichert und verschoben. Unbekannte Konflikte führen zum Abbruch; Sitzungen werden nicht beendet. Protokolle, Laufzeitdaten, Vendor-Binärdateien, Benutzerregeln und Arbeitsordner bleiben erhalten. Nur bekannte Symlinks dieses Projekts werden aktualisiert. Backup-Pfad aufbewahren; PATH-Skript in vorhandenen Shells erneut laden. Für reine Repository-Migration `--no-links`, unter WSL2 `windows/install.ps1 -Migrate` verwenden.
