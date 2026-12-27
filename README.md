# Hamsterliste

Checkliste für Plüschhamster mit Fotos, fürs Handy gemacht.

## Funktionen

- Hamster abhaken, suchen und nach Serie oder „Fehlt noch“ filtern
- Fotos hinzufügen, neue Hamster nachtragen
- Liste verschicken: als PDF-Tabelle (mit oder ohne Bilder), als Text oder als Webseite mit Bildern

## Start auf Unraid

```
mkdir -p /mnt/user/appdata/hamsterliste/data
chown -R 99:100 /mnt/user/appdata/hamsterliste/data
docker run -d --name hamsterliste --restart unless-stopped \
  --read-only --cap-drop ALL --security-opt no-new-privileges \
  -p 8775:8080 -v /mnt/user/appdata/hamsterliste/data:/data \
  ghcr.io/shakanuga/hamsterliste:latest
```

Danach `http://SERVER-IP:8775` öffnen. Ist Port 8775 belegt, die erste Zahl bei `-p` ändern.

Das Image wird bei jeder Änderung auf `main` und einmal pro Woche neu gebaut.

## Zugriff

Die App hat keinen eigenen Login: Wer die Adresse erreicht, kann Haken setzen und die Liste ändern. Deshalb nur im Heimnetz oder VPN nutzen oder einen Login davorschalten, nicht offen ins Internet stellen.

## Daten

Haken und Fotos liegen in `data/`. Diesen Ordner sichern. Er ist in `.gitignore` eingetragen und landet nicht im Git-Repo.

`katalog.txt` wird nur beim ersten Start eingelesen. Danach Hamster in der App über „Liste bearbeiten“ ändern.
