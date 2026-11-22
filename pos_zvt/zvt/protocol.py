class ZVTError(Exception):
    """Fehler bei der ZVT-Kommunikation."""


def parse_response(data: bytes) -> dict:
    if len(data) < 3:
        raise ZVTError("Antwort ist zu kurz")

    message_class = data[0]
    instruction = data[1]
    length_byte = data[2]

    # Normale Länge
    if length_byte != 0xFF:
        length = length_byte
        header_length = 3

    # Extended Length
    else:
        if len(data) < 5:
            raise ZVTError(
                "Extended-Length-Header ist unvollständig"
            )

        length = int.from_bytes(
            data[3:5],
            byteorder="little",
        )

        header_length = 5

    payload = data[header_length:]

    if len(payload) != length:
        raise ZVTError(
            f"Längenfehler: Header={length}, "
            f"tatsächlich={len(payload)}"
        )

    return {
        "raw": data,
        "class": message_class,
        "instruction": instruction,
        "length": length,
        "header_length": header_length,
        "extended_length": length_byte == 0xFF,
        "payload": payload,
    }

def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


def printable_ascii(data: bytes) -> str:
    """
    Zeigt druckbare ASCII-Zeichen an.
    Nicht druckbare Bytes werden als <XX> dargestellt.
    """
    parts = []

    for value in data:
        if 0x20 <= value <= 0x7E:
            parts.append(chr(value))
        else:
            parts.append(f"<{value:02X}>")

    return "".join(parts)


def describe_response(data: bytes) -> dict:
    """
    Zerlegt einen ZVT-Frame und ergänzt eine lesbare
    Darstellung der Payload.
    """
    result = parse_response(data)

    result["payload_hex"] = hex_bytes(result["payload"])
    result["payload_ascii"] = printable_ascii(result["payload"])

    return result

ACK = bytes.fromhex("80 00 00")


def build_ack() -> bytes:
    """
    Positive ZVT-Bestätigung (CCRC/APRC = 80 00)
    ohne Datenblock.
    """
    return ACK


def is_completion(message: dict) -> bool:
    """
    Prüft, ob ein geparster Frame ein
    ZVT Completion Command (06 0F) ist.
    """
    return (
        message["class"] == 0x06
        and message["instruction"] == 0x0F
    )

def build_registration(
    password: str = "000000",
    config_byte: int = 0x00,
) -> bytes:
    """
    Baut ein minimales ZVT Registration Command (06 00).

    password:
        6-stelliges ZVT-Passwort als BCD.
        Ohne gesetztes Passwort: "000000".
    """

    if len(password) != 6 or not password.isdigit():
        raise ValueError(
            "ZVT-Passwort muss aus genau 6 Ziffern bestehen"
        )

    password_bcd = bytes.fromhex(
        " ".join(
            password[i:i + 2]
            for i in range(0, 6, 2)
        )
    )

    payload = password_bcd + bytes([config_byte])

    return bytes([
        0x06,
        0x00,
        len(payload),
    ]) + payload

def amount_to_bcd(amount_cents: int) -> bytes:
    """
    Wandelt einen Betrag in Cent in 6 Byte BCD um.

    Beispiel:
        1,00 EUR = 100 Cent
        -> 00 00 00 00 01 00
    """
    if amount_cents < 0:
        raise ValueError("Betrag darf nicht negativ sein")

    if amount_cents > 999999999999:
        raise ValueError("Betrag ist zu groß")

    digits = f"{amount_cents:012d}"

    return bytes.fromhex(
        " ".join(
            digits[i:i + 2]
            for i in range(0, 12, 2)
        )
    )


def build_payment(amount_cents: int) -> bytes:
    """
    Baut ein einfaches ZVT Payment Command (06 01).

    Betrag wird in Cent übergeben.
    """
    amount = amount_to_bcd(amount_cents)

    # ZVT Amount-Tag
    payload = bytes([0x04]) + amount

    return bytes([
        0x06,
        0x01,
        len(payload),
    ]) + payload

def build_refund(
    amount_cents: int,
    password: str = "000000",
) -> bytes:
    """
    Baut ein ZVT Refund/Gutschrift Command (06 31).
    """

    if amount_cents <= 0:
        raise ValueError(
            "Gutschriftbetrag muss größer als 0 Cent sein"
        )

    if len(password) != 6 or not password.isdigit():
        raise ValueError(
            "ZVT-Passwort muss aus genau 6 Ziffern bestehen"
        )

    password_bcd = bytes.fromhex(
        " ".join(
            password[i:i + 2]
            for i in range(0, 6, 2)
        )
    )

    amount = amount_to_bcd(amount_cents)

    payload = (
        password_bcd
        + bytes([0x04])
        + amount
    )

    return bytes([
        0x06,
        0x31,
        len(payload),
    ]) + payload

def receipt_number_to_bcd(receipt_number: int) -> bytes:
    """
    Wandelt eine ZVT-Belegnummer in 2 Byte BCD um.

    Beispiel:
        3521 -> 35 21
        85   -> 00 85
    """
    if receipt_number < 0 or receipt_number > 9999:
        raise ValueError(
            "Belegnummer muss zwischen 0 und 9999 liegen"
        )

    digits = f"{receipt_number:04d}"

    return bytes.fromhex(
        f"{digits[0:2]} {digits[2:4]}"
    )

def build_reversal(
    receipt_number: int,
    password: str = "000000",
) -> bytes:
    """
    Baut ein minimales ZVT Storno/Reversal Command (06 30).
    """

    if len(password) != 6 or not password.isdigit():
        raise ValueError(
            "ZVT-Passwort muss aus genau 6 Ziffern bestehen"
        )

    password_bcd = bytes.fromhex(
        " ".join(
            password[i:i + 2]
            for i in range(0, 6, 2)
        )
    )

    receipt_bcd = receipt_number_to_bcd(
        receipt_number
    )

    payload = (
        password_bcd
        + bytes([0x87])
        + receipt_bcd
    )

    return bytes([
        0x06,
        0x30,
        len(payload),
    ]) + payload


def bcd_to_int(data: bytes) -> int:
    """
    Wandelt BCD-Bytes in eine Ganzzahl um.
    """
    digits = ""

    for value in data:
        high = (value >> 4) & 0x0F
        low = value & 0x0F

        if high > 9 or low > 9:
            raise ZVTError(
                f"Ungültiger BCD-Wert: {data.hex(' ')}"
            )

        digits += str(high)
        digits += str(low)

    return int(digits)


def parse_status_information(message: dict) -> dict:
    """
    Wertet eine ZVT Status Information (04 0F) aus.
    """

    if (
        message["class"] != 0x04
        or message["instruction"] != 0x0F
    ):
        raise ZVTError("Keine Statusinformation 04 0F")

    payload = message["payload"]

    result = {
        "success": False,
        "result_code": None,
        "amount_cents": None,
        "terminal_id": None,
        "trace_number": None,
        "receipt_number": None,
        "card_name": None,
        "raw_payload": payload,
    }

    if not payload:
        raise ZVTError("Leere Statusinformation")

    # --------------------------------------------------
    # Result Code: 27 + 1 Byte
    # --------------------------------------------------

    if len(payload) >= 2 and payload[0] == 0x27:
        result["result_code"] = payload[1]
        result["success"] = payload[1] == 0x00

    # --------------------------------------------------
    # Einzelne BMP-Felder suchen
    # --------------------------------------------------

    pos = 2

    while pos < len(payload):
        bmp = payload[pos]

        # Amount
        # 04 + 6 Byte BCD
        if bmp == 0x04 and pos + 7 <= len(payload):
            value = payload[pos + 1:pos + 7]

            try:
                result["amount_cents"] = bcd_to_int(value)
            except ZVTError:
                pass

            pos += 7
            continue

        # Trace Number
        # 0B + 3 Byte BCD
        if bmp == 0x0B and pos + 4 <= len(payload):
            value = payload[pos + 1:pos + 4]

            try:
                result["trace_number"] = bcd_to_int(value)
            except ZVTError:
                pass

            pos += 4
            continue

        # Terminal ID
        # 29 + 4 Byte BCD
        if bmp == 0x29 and pos + 5 <= len(payload):
            value = payload[pos + 1:pos + 5]

            try:
                result["terminal_id"] = (
                    f"{bcd_to_int(value):08d}"
                )
            except ZVTError:
                pass

            pos += 5
            continue

        # Receipt Number
        # 87 + 2 Byte BCD
        if bmp == 0x87 and pos + 3 <= len(payload):
            value = payload[pos + 1:pos + 3]

            try:
                result["receipt_number"] = bcd_to_int(value)
            except ZVTError:
                pass

            pos += 3
            continue

        # Card Name
        #
        # Bei unserem CCV-Frame:
        # 8B F0 F9 <9 Byte Text>
        #
        # F0 F9 beschreibt hier das nachfolgende
        # 9-Byte-Textfeld.
        if (
            bmp == 0x8B
            and pos + 3 <= len(payload)
            and payload[pos + 1] == 0xF0
        ):
            length_byte = payload[pos + 2]

            high = (length_byte >> 4) & 0x0F
            low = length_byte & 0x0F

            if high == 0x0F and low <= 9:
                text_length = low

                start = pos + 3
                end = start + text_length

                if end <= len(payload):
                    raw_name = payload[start:end]

                    result["card_name"] = (
                        raw_name
                        .split(b"\x00", 1)[0]
                        .decode(
                            "latin-1",
                            errors="replace",
                        )
                        .strip()
                    )

                    pos = end
                    continue

        # Feld noch nicht implementiert
        pos += 1

    return result

INTERMEDIATE_STATUS_TEXT = {
    0x01: "Bitte Terminal beachten",
    0x0A: "Bitte Karte einstecken",
    0x0B: "Bitte Karte entnehmen",
    0x0D: "Vorgang abgebrochen",
    0x0E: "Zahlung wird verarbeitet",
    0x15: "PIN falsch",
    0x17: "Bitte warten",
    0x18: "PIN zu oft falsch",
    0xFF: "Terminal verarbeitet Vorgang",
}


def get_intermediate_status_text(status_code: int) -> str:
    return INTERMEDIATE_STATUS_TEXT.get(
        status_code,
        f"Terminalstatus 0x{status_code:02X}",
    )


def build_abort() -> bytes:
    """
    Baut das ZVT Abort Command (06 B0).

    Wird von der Kasse an das Terminal gesendet,
    um einen laufenden Vorgang abzubrechen.
    """
    return bytes([
        0x06,
        0xB0,
        0x00,
    ])


def parse_receipt(payload: bytes) -> dict:
    receipt_type = None
    lines = []

    # Belegtyp aus dem ZVT-Print-Block:
    # 01 = Händlerbeleg
    # 02 = Kundenbeleg
    marker = b"\x1f\x07\x01"

    pos = payload.find(marker)
    if pos >= 0 and pos + 3 < len(payload):
        receipt_type = payload[pos + 3]

    # Druckzeilen:
    # 07 1E <30 Bytes Text>
    pos = 0

    while pos < len(payload) - 1:
        if payload[pos] == 0x07 and payload[pos + 1] == 0x1E:
            start = pos + 2
            end = min(start + 30, len(payload))

            raw_line = payload[start:end]

            # Terminal liefert hier offenbar ISO-8859-1/ähnlich.
            line = raw_line.decode(
                "latin-1",
                errors="replace",
            ).rstrip()

            lines.append(line)
            pos = end
        else:
            pos += 1

    return {
        "type": receipt_type,
        "text": "\n".join(lines),
    }

def build_end_of_day(password: str = "000000") -> bytes:
    """
    ZVT-Tagesabschluss (06 50).
    """
    if len(password) != 6 or not password.isdigit():
        raise ValueError(
            "ZVT-Passwort muss aus genau 6 Ziffern bestehen"
        )

    return bytes([
        0x06,
        0x50,
        0x03,
    ]) + bytes.fromhex(password)
