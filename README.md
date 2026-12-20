# joinbot – Beitrittsanfragen für Telegram-Gruppen prüfen

Wer einer der Gruppen beitreten will, wird vom Bot privat befragt:

1. Vorname
2. Rufzeichen
3. Ort
4. Erzähl uns etwas über dich

Das Rufzeichen wird gegen die eigene Liste, die Rufzeichenliste der BNetzA und
RadioID geprüft. Das Ergebnis landet in der Admin-Gruppe:

```
🆕 Beitrittsanfrage FM-Funknetz
👤 Max (@maxfunk), ID 123456789

Vorname: Max
Rufzeichen: DL1ABC
Ort: Erfurt
Über sich: Bin seit 2010 QRV und nutze SvxLink.

Prüfung
✅ Eigene Liste: gefunden
✅ BNetzA: DL1ABC, A, Max Mustermann; Hauptstr. 1, 99084 Erfurt
❌ RadioID: kein Eintrag

[ ✅ Freischalten ]  [ ❌ Ablehnen ]
```

Ein Klick schaltet frei oder lehnt ab, der Anfragende bekommt Bescheid, und in
der Karte steht danach, wer wann entschieden hat.

- **Niemand kommt ohne Entscheidung eines Admins rein.** Die Prüfung ist nur
  eine Hilfe für die Admins. (`auto_approve` je Gruppe ist möglich, aber aus.)
- **Jede Gruppe wird für sich gewertet.** Wer in einer Gruppe freigeschaltet
  ist, wird für die nächste neu befragt und neu entschieden.
- Der Bot warnt, wenn ein Rufzeichen in derselben Gruppe schon von einem
  anderen Telegram-Konto benutzt wurde oder derselbe Nutzer schon einmal
  abgelehnt wurde.
- Die Admin-Gruppe erfährt sofort von jeder Anfrage, auch bevor die Fragen
  beantwortet sind. Antwortet jemand 24 Stunden nicht oder bricht ab, bekommt
  der Hinweis die Knöpfe, und ihr könnt ohne Angaben entscheiden.
- Wer keinen Telegram-Benutzernamen (@name) hat, bekommt statt der Fragen den
  Hinweis, einen anzulegen und sich dann mit `/start` zu melden
  (`require_username`, abschaltbar).
- Abgelehnt wird nur durch einen Admin. Wer mit `/abbrechen` aufhört oder
  24 Stunden nicht antwortet, kann die Fragen jederzeit mit `/start` neu
  beginnen. (Nach einer Ablehnung lässt Telegram keine neue Anfrage zu.)
- Entscheidet ein Admin direkt in Telegram am Bot vorbei, schließt der Bot die
  Karte.

Die Listenprüfung zeigt, ob es das Rufzeichen gibt und auf wen es eingetragen
ist. Sie beweist nicht, dass der Anfragende der Inhaber ist. Dafür stehen Name
und Ort aus den Listen direkt neben den Angaben des Nutzers.

## Einrichtung in Telegram

1. Beim [@BotFather](https://t.me/BotFather) einen Bot anlegen, Token notieren.
2. Den Bot in jede der Gruppen als **Admin** holen, mit dem Recht
   **„Nutzer einladen“** (ohne dieses Recht bekommt er keine Anfragen).
3. In jeder Gruppe **„Neue Mitglieder genehmigen“** einschalten
   (Gruppe bearbeiten → Gruppentyp). Bei privaten Gruppen stattdessen einen
   Einladungslink mit „Admin-Genehmigung erforderlich“ verwenden.
4. Eine Admin-Gruppe anlegen (oder die bestehende nehmen), den Bot hineinholen
   und `/id` schreiben. Die Zahl kommt als `admin_chat` in die Konfiguration.

Öffentliche Gruppen (mit @name) bleiben dabei für jeden ohne Beitritt lesbar;
schreiben kann nur, wer freigeschaltet wurde.

## Installation

Python 3.9 oder neuer, keine weiteren Pakete. Auf dem Server:

```bash
git clone https://github.com/dj1jay/joinbot.git
cd joinbot
sudo ./install.sh
```

`install.sh` legt den Benutzer `joinbot` an, kopiert den Bot nach
`/opt/joinbot` und legt `/etc/joinbot.conf`, `/etc/joinbot.env` und die
systemd-Unit an. Danach:

1. Token in `/etc/joinbot.env` eintragen: `JOINBOT_TOKEN=123456:ABC...`
2. Starten und ins Log schauen (Befehle unten).
3. In der Admin-Gruppe `/id` schreiben, die Zahl als `admin_chat` in
   `/etc/joinbot.conf` eintragen und `sudo systemctl restart joinbot`.
   Solange die ID fehlt, lässt der Bot Anfragen unbearbeitet liegen.

```bash
sudo systemctl enable --now joinbot
```

```bash
journalctl -u joinbot -f
```

Beim Start meldet der Bot im Log, wenn er in einer Gruppe kein Admin ist oder
die Genehmigungspflicht dort nicht eingeschaltet ist.

Aktualisieren: `git pull`, dann wieder `sudo ./install.sh`. Konfiguration und
Token bleiben dabei erhalten, der Dienst wird neu gestartet.

## Listen

| Quelle | Einstellung | Hinweis |
|---|---|---|
| Eigene Liste | `[check] list`, je Gruppe zusätzlich `list` | Datei oder URL, beliebiges Textformat. Der Bot sucht nach Rufzeichen und zeigt die Zeile dazu. |
| BNetzA | `[check] bnetza` | Die BNetzA veröffentlicht nur ein PDF. `update-bnetza.sh <URL>` macht daraus die Textdatei (braucht `pdftotext`). Wird nur für deutsche Rufzeichen geprüft. |
| RadioID | `[check] radioid` | Einzelabfrage je Anfrage, zeigt Name, Ort und DMR-ID. |

Dateien werden neu gelesen, sobald sie sich ändern, URLs alle 24 Stunden.

## Befehle

In der Admin-Gruppe:

- `/offen` zeigt alle offenen Anfragen
- `/status` zeigt Gruppen und den Stand der Listen
- `/id` zeigt die Chat-ID (geht in jeder Gruppe)

Im Privat-Chat mit dem Bot: `/abbrechen` bricht die Fragen ab, `/start` beginnt sie neu.

## Tests

```bash
python3 -m unittest test_joinbot -v
```
