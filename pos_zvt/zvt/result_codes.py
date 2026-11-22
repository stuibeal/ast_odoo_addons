"""
ZVT Result Codes.

Die Codes entsprechen den Ergebnis-/Fehlercodes des ZVT-Protokolls.
Die Texte sind für die Anzeige im Odoo-POS formuliert.
"""


RESULT_CODES = {
    0x00: "Zahlung erfolgreich",

    # 0x01 - 0x63:
    # Fehlercodes des Netzbetreiber-/Autorisierungssystems.
    # Diese können providerabhängig sein.

    0x64: "Karte nicht lesbar",
    0x65: "Keine Kartendaten vorhanden",
    0x66: "Verarbeitungsfehler",
    0x67: "Funktion für girocard/Maestro nicht erlaubt",
    0x68: "Funktion für Kredit-/Tankkarte nicht erlaubt",

    0x6A: "Umsatzspeicher voll",
    0x6B: "Funktion deaktiviert – Terminal nicht angemeldet",
    0x6C: "Abbruch durch Timeout oder Abbruchtaste",
    0x6E: "Karte gesperrt",
    0x6F: "Falsche Währung",

    0x71: "Guthaben nicht ausreichend",
    0x72: "Chipfehler",
    0x73: "Kartendaten fehlerhaft",

    0x77: "Kassenabschluss nicht möglich",
    0x78: "Karte abgelaufen",
    0x79: "Karte noch nicht gültig",
    0x7A: "Karte unbekannt",
    0x7D: "Kommunikationsfehler",

    0x83: "Funktion nicht möglich",
    0x85: "Schlüssel fehlt",
    0x89: "PIN-Pad defekt",

    0x9A: "Übertragungsprotokollfehler",
    0x9B: "Kommunikationsfehler",
    0x9C: "Bitte warten",

    0xA0: "Empfänger nicht bereit",
    0xA1: "Gegenstelle antwortet nicht",
    0xA3: "Keine Verbindung",
    0xA4: "Geldkarte kann nicht übertragen werden",

    0xB1: "Speicher voll",
    0xB2: "Händlerjournal voll",
    0xB4: "Bereits storniert",
    0xB5: "Storno nicht möglich",
    0xB7: "Vorautorisierung oder Betrag fehlerhaft",
    0xB8: "Fehler bei Vorautorisierung",

    0xBF: "Versorgungsspannung zu niedrig",

    0xC0: "Kartenverriegelung defekt",
    0xC1: "Händlerkarte gesperrt",
    0xC2: "Diagnose erforderlich",
    0xC3: "Maximalbetrag überschritten",
    0xC4: "Kartenprofil ungültig",
    0xC5: "Zahlungsart nicht unterstützt",
    0xC6: "Währung nicht unterstützt",
    0xC8: "Betrag zu klein",
    0xC9: "Transaktionsbetrag außerhalb des zulässigen Bereichs",
    0xCB: "Funktion nur in EUR erlaubt",
    0xCC: "Drucker nicht bereit",

    0xD2: "Funktion für diese Karte nicht erlaubt",

    0xDC: "Karte steckt noch im Terminal",
    0xDD: "Fehler beim Kartenauswurf",
    0xDE: "Fehler beim Karteneinzug",

    0xE0: "Fernwartung aktiv",
    0xE2: "Kartenleser antwortet nicht oder ist defekt",
    0xE3: "Kartenleser geschlossen",
    0xE7: "Warengruppe nicht gefunden",
    0xE8: "Keine Warengruppentabelle geladen",
    0xE9: "Restriction-Code nicht erlaubt",
    0xEA: "Kartencode nicht erlaubt",
    0xEB: "PIN-Verfahren nicht ausführbar",
    0xEC: "PIN-Verarbeitung nicht möglich",
    0xED: "PIN-Pad defekt",

    0xF0: "Offener Kassenabschluss vorhanden",
    0xF1: "girocard/Maestro Offline-Fehler",
    0xF5: "OPT-Fehler",
    0xF6: "OPT-Daten nicht verfügbar",
    0xFA: "Fehler beim Übertragen von Offline-Transaktionen",
    0xFB: "Umsatzdatensatz fehlerhaft",
    0xFC: "Benötigtes Gerät fehlt oder ist defekt",
    0xFD: "Baudrate nicht unterstützt",
    0xFE: "Registrierung unbekannt",
    0xFF: "Systemfehler",
}


def get_result_code_text(result_code):
    """
    Liefert einen verständlichen Text zu einem ZVT-Result-Code.
    """

    if result_code is None:
        return "Unbekanntes Terminalergebnis"

    text = RESULT_CODES.get(result_code)

    if text is not None:
        return text

    # 0x01 - 0x63 können insbesondere Antworten des
    # Netzbetreiber-/Autorisierungssystems darstellen.
    if 0x01 <= result_code <= 0x63:
        return (
            "Autorisierung abgelehnt "
            f"(Code {result_code:02X})"
        )

    return (
        "Unbekannter Terminalfehler "
        f"(Code 0x{result_code:02X})"
    )
