# Fleurop Deutschland – Gutscheinintegration für Odoo POS

![Odoo](https://img.shields.io/badge/Odoo-19.0-714B67)
![Status](https://img.shields.io/badge/Status-in%20Entwicklung-orange)

**Technischer Modulname:** `ast_fleurop_de_voucher`

Dieses Modul integriert Fleurop-Gutscheine in das Point of Sale (POS) von Odoo 19 / OCB. Es ermöglicht den Verkauf und die Einlösung von Fleurop-Gutscheinen direkt an der Kasse und bindet die externe Fleurop-Gutscheinverwaltung in den regulären Kassenabschluss ein.

Die Integration kommt ohne Änderungen am Odoo-/OCB-Core aus.

## Funktionsumfang

- Verkauf von Festwert- und Flexwertgutscheinen
- Vollständige Einlösung von Festwertgutscheinen
- Einlösung von Festwertgutscheinen mit Ausgabe eines Odoo-Geschenkgutscheins über den Restwert
- Betragsbezogene Einlösung von Flexwertgutscheinen mit verbleibendem Guthaben auf der Fleurop-Karte
- Eigene Fleurop-Zahlungsmethode im POS
- Abfrage von Kartenstatus, Guthaben und verfügbaren Buchungsaktionen über die Fleurop-Schnittstelle
- Anzeige des Ablaufdatums, sofern von der Schnittstelle geliefert
- Erfassung von Gutscheinnummern per Tastatur oder kompatiblem Barcode-Scanner
- Serverseitige Buchungsprüfung und separates Buchungsjournal
- Unterstützung der Testumgebung der Fleurop-Schnittstelle

Eine Wiederaufladung ist technisch vorgesehen, wird jedoch derzeit von Fleurop im getesteten Ablauf nicht angeboten. Die verfügbaren Aktionen richten sich nach dem von der Schnittstelle gelieferten Kartenstatus.

## Architektur

Fleurop-Gutscheine werden bewusst unabhängig von der Odoo-Loyalty-Gutscheinverwaltung verarbeitet:

| Vorgang | Umsetzung |
| --- | --- |
| Verkauf | Regulärer POS-Artikel mit Fleurop-Buchungsdaten |
| Einlösung | Eigene Fleurop-Zahlungsmethode |
| Festwert-Restbetrag | Regulärer Odoo-Geschenkgutschein über `pos_loyalty` |
| Flexwert-Restbetrag | Verbleibt auf der Fleurop-Karte |
| Externe Buchung | Fleurop-Schnittstelle mit serverseitigem Buchungsjournal |
| Gutscheindruck | Optional über das separate Modul `ast_giftcard_zpl` |
| Fiskalisierung | Über die vorhandene TSE-Integration |

Die Verantwortlichkeiten bleiben getrennt: Fleurop verwaltet Fleurop-Gutscheine, Odoo verwaltet eigene Geschenkgutscheine und die jeweiligen Zusatzmodule übernehmen Druck und Fiskalisierung.

## Voraussetzungen

- Odoo 19.0 / OCB
- Installiertes Point of Sale (`point_of_sale`)
- Installierte POS-Gutscheinverwaltung (`pos_loyalty`)
- Zugangsdaten und Berechtigung für die Fleurop-Schnittstelle
- POS-Konfiguration mit EUR als Währung

Optional:

- `ast_giftcard_zpl` für den automatischen Druck von Odoo-Geschenkgutscheinen auf einem Zebra-Drucker
- Eine geeignete TSE-Integration für den fiskalischen Betrieb in Deutschland

## Installation

1. Das Modulverzeichnis `ast_fleurop_de_voucher` in einen konfigurierten Odoo-Addons-Pfad übernehmen.
2. Odoo neu starten und die App-Liste aktualisieren.
3. Das Modul `ast_fleurop_de_voucher` installieren.
4. Die POS-Konfiguration entsprechend den folgenden Hinweisen einrichten.
5. Eine neue POS-Sitzung öffnen bzw. die POS-Oberfläche neu laden.

Ein bestehendes Modul kann über die übliche Odoo-Modulaktualisierung aktualisiert werden:

```bash
odoo-bin -c /pfad/zur/odoo.conf -d DATENBANK \
    -u ast_fleurop_de_voucher --stop-after-init
```

Der konkrete Programm- und Konfigurationspfad ist an die jeweilige Installation anzupassen.

## Konfiguration

In der jeweiligen POS-Konfiguration:

1. Fleurop-Integration aktivieren.
2. Zugangsdaten und Partnerkennung für die Fleurop-Schnittstelle hinterlegen.
3. Die Testumgebung auswählen.
4. Einen im POS verfügbaren Verkaufsartikel für Fleurop-Gutscheine hinterlegen (z. B. „Fleuracheque“).
5. Einen Restwertartikel hinterlegen, der einem aktiven Odoo-Geschenkgutscheinprogramm zugeordnet ist.
6. Eine Zahlungsmethode vom Typ Fleurop einrichten und der Kasse zuordnen.

Der Fleurop-Verkaufsartikel benötigt kein eigenes Odoo-Geschenkgutscheinprogramm. Der Restwertartikel hingegen verwendet ausdrücklich die reguläre Odoo-Geschenkgutscheinlogik.

Zugangsdaten gehören nicht in das Git-Repository.

## Bedienung

### Gutschein verkaufen

Den konfigurierten Fleurop-Verkaufsartikel auswählen, die Karte im Fleurop-Dialog erfassen und den angebotenen Verkaufsvorgang bestätigen. Der Gutscheinbetrag wird als Artikelpreis in den Auftrag übernommen. Die externe Buchung erfolgt im Rahmen der Kassenvalidierung.

### Festwertgutschein einlösen

Auf dem Zahlungsbildschirm die Fleurop-Zahlungsmethode auswählen und den Gutschein erfassen.

Beispiel:

| Position | Betrag |
| --- | ---: |
| Warenwert | 35,00 € |
| Fleurop-Festwertgutschein | 50,00 € |
| Neuer Odoo-Geschenkgutschein | 15,00 € |
| Gesamtbetrag des Auftrags | 50,00 € |
| Fleurop-Zahlung | 50,00 € |

Der Restwertartikel wird automatisch zum Auftrag hinzugefügt. Odoo erzeugt beim erfolgreichen Abschluss den neuen Geschenkgutschein. Bei entsprechend eingerichteter Druckintegration wird dieser automatisch ausgegeben.

### Flexwertgutschein einlösen

Bei einem Flexwertgutschein kann ein Teilbetrag eingelöst werden. Das verbleibende Guthaben bleibt auf der ursprünglichen Fleurop-Karte. Es wird kein zusätzlicher Odoo-Restwertgutschein erzeugt.

## Buchungssicherheit

Externe Gutscheinbuchungen sind nicht Bestandteil der lokalen Odoo-Datenbanktransaktion. Das Modul verwendet deshalb ein separates Buchungsjournal (`fleurop.booking`).

Der vorgesehene Ablauf:

1. Odoo führt die regulären POS-Vorprüfungen durch.
2. Der Auftrag wird als Entwurf serverseitig gespeichert.
3. Der Server prüft die Fleurop-Positionen und Zahlungsdaten.
4. Die externe Buchung wird reserviert und ausgeführt.
5. Das Ergebnis wird im Buchungsjournal gespeichert.
6. Erst nach erfolgreicher Fleurop-Buchung wird der reguläre Kassenabschluss fortgesetzt.

Das Buchungsjournal verwendet Auftrags- und Positions-UUIDs zur Zuordnung. Datenbankseitige Eindeutigkeitsbedingungen und kartenspezifische PostgreSQL-Advisory-Locks dienen dem Schutz vor konkurrierenden Buchungen und Doppelbuchungen.

| Status | Bedeutung |
| --- | --- |
| `pending` | Buchung reserviert, Ergebnis steht noch aus |
| `done` | Externe Buchung erfolgreich bestätigt |
| `failed` | Buchung fehlgeschlagen |
| `uncertain` | Externes Buchungsergebnis nicht eindeutig bekannt |

Bei einem unklaren Buchungsergebnis darf die Transaktion nicht unkontrolliert erneut ausgeführt werden. Der tatsächliche Kartenstatus muss zunächst mit der Fleurop-Schnittstelle abgeglichen werden.

Eine automatische Rückabwicklung externer Buchungen wird nicht zugesichert. Für Fleurop-Transaktionen ist eine erreichbare Schnittstelle erforderlich.

## Entwicklungs- und Teststatus

Das Modul befindet sich in Entwicklung. Die folgenden Abläufe wurden in der Testumgebung praktisch erprobt:

- [x] Festwertverkauf
- [x] Vollständige Festwerteinlösung
- [x] Festwerteinlösung mit Restwert
- [x] Erstellung eines regulären Odoo-Restwertgutscheins
- [x] Automatischer Zebra-Druck mit Zusatzmodul
- [x] Flexwertverkauf
- [x] Flexwert-Teileinlösung mit verbleibendem Guthaben
- [x] Übergabe an die vorhandene TSE-Integration
- [ ] Barzahlung mit Rückgeld abschließend prüfen
- [ ] Flexwertgutschein vollständig aufbrauchen
- [ ] Entfernen einer Fleurop-Zahlung einschließlich Restwertartikel vor Validierung prüfen
- [ ] Fehlerfälle, Verbindungsabbrüche und konkurrierende Buchungen systematisch testen
- [ ] Barcode-Scanner im praktischen Einsatz prüfen
- [ ] Fiskalische Abbildung und DSFinV-K-Export in der separaten TSE-Implementierung prüfen
- [ ] Produktivbetrieb freigeben

Die erfolgreiche Übergabe an die TSE stellt keinen Nachweis einer korrekten fiskalischen Abbildung oder DSFinV-K-Konformität dar. Der Produktivbetrieb ist noch nicht freigegeben.

## Kompatibilität und Updates

Die Implementierung nutzt die POS-Modelle und Erweiterungspunkte von Odoo 19 / OCB. Eine Kompatibilität mit älteren oder neueren Odoo-Versionen ist nicht geprüft.

Beim Upgrade von früheren Entwicklungsständen mit Loyalty-basierter Fleurop-Integration können Datenbankmigrationen erforderlich sein. Insbesondere wurde die Zuordnung im Buchungsjournal von Loyalty-Programmen auf Verkaufs- und Zahlungspositionen umgestellt. Bestehende Datenbanken sollten vor einem Upgrade gesichert werden.

---

Fleurop und Odoo sind Bezeichnungen ihrer jeweiligen Rechteinhaber. Dieses Modul ist eine eigenständige Integration.
