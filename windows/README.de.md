# Installation und Verwendung unter Windows (WSL2)

[한국어](README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md) · [Hauptanleitung](../docs/README.de.md)

Native Windows-Anwendungen und -CLI werden nicht unterstützt. **Die Linux-CLI und der Filter werden gemeinsam unter Ubuntu oder Debian in WSL2 auf Windows installiert und ausgeführt.** Der separate Linux-Netzwerk-Namensraum macht Änderungen an der systemweiten Windows-Firewall, dem Zertifikatsspeicher und den Netzwerkeinstellungen überflüssig. Steht WSL2 nicht zur Verfügung oder schlägt die Netzwerkisolierungsprüfung fehl, wird die CLI nicht gestartet. Es erfolgt kein automatischer Wechsel zur ungeschützten Windows-CLI.

## 1. WSL2 vorbereiten

In PowerShell:

```powershell
wsl --list --verbose
```

Falls noch keine Distribution installiert ist, diese selbst gemäß der [offiziellen WSL-Installationsanleitung von Microsoft](https://learn.microsoft.com/windows/wsl/install) installieren.

```powershell
wsl --install -d Ubuntu
```

Gegebenenfalls Windows neu starten, Ubuntu öffnen und ein normales Linux-Benutzerkonto erstellen. Prüfen, dass bei `wsl --list --verbose` die VERSION **2** lautet. Bei einem anderen Distributionsnamen (z. B. `Ubuntu-24.04` oder `Debian`) diesen mit der Option `-Distro` in den nachfolgenden Befehlen angeben. WSL1 wird nicht unterstützt.

## 2. Windows-Programme aus WSL deaktivieren (Interop)

Windows-Programme können die Linux-Netzwerkisolierung umgehen. Deshalb muss Interop für die betreffende WSL-Distribution deaktiviert werden.

Im Ubuntu-/Linux-Terminal `sudoedit /etc/wsl.conf` ausführen und die folgenden Optionen setzen. Bereits vorhandene Einstellungen beibehalten.

```ini
[interop]
enabled=false
appendWindowsPath=false
```

Ist der Abschnitt bereits vorhanden, keinen zweiten anlegen, sondern die vorhandenen Werte ändern. Diese Einstellung betrifft alle WSL-Vorgänge in der jeweiligen Distribution. So können aus Linux zum Beispiel `notepad.exe`, `powershell.exe` und Windows-VS-Code-Befehle nicht mehr direkt aufgerufen werden. Wer bestehende Workflows nicht beeinträchtigen möchte, kann eine dedizierte WSL2-Distribution verwenden.

Laufende Arbeiten in WSL speichern. Dann in Windows PowerShell nur die jeweilige Distribution beenden und wieder starten:

```powershell
wsl --terminate Ubuntu
wsl -d Ubuntu
```

Ist ein kompletter WSL-Neustart erforderlich, zuerst alle Arbeiten speichern und danach `wsl --shutdown` verwenden. Das Installationsskript schreibt diese Einstellungen nicht selbst und erzwingt keine Beendigung von WSL.

Falls nach der Konfiguration und dem Neustart `Windows interop is still active` erscheint, den tatsächlichen Zustand in Ubuntu prüfen. Alle `WSLInterop*`-Einträge müssen deaktiviert sein. Die [sitzungsbezogene Deaktivierung von Microsoft](https://learn.microsoft.com/en-us/windows/wsl/filesystems#disable-interop) kann verwendet werden. Sie betrifft die WSL-Arbeit in der Distribution; nach Neustart erneut prüfen. Die Sicherheitsprüfung nicht umgehen.

```bash
for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do
  [ -f "$f" ] || continue
  printf '%s: ' "$f"; head -n 1 "$f"
done
sudo sh -c 'for f in /proc/sys/fs/binfmt_misc/WSLInterop*; do [ -f "$f" ] || continue; echo 0 > "$f" || exit 1; done'
```

## 3. Installation

In der Linux-Distribution werden Python 3.9 oder neuer, bubblewrap, uv und die gewünschten **Linux-Versionen** der Claude-Code-, Codex- oder Antigravity-CLI benötigt. uv nach der [offiziellen Installationsanleitung](https://docs.astral.sh/uv/getting-started/installation/) installieren. Die jeweiligen Linux-CLI gemäß den offiziellen Anleitungen der KI-Anbieter installieren. Anmeldung siehe Abschnitt 5. Die Windows-Versionen der Programme können nicht ersatzweise verwendet werden.

In Ubuntu nur die benötigten offiziellen Linux-CLI installieren. Unter Windows installiertes uv und Windows-CLI stehen nicht stellvertretend in WSL zur Verfügung.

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

Das Filterprojekt auf einem regulären lokalen Windows-Laufwerk entpacken. In PowerShell in den Projektordner wechseln und ausführen:

```powershell
.\windows\install.ps1 -Distro Ubuntu
```

Falls grundlegende Linux-Pakete wie Python oder bubblewrap noch nicht installiert sind, ausdrücklich die entsprechende Option angeben:

```powershell
.\windows\install.ps1 -Distro Ubuntu -InstallPrerequisites
```

Nur mit dieser Option wird unter Linux `sudo apt-get` ausgeführt; dabei kann das Linux-Benutzerpasswort abgefragt werden. Es werden weder Windows-Funktionen noch WSL automatisch installiert; Zertifikatsspeicher und Firewall bleiben unverändert. Falls die PowerShell-Ausführungsrichtlinie den Skriptstart blockiert, die Datei zunächst prüfen und danach ausführen oder das Projekt im Linux-Terminal entsprechend den Vorgaben der Organisation installieren. Die systemweite Windows-Ausführungsrichtlinie muss nicht verändert werden.

Installiert wird nach `~/.local/share/ai-privacy-filter` in der WSL-Distribution. Nur die in der Freigabeliste des Quellcodepakets ausdrücklich genannten Dateien werden in das Linux-Homeverzeichnis kopiert. **Vorhandene macOS-Protokolle, Sitzungen, Schlüssel, Zertifikate, Programme, vendor-Verzeichnisse und Laufzeitdaten werden nicht übertragen.** Bei einem Installationsfehler kann dasselbe Paket erneut ausgeführt werden. Weicht der Quellcode von einer vorhandenen Installation ab, bricht die Installation ab, statt diese zu überschreiben. Für ein Upgrade zuerst alle geschützten Sitzungen beenden, das vorhandene Installationsverzeichnis umbenennen und als Sicherung aufbewahren, danach neu installieren.

Wer die Schutzprüfung gleich bei der Installation durchführen möchte, kann `-Check` hinzufügen. Auch nach der Installation wird jeder CLI-Start abgebrochen, sobald die Netzwerkisolierungs- oder Proxyprüfung fehlschlägt.

## 4. Starten, Status prüfen und Protokolle anzeigen

Beispiel: Das Linux-Projekt liegt im Homeverzeichnis unter `~/my-project`. In PowerShell:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider codex -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider antigravity -WorkingDirectory '~/my-project'
```

CLI-Argumente als ausdrückliches Array übergeben:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -ArgumentList @('--resume')
.\windows\run.ps1 -Distro Ubuntu -Provider codex -ArgumentList @('resume','--last')
```

`-WorkingDirectory` erwartet einen Linux-Pfad; standardmäßig wird das Homeverzeichnis des WSL-Benutzers verwendet. Das aktuelle Windows-Verzeichnis wird nicht automatisch als Arbeitsverzeichnis übernommen. Empfohlen wird, auch die Projekte im Linux-Homeverzeichnis von WSL abzulegen. Im Linux-Terminal lassen sich außerdem `claude-filtered`, `codex-filtered` und `agy-filtered` direkt aufrufen. Der bisherige Befehl `antigravity-filtered` bleibt als kompatibler Alias erhalten.

Optional können die gewohnten Befehle `claude`, `codex` und `agy` im Linux-Terminal mit dem Filter versehen werden:

```sh
source ~/.local/share/ai-privacy-filter/enable-filter-path.sh
claude
codex
agy
# Rückgängig machen (z. B. vor Anmeldung oder Update, falls erforderlich)
source ~/.local/share/ai-privacy-filter/disable-filter-path.sh
```

Die explizite, optionale PATH-Integration wirkt nur in der aktuellen Linux-Shell und in Skripten, die deren PATH erben. Keine dauerhaften Shell-Startdateien oder Einstellungen werden geändert. Absolute Aufrufe der ursprünglichen Programme bleiben unverändert. Bei einer fehlgeschlagenen Schutzprüfung gibt es keinen ungeschützten Rückfall.

Mehrere parallele Sitzungen (auch desselben Anbieters) sind möglich. Jede geschützte Sitzung verwendet einen eigenen temporären Proxy-Port, eine eigene temporäre CA und eine Momentaufnahme der Filterregeln. Der Ressourcenverbrauch wächst mit der Zahl aktiver Sitzungen. Beim Start wird die Sitzungs-ID ausgegeben; damit lässt sich gezielt eine einzelne Sitzung beenden.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action check -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action status -Provider all
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider claude -ArgumentList @('--summary')
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex -ArgumentList @('--follow')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude -ArgumentList @('SESSION_ID')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider all
```

Die Stop-Befehle beenden ausschließlich die vom Filter überwachten CLI-Sitzungen, nicht die normalen Windows-Anwendungen und auch nicht WSL insgesamt. Ohne Sitzungs-ID beendet `stop` alle geschützten Sitzungen des angegebenen Anbieters. Mit Sitzungs-ID wird nur diese eine Sitzung beendet (`SESSION_ID` durch die tatsächliche ID ersetzen). `-Action stop -Provider all` beendet alle zum Zeitpunkt des Befehls erfassten Sitzungen, aber nicht solche, die später gestartet werden. Die Proxy-Blockierungsprotokolle verbleiben in der Linux-Installationsumgebung.

Für verschachtelte Aufrufe eines anderen Anbieters in der WSL-Linux-Shell ausdrücklich `source ~/.local/share/ai-privacy-filter/enable-filter-path.sh --cross-provider` verwenden. Für einen einzelnen PowerShell-Start `-Action run -Provider claude -ArgumentList @('--privacy-cross-provider')` übergeben. Diese Option kombiniert die gewöhnlichen API-Freigabelisten der drei Anbieter und erweitert dadurch die Anbietergrenze; Analysepfade und nicht freigegebene Routen bleiben blockiert.

Auch in Bash-/Zsh-Startdateien unter WSL kann `--quiet` ausschließlich erfolgreiche Aktivierungsmeldungen ausblenden. Fehler und Schutzregeln bleiben unverändert.

## 5. Erstanmeldung und Fehlerbehebung

Zuerst geschützt anmelden. Falls der Browser nicht automatisch öffnet, die angezeigte URL im Windows-Browser manuell öffnen; den Code niemals weitergeben.

- **Claude:** Die zwei beobachteten GET-Verbindungsprüfungen `https://api.anthropic.com/api/hello` und `https://platform.claude.com/v1/oauth/hello` sind ab v1.8.1 exakt, ohne Query und Body erlaubt. Frühere manuelle Ausnahmen bei Bedarf im normalen Ubuntu-Terminal per `APPROVE` entfernen und Sitzungen neu starten.
- **Codex:** Der geschützte Gerätecode-Login blieb trotz Freigabe beider Auth-Endpunkte nach erfolgreicher Browseranmeldung hängen; Ursache ungeklärt. Gerätecode in den ChatGPT-Sicherheitseinstellungen bzw. Organisationsrichtlinien prüfen. Der unten genannte normale Login funktionierte, ist jedoch ungeschützt. Danach nur geschützt chatten. Die beiden POST-Gerätecode-Routen bleiben standardmäßig gesperrt.
- **Antigravity:** `agy login --help` prüfen, `agy-filtered login --no-browser` verwenden und anschließend mit `agy-filtered` chatten. Nutzer meldete Erfolg.

Alte manuelle Claude-Ausnahmen nur entfernen, falls vorhanden:

```bash
ai-privacy-filter route remove GET https://api.anthropic.com/api/hello
ai-privacy-filter route remove GET https://platform.claude.com/v1/oauth/hello
```

Manuelle Anmeldung nur bei Codex-Anmeldeproblemen (ungeschützter Schritt):

```bash
# Ensure this shell is not using the filter PATH shims:
source ~/.local/share/ai-privacy-filter/disable-filter-path.sh
codex login --device-auth
codex-filtered
```

Falls beim früheren Test Gerätecode-Ausnahmen für Codex hinzugefügt wurden, bei Nichtbedarf ebenfalls entfernen. Betroffene Sitzungen neu starten.

```bash
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/usercode
ai-privacy-filter route remove POST https://auth.openai.com/api/accounts/deviceauth/token
```

Bei einem 403 oder anderen Fehlern das Protokoll der blockierten Anfragen prüfen. Keine unbekannten Pfade blind freigeben und den Filter nicht vollständig ausschalten.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex
```

Realer Ubuntu-WSL2-Test am 01.01.2027: Installation und Isolations-Selbsttests bestanden; Claude Code 2.1.358 nach Verbindungs-Ausnahmen nutzbar; Codex geschützter Chat nach normaler Anmeldung und Antigravity laut Nutzer erfolgreich. Fortbestand nach WSL-Neustart, geschützte Codex-Erstanmeldung und realer Windows-Nachtest dieser Aktualisierung noch nicht verifiziert. Selbsttest-Logs enthalten synthetische Anfragen.

## Einschränkungen

- Native Windows-CLI und Desktop-Anwendungen sind nicht durch diesen Filter geschützt.
- Je nach WSL2-Kernel, Distribution und Unterstützung für User-Namespaces kann bubblewrap möglicherweise nicht funktionieren. Bei fehlgeschlagener Isolierung nicht versuchen, die CLI ungeschützt zu starten.
- Der Filter soll nicht erlaubte HTTP(S)-Endpunkte und direkte Verbindungen blockieren. Er kann nicht Informationen innerhalb erlaubter Modellanfragen oder die Speicherung beziehungsweise Auditprotokolle der Anbieter und Organisationen verhindern oder löschen.
- Ein realer Ubuntu-WSL2-Test war wie oben beschrieben erfolgreich; keine Garantie für andere Windows-/WSL-Konfigurationen.
