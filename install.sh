#!/bin/sh
# Installiert oder aktualisiert joinbot. Als root im Verzeichnis des Repos ausführen:
#   sudo ./install.sh
# Vorhandene /etc/joinbot.conf und /etc/joinbot.env bleiben unangetastet.
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" -eq 0 ] || { echo "Bitte als root ausführen (sudo ./install.sh)" >&2; exit 1; }
command -v python3 >/dev/null || { echo "python3 fehlt" >&2; exit 1; }

id joinbot >/dev/null 2>&1 || useradd --system --home-dir /opt/joinbot --shell /usr/sbin/nologin joinbot
install -d /opt/joinbot
if [ "$(pwd -P)" = "$(cd /opt/joinbot && pwd -P)" ]; then
    # Das Repo liegt selbst in /opt/joinbot, es gibt nichts zu kopieren
    chmod 755 joinbot.py update-bnetza.sh
else
    install -m 755 joinbot.py update-bnetza.sh /opt/joinbot/
fi
install -d -o joinbot -g joinbot /var/lib/joinbot

if [ ! -e /etc/joinbot.conf ]; then
    install -m 644 joinbot.conf.example /etc/joinbot.conf
    echo "Neu: /etc/joinbot.conf  -> admin_chat eintragen"
fi
if [ ! -e /etc/joinbot.env ]; then
    (umask 077; echo "JOINBOT_TOKEN=" > /etc/joinbot.env)
    echo "Neu: /etc/joinbot.env   -> Token vom BotFather eintragen"
fi

if command -v systemctl >/dev/null 2>&1 && [ -d /etc/systemd/system ]; then
    install -m 644 joinbot.service /etc/systemd/system/joinbot.service
    systemctl daemon-reload
    if systemctl is-active --quiet joinbot; then
        systemctl restart joinbot
        echo "joinbot neu gestartet."
    else
        echo "Starten mit: systemctl enable --now joinbot"
    fi
fi
