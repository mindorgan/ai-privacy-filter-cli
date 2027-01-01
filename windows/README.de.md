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

## 3. Installation (v1.3)

In der Linux-Distribution werden Python 3.9 oder neuer, bubblewrap, uv und die gewünschten **Linux-Versionen** der Claude-Code-, Codex- oder Antigravity-CLI benötigt. uv nach der [offiziellen Installationsanleitung](https://docs.astral.sh/uv/getting-started/installation/) installieren. Die jeweiligen Linux-CLI gemäß den offiziellen Anleitungen der KI-Anbieter installieren und sich anmelden. Die Windows-Versionen der Programme können nicht ersatzweise verwendet werden.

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

`-WorkingDirectory` erwartet einen Linux-Pfad; standardmäßig wird das Homeverzeichnis des WSL-Benutzers verwendet. Das aktuelle Windows-Verzeichnis wird nicht automatisch als Arbeitsverzeichnis übernommen. Empfohlen wird, auch die Projekte im Linux-Homeverzeichnis von WSL abzulegen. Im Linux-Terminal lassen sich außerdem `claude-filtered`, `codex-filtered` und `antigravity-filtered` direkt aufrufen.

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

## Einschränkungen

- Native Windows-CLI und Desktop-Anwendungen sind nicht durch diesen Filter geschützt.
- Je nach WSL2-Kernel, Distribution und Unterstützung für User-Namespaces kann bubblewrap möglicherweise nicht funktionieren. Bei fehlgeschlagener Isolierung nicht versuchen, die CLI ungeschützt zu starten.
- Der Filter soll nicht erlaubte HTTP(S)-Endpunkte und direkte Verbindungen blockieren. Er kann nicht Informationen innerhalb erlaubter Modellanfragen oder die Speicherung beziehungsweise Auditprotokolle der Anbieter und Organisationen verhindern oder löschen.
- Installation und Ausführung unter WSL2 müssen noch in einer realen Windows-Umgebung getestet werden. Die PowerShell-Skripte und WSL2-Ausführungspfade lassen sich unter macOS nicht praktisch überprüfen.
