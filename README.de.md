# Alphatronics AlphaVision für Home Assistant

<img src="custom_components/alphavision/brand/icon.png" alt="Alphatronics" width="96" align="right">

*[English](README.md) · [Nederlands](README.nl.md) · [Español](README.es.md) · Deutsch*

Schalten Sie eine **Alphatronics AlphaVision ML** Alarmzentrale aus Home Assistant scharf und unscharf und behalten
Sie alles im Blick, über die generische Schnittstelle der Zentrale in Ihrem lokalen Netzwerk. Die **AlphaVision XL**
nutzt dieselbe Schnittstelle und sollte ebenfalls funktionieren, ist aber noch nicht getestet (siehe
[COMPATIBILITY.md](COMPATIBILITY.md)).

> Unabhängiges Community-Projekt, **nicht mit Alphatronics verbunden oder von Alphatronics unterstützt**. Nutzung auf
> eigenes Risiko; nicht zertifiziert für professionelle oder versicherte Sicherheitsanwendungen. Markennamen gehören
> ihren Inhabern. Lesen Sie vor der Nutzung [DISCLAIMER.md](DISCLAIMER.md) (Englisch).

## Was es kann

- **Alarmzentralen-Entitäten:** eine pro Bereich und *Gesamtsystem* mit **Abwesend** (alle Bereiche) und
  **Zuhause / Nacht** (die gewählten Bereiche). Die Bereiche werden aus der Zentrale gelesen.
- **Zonen:** jede Zone ist ein Sensor (Tür, Fenster, Rauch, Bewegung, Glasbruch, Wasser, CO, Panik), auch im
  unscharfen Zustand. Jede Zone ist ein eigenes Gerät, verbunden mit der Zentrale; beginnt ihr Name mit einer
  Raumnummer ("0.08 PIR KÜCHE"), kommt sie in den Bereich mit dieser Nummer und heißt dort ohne Nummer ("PIR KÜCHE"). Sabotage und Abdeckung separat, mit einem
  Reparaturhinweis bei Sabotage.
- **Feuer und Einbruch getrennt:** Sensoren *Feueralarm* und *Einbruchalarm* (Beispiele in
  [examples/automations.yaml](examples/automations.yaml)).
- **Bereit zum Scharfschalten** pro Bereich, **live** (Ereignis `alphavision_event`), **Gehtest** mit Meldung pro
  Zone (`alphavision_walk_test`, sendet nichts an die Zentrale), **wer** zuletzt geschaltet hat.
- **Alarm aufs Handy:** ein Blueprint für eine kritische Push-Mitteilung mit Ton und den Tasten „Ich kümmere mich“,
  „Kann nicht“ und „112 anrufen“, Unscharf mit Code, einer Meldung, wenn niemand reagiert, und eigenem Ton pro
  Alarmart. Ein zweiter Blueprint meldet Sabotage, Störungen und die Verbindung zur Zentrale, auch an den Errichter.
  Siehe [Alarm on your phone](README.md#alarm-on-your-phone) (Englisch).
- **Störungen:** Sensoren für Netzausfall, Akku und Sabotage der Zentrale, Melder oder Sirene mit schwacher Batterie
  oder Sabotage, fehlende Funkgeräte, Funkstörung, Kommunikationsstörungen, verschmutzte Rauchmelder und die
  Verbindung zu mySmartControl. Unbekannt bis zur ersten Meldung; nach einem Neustart bleibt der letzte Zustand.
- **Daten der Zentrale:** Firmware, Modell, Seriennummer und MAC-Adresse auf der Geräteseite, die Uhr der Zentrale als
  Sensor und eine Taste *Uhr der Zentrale stellen* (nur auf Knopfdruck). Beim Hinzufügen wird die Zentrale im Netzwerk
  gesucht. **Ausgänge** (standardmäßig aus, experimentell): nur selbst genannte, nie ein Sirenenausgang.
- **Nach Zeitplan:** ein Blueprint, der zu festen Zeiten scharf- und unscharfschaltet, mit Warnung vorab;
  unscharf nur wenn scharf, nie während eines Alarms. Die Zeitschaltuhr der Zentrale ist über diese Schnittstelle
  nicht erreichbar.
- **Optional:** Code beim Scharf- und/oder Unscharfschalten abfragen (getrennt; standardmäßig aus), Zonen sperren
  (standardmäßig aus, nie für Brandzonen), Alarmspeicher löschen (experimentell).
- **Hinweise**, wenn die Zentrale belegt oder nicht erreichbar ist; **virtuelles Bedienteil** in
  [examples/dashboard-keypad.yaml](examples/dashboard-keypad.yaml).
- **Sprachen:** Englisch, Niederländisch, Spanisch und Deutsch.

Es liest nicht den Verlauf der Zentrale, zeigt nicht die Anzeige des Bedienteils, löst keine Sirene aus und ändert
nicht die Programmierung.

## In der Zentrale

Generische Schnittstelle aktivieren: **TCP**, Verschlüsselung **Basic**, Port **6502**, ein Schlüssel mit bis zu 16
Zeichen; ein eigener **Benutzercode** für Home Assistant; eine feste IP-Adresse. Die Zentrale akzeptiert **nur eine
Verbindung**: Deaktivieren Sie die Integration während der Wartung mit der Installationssoftware.

## Installation mit HACS

1. **HACS › ⋮ › Benutzerdefinierte Repositories**,
   `https://github.com/Virki-Workspace/ha-alphavision` einfügen, Typ **Integration**.
2. **Alphatronics AlphaVision** suchen, **Herunterladen**, Home Assistant neu starten.
3. *Einstellungen › Geräte & Dienste › Integration hinzufügen*, **Alphatronics AlphaVision**.

Mehr: [README.md](README.md) (Englisch), [PROTOCOL.md](PROTOCOL.md). Produktinformationen und Firmware:
[Website von Alphatronics](https://www.alphatronics.nl/), über Ihren Errichter.
