# Alphatronics AlphaVision voor Home Assistant

<img src="custom_components/alphavision/brand/icon.png" alt="Alphatronics" width="96" align="right">

*[English](README.md) · Nederlands · [Español](README.es.md) · [Deutsch](README.de.md)*

Schakel een **Alphatronics AlphaVision ML** alarmcentrale in en uit en volg alles vanuit Home Assistant, via de
generieke interface van de centrale op je eigen netwerk. De **AlphaVision XL** gebruikt dezelfde interface en zou ook
moeten werken, maar is nog niet getest (zie [COMPATIBILITY.md](COMPATIBILITY.md)).

> Onafhankelijk gemeenschapsproject, **niet verbonden aan of goedgekeurd door Alphatronics**. Gebruik op eigen risico;
> niet gecertificeerd voor professioneel of verzekerd beveiligingsgebruik. Merknamen zijn van hun eigenaars. Lees
> [DISCLAIMER.md](DISCLAIMER.md) (Engels) voor gebruik.

## Wat het doet

- **Alarmpanelen:** één per sectie, plus *Hele systeem* met **Afwezig** (alle secties) en **Thuis / Nacht** (de secties
  die je kiest, bijvoorbeeld alleen de begane grond). De secties worden uit de centrale gelezen.
- **Zones:** elke zone is een sensor (deur, raam, rook, beweging, glasbreuk, water, CO, paniek), ook als het alarm uit
  staat: gebruik je magneetcontacten en bewegingsmelders voor licht en automatiseringen. Elke zone is een eigen
  apparaat, gekoppeld aan de centrale: een zone waarvan de naam met een kamernummer begint ("0.08 PIR KEUKEN") komt in
  de ruimte met dat nummer ("0.08 - Keuken") en heet daar zonder nummer ("PIR KEUKEN"). Sabotage en afdekking zijn aparte diagnosesensoren, met een melding bij
  *Reparaties* zolang een melder gesaboteerd is.
- **Brand en inbraak apart:** sensoren *Brandalarm* en *Inbraakalarm*, zodat elk eigen licht en spraak krijgt
  (voorbeelden in [examples/automations.yaml](examples/automations.yaml)).
- **Gereed om in te schakelen** per sectie: zie of er nog een deur of raam open staat.
- **Live:** wijzigingen en gebeurtenissen komen binnen een paar seconden door, ook als gebeurtenis
  `alphavision_event` en in *Laatste gebeurtenis*.
- **Looptest:** zet hem aan, loop langs alle melders en zie welke zones wel en niet iets zagen; per zone een seintje
  (`alphavision_walk_test`), bijvoorbeeld om de zonenaam te laten uitspreken. Stuurt niets naar de centrale, dus
  geen sirene.
- **Alarm op je telefoon:** een blueprint voor een kritiek pushbericht met geluid, ook bij stil of Niet storen, met
  de knoppen **Ik pak het op**, **Kan niet** en **Bel 112**, uitschakelen met code, een bericht als niemand reageert
  en een eigen geluid per soort alarm. Een tweede blueprint meldt sabotage, storingen en de verbinding met de
  centrale, ook aan de installateur. Zie [Alarm on your phone](README.md#alarm-on-your-phone) (Engels).
- **Storingen:** sensoren voor 230V-uitval, accu en sabotage van de centrale, een melder of sirene met lege batterij
  of sabotage, een draadloos apparaat dat niet meer gezien wordt, radiostoring, communicatiestoringen, een rookmelder
  die schoon moet en de verbinding met mySmartControl. Onbekend tot de eerste melding; na een herstart blijft de laatste
  stand staan.
- **Gegevens van de centrale:** firmware, model, serienummer en MAC-adres op de apparaatpagina, de klok van de centrale
  als sensor en een knop *Klok centrale gelijkzetten* (alleen als je erop drukt).
- **Vindt de centrale:** bij het toevoegen zoekt de integratie de centrale op het netwerk en vult adres en poort in.
- **Op schema:** een blueprint die op vaste tijden in- en uitschakelt, met een waarschuwing vooraf; uitschakelen
  alleen als het alarm aan staat, nooit tijdens een alarm. De schakelklok van de centrale zelf is via deze koppeling
  niet te lezen of te wijzigen.
- **Uitgangen** (standaard uit, experimenteel): alleen uitgangen die je zelf noemt en die in de centrale voor
  mySmartControl/GI zijn ingesteld; nooit een sirene-uitgang.
- **Wie het deed:** de alarmpanelen tonen wie het laatst in- of uitschakelde.
- **Optioneel:** code vragen bij inschakelen en/of uitschakelen (apart; standaard uit), overbruggen (standaard uit,
  nooit voor brandzones), alarmgeheugen wissen (experimenteel).
- **Meldingen:** een melding bij *Reparaties* als de centrale bezet of onbereikbaar is; Home Assistant vraagt de
  sleutel opnieuw als de centrale die niet meer accepteert.
- **Virtueel bediendeel:** een kant-en-klaar dashboard in [examples/dashboard-keypad.yaml](examples/dashboard-keypad.yaml),
  bijvoorbeeld voor een tablet aan de wand in een ruimte zonder bediendeel.
- **Talen:** Engels, Nederlands, Spaans en Duits; Home Assistant volgt de taal van de gebruiker. Zonenamen verschijnen
  zoals ze in de centrale staan.

Wat het **niet** doet: de geschiedenis van de centrale lezen (alleen live gebeurtenissen vanaf het verbinden), het
scherm van het bediendeel tonen, de sirene laten afgaan of de programmering van de centrale wijzigen.

## Eerst op de centrale

De installateur (of jij, met installateurstoegang) zet de generieke interface aan:

1. **Generieke interface:** aan, **TCP**, versleuteling **Basic**, poort **6502**, een sleutel van maximaal 16 tekens.
2. Een **gebruikerscode** die de gewenste secties mag in- en uitschakelen. Gebruik een aparte gebruiker voor Home
   Assistant, dan zie je in het logboek van de centrale wat via Home Assistant ging.
3. Een vast IP-adres voor de centrale.

De centrale accepteert **één verbinding tegelijk**. Zolang Home Assistant verbonden is, kan de installatiesoftware geen
verbinding maken: schakel de integratie uit (*⋮ › Uitschakelen*) voor onderhoud en daarna weer aan.

## Installeren via HACS

1. Open in Home Assistant **HACS**, dan **⋮ › Aangepaste repositories**.
2. Plak `https://github.com/Virki-Workspace/ha-alphavision`, type **Integratie**, **Toevoegen**.
3. Zoek **Alphatronics AlphaVision**, open het en kies **Downloaden**. Herstart Home Assistant.
4. *Instellingen › Apparaten en diensten › Integratie toevoegen*, zoek **Alphatronics AlphaVision** en vul adres, poort,
   sleutel en (optioneel) de gebruikerscode in.

**Updates** verschijnen onder *Instellingen › Updates*. Na een update Home Assistant herstarten.

Kom je van de integratie `unii`? Verwijder die eerst; deze integratie heeft een eigen naam (`alphavision`).

## Goed om te weten

- Zonder opgeslagen gebruikerscode vraagt Home Assistant altijd om een code.
- Testen: in- en uitschakelen binnen de uitloopvertraging en de meldkamer vooraf waarschuwen. De looptest is veilig.
- Een paniekknop kan niet via deze interface. Met een relais op een vrije ingang, geprogrammeerd als 24-uurs
  paniekzone, kan Home Assistant toch echt alarm geven.
- Diagnosegegevens (*⋮ › Diagnose downloaden*) bevatten geen codes, sleutel of adres.

Meer: alle opties in [README.md](README.md) (Engels), hoe de interface werkt in [PROTOCOL.md](PROTOCOL.md).
Productinformatie en firmware-updates: [website van Alphatronics](https://www.alphatronics.nl/), via je installateur.
