import socket

from .protocol import (
    build_registration,
    build_payment,
    build_abort,
    build_ack,
    build_refund,
    build_reversal,
    build_end_of_day,
    describe_response,
    is_completion,
    parse_status_information,
    get_intermediate_status_text,
    parse_receipt,
)

from .result_codes import get_result_code_text


class ZVTClient:
    def __init__(
        self,
        host: str,
        port: int = 20007,
        connect_timeout: float = 10.0,
        transaction_timeout: float = 120.0,
        debug: bool = False,
        status_callback=None,
    ):
        self.host = host
        self.port = port
        self.connect_timeout = connect_timeout
        self.transaction_timeout = transaction_timeout
        self.debug = debug
        self.status_callback = status_callback

        self.socket = None

    # --------------------------------------------------
    # Verbindung
    # --------------------------------------------------

    def connect(self):
        if self.socket is not None:
            return

        self._log(
            f"Verbinde mit {self.host}:{self.port} ..."
        )

        self.socket = socket.create_connection(
            (self.host, self.port),
            timeout=self.connect_timeout,
        )

        self.socket.settimeout(
            self.transaction_timeout
        )

        self._log("TCP verbunden")

    def close(self):
        if self.socket is not None:
            try:
                self.socket.close()
            finally:
                self.socket = None

        self._log("TCP geschlossen")

    # --------------------------------------------------
    # Low-Level I/O
    # --------------------------------------------------

    def _recv_exact(self, length: int) -> bytes:
        data = bytearray()

        while len(data) < length:
            chunk = self.socket.recv(
                length - len(data)
            )

            if not chunk:
                raise ConnectionError(
                    "Terminal hat die Verbindung geschlossen"
                )

            data.extend(chunk)

        return bytes(data)

    def _recv_frame(self) -> bytes:
        command = self._recv_exact(2)
        length_byte = self._recv_exact(1)

        # Normale ZVT-Länge
        if length_byte[0] != 0xFF:
            length = length_byte[0]

            payload = self._recv_exact(length)

            return (
                command
                + length_byte
                + payload
            )

        # Extended Length
        extended_length = self._recv_exact(2)

        length = int.from_bytes(
            extended_length,
            byteorder="little",
        )

        self._log(
            f"Extended Length: {length} Bytes"
        )

        payload = self._recv_exact(length)

        return (
            command
            + length_byte
            + extended_length
            + payload
        )

    def _send(self, data: bytes):
        if self.socket is None:
            raise RuntimeError(
                "Keine Verbindung zum Terminal"
            )

        self._log(
            "SEND: " + data.hex(" ")
        )

        self.socket.sendall(data)

    # --------------------------------------------------
    # Logging
    # --------------------------------------------------

    def _log(self, text):
        if self.debug:
            print(text, flush=True)

    def _log_frame(self, frame, result):
        if not self.debug:
            return

        print()
        print("RECV:", frame.hex(" "))
        print(
            "CMD: ",
            f"{result['class']:02x} "
            f"{result['instruction']:02x}"
        )
        print("LEN: ", result["length"])
        print(
            "EXT: ",
            result.get(
                "extended_length",
                False,
            ),
        )

    # --------------------------------------------------
    # ZVT Dialog
    # --------------------------------------------------

    def _run_dialog(self):
        """
        Liest einen vollständigen ZVT-Dialog bis
        Completion 06 0F.

        Gibt die empfangene Statusinformation
        04 0F zurück.
        """

        transaction_status = None
        status_messages = []
        receipts = []

        while True:
            frame = self._recv_frame()

            result = describe_response(frame)

            self._log_frame(frame, result)

            command = (
                result["class"],
                result["instruction"],
            )

            # ------------------------------------------
            # Positive Response
            # ------------------------------------------

            if command == (0x80, 0x00):
                self._log(
                    "→ Kommando akzeptiert"
                )
                continue

            # ------------------------------------------
            # Intermediate Status
            # ------------------------------------------

            if command == (0x04, 0xFF):
                status_code = None

                if result["payload"]:
                    status_code = result["payload"][0]

                if status_code is not None:
                    status_text = get_intermediate_status_text(
                        status_code
                    )

                    self._log(
                        "→ INTERMEDIATE STATUS: "
                        f"{status_code:02x}"
                        f"{status_text}"
                    )

                    if self.status_callback is not None:
                        self.status_callback(
                            status_code,
                            status_text,
                        )

                else:
                    self._log(
                        "→ INTERMEDIATE STATUS ohne Daten"
		    )

                self._send(build_ack())

                continue

            # ------------------------------------------
            # Status Information
            # ------------------------------------------

            if command == (0x04, 0x0F):
                self._log(
                    "→ Statusinformation empfangen"
                )

                transaction_status = (
                    parse_status_information(
                        result)
                )

                status_messages.append({
                    "parsed": transaction_status,
                    "raw_hex": frame.hex(" "),
                })

                self._send(build_ack())

                continue

            # ---
            # test
            # ----
            if command == (0x06, 0xD1):
                self._log("→ Druckzeile empfangen")

                receipts.append(result["payload"])

                self._send(build_ack())
                continue


            # ------------------------------------------
            # Receipt / Print Data
            # ------------------------------------------

            if command == (0x06, 0xD3):
                self._log(
                    "→ Belegdaten empfangen "
                )

                receipts.append(
                    result["payload"]
                )

                # Print Text-Block quittieren! Performance!
                self._send(build_ack())

                continue

            # ------------------------------------------
            # Completion
            # ------------------------------------------

            if is_completion(result):
                self._log(
                    "→ Completion empfangen"
                )

                self._send(build_ack())

                return {
                    "status": transaction_status,
                    "status_messages": status_messages,
                    "receipts": receipts,
                }

            # ------------------------------------------
            # Abort vom Terminal
            # ------------------------------------------

            if command == (0x06, 0x1E):
                result_code = None

                if result["payload"]:
                    result_code = result["payload"][0]

                if result_code is not None:
                    self._log(
                        "→ Abort empfangen, Result Code: "
                        f"{result_code:02x}"
                    )
                else:
                    self._log(
                        "→ Abort empfangen"
                    )

                self._send(build_ack())

                return {
                    "status": transaction_status,
                    "status_messages": status_messages,
                    "receipts": receipts,
                    "aborted": True,
                    "result_code": result_code,
                }

            # ------------------------------------------
            # Alles andere ist unbekannt
            # ------------------------------------------

            self._log(
                "→ Unbekanntes Kommando: "
                f"{command[0]:02x} "
                f"{command[1]:02x}"
            )


    def cancel(self):
        """
        Bricht den aktuell laufenden ZVT-Vorgang ab.

        Das Abort-Kommando wird auf derselben
        TCP-Verbindung wie die Zahlung gesendet.
        """
        if self.socket is None:
            raise ConnectionError(
                "Keine Verbindung zum Terminal"
            )

        self._log("=== ABORT ===")
        self._send(build_abort())

    # --------------------------------------------------
    # Registration
    # --------------------------------------------------

    def register(self, config_byte=0x08):
        self._log("=== REGISTRATION ===")

        self._send(
            build_registration(config_byte=config_byte)
        )

        result = self._run_dialog()

        self._log(
            "Registrierung abgeschlossen"
        )

        return result

    # --------------------------------------------------
    # Payment
    # --------------------------------------------------

    def payment(self, amount_cents: int):
        """
        Führt eine ZVT-Zahlung durch.

        amount_cents:
            Betrag in Cent.

        Beispiel:
            payment(1250) -> 12,50 EUR
        """

        if amount_cents <= 0:
            raise ValueError(
                "Zahlungsbetrag muss größer "
                "als 0 Cent sein"
            )

        self._log(
            "=== PAYMENT "
            f"{amount_cents / 100:.2f} EUR ==="
        )

        self._send(
            build_payment(amount_cents)
        )

        dialog = self._run_dialog()

        status = dialog["status"]

        if status is None:
            raise RuntimeError(
                "Terminal hat keine "
                "Statusinformation 04 0F geliefert"
            )

        result_code = status.get("result_code")

        status["result_text"] = get_result_code_text(
            result_code
        )

        self._log(
            "→ RESULT: "
            f"{result_code!r} "
            f"{status['result_text']}"
        )

        # Bei erfolgreicher Zahlung muss der vom Terminal
        # gemeldete Betrag zwingend dem angeforderten
        # Odoo-Betrag entsprechen.
        #
        # Bei Abbruch/Fehler liefert das Terminal ggf.
        # keinen Betrag. Das ist dann keine Betragsabweichung.
        if (
            status.get("success")
            and status.get("amount_cents") != amount_cents
        ):
            raise RuntimeError(
                "Betragsabweichung: "
                f"angefordert={amount_cents}, "
                "Terminal="
                f"{status.get('amount_cents')}"
            )


        # --------------------------------------------------
        # Belegdaten auswerten
        # --------------------------------------------------

        merchant_receipt = None
        customer_receipt = None

        for receipt_payload in dialog["receipts"]:
            receipt = parse_receipt(receipt_payload)

            if receipt["type"] == 0x01:
                merchant_receipt = receipt["text"]
                self._log("→ Händlerbeleg erkannt")

            elif receipt["type"] == 0x02:
                customer_receipt = receipt["text"]
                self._log("→ Kundenbeleg erkannt")

            else:
                self._log(
                    "→ Unbekannter Belegtyp: "
                    f"{receipt['type']!r}"
                )

        status["receipts"] = dialog["receipts"]
        status["merchant_receipt"] = merchant_receipt
        status["customer_receipt"] = customer_receipt

        return status


    # --------------------------------------------------
    # Refund
    # --------------------------------------------------

    def refund(self, amount_cents: int):
        """
        Führt eine ZVT-Gutschrift durch.

        amount_cents:
            Positiver Betrag in Cent.
        """

        if amount_cents <= 0:
            raise ValueError(
                "Gutschriftbetrag muss größer als 0 Cent sein"
            )

        self._log(
            "=== REFUND "
            f"{amount_cents / 100:.2f} EUR ==="
        )

        self._send(
            build_refund(amount_cents)
        )

        dialog = self._run_dialog()

        status = dialog["status"]

        if status is None:
            raise RuntimeError(
                "Terminal hat keine "
                "Statusinformation 04 0F geliefert"
            )

        result_code = status.get("result_code")

        status["result_text"] = get_result_code_text(
            result_code
        )

        self._log(
            "→ RESULT: "
            f"{result_code!r} "
            f"{status['result_text']}"
        )

        if (
            status.get("success")
            and status.get("amount_cents") != amount_cents
        ):
            raise RuntimeError(
                "Betragsabweichung: "
                f"angefordert={amount_cents}, "
                "Terminal="
                f"{status.get('amount_cents')}"
            )

        merchant_receipt = None
        customer_receipt = None

        for receipt_payload in dialog["receipts"]:
            receipt = parse_receipt(receipt_payload)

            if receipt["type"] == 0x01:
                merchant_receipt = receipt["text"]
                self._log("→ Händlerbeleg erkannt")

            elif receipt["type"] == 0x02:
                customer_receipt = receipt["text"]
                self._log("→ Kundenbeleg erkannt")

        status["receipts"] = dialog["receipts"]
        status["merchant_receipt"] = merchant_receipt
        status["customer_receipt"] = customer_receipt

        return status

    # --------------------------------------------------
    # Reversal / Belegstorno
    # --------------------------------------------------

    def reversal(self, receipt_number: int):
        """
        Storniert eine zuvor abgeschlossene ZVT-Transaktion
        anhand ihrer Belegnummer.
        """

        if receipt_number < 0 or receipt_number > 9999:
            raise ValueError(
                "Belegnummer muss zwischen 0 und 9999 liegen"
            )

        self._log(
            "=== REVERSAL "
            f"Beleg {receipt_number:04d} ==="
        )

        self._send(
            build_reversal(receipt_number)
        )

        dialog = self._run_dialog()

        status = dialog["status"]

        if status is None:
            raise RuntimeError(
                "Terminal hat keine "
                "Statusinformation 04 0F geliefert"
            )

        result_code = status.get("result_code")

        status["result_text"] = get_result_code_text(
            result_code
        )

        self._log(
            "→ RESULT: "
            f"{result_code!r} "
            f"{status['result_text']}"
        )

        merchant_receipt = None
        customer_receipt = None

        for receipt_payload in dialog["receipts"]:
            receipt = parse_receipt(receipt_payload)

            if receipt["type"] == 0x01:
                merchant_receipt = receipt["text"]
                self._log("→ Händlerbeleg erkannt")

            elif receipt["type"] == 0x02:
                customer_receipt = receipt["text"]
                self._log("→ Kundenbeleg erkannt")

        status["receipts"] = dialog["receipts"]
        status["merchant_receipt"] = merchant_receipt
        status["customer_receipt"] = customer_receipt

        return status

    # --------------------------------------------------
    # Convenience
    # --------------------------------------------------

    def register_and_payment(
        self,
        amount_cents: int,
    ):
        try:
            self.connect()

            self.register()

            return self.payment(
                amount_cents
            )

        finally:
            self.close()

    def register_and_refund(
        self,
        amount_cents: int,
    ):
        try:
            self.connect()

            self.register()

            return self.refund(
                amount_cents
            )

        finally:
            self.close()

    def register_and_reversal(
        self,
        receipt_number: int,
    ):
        try:
            self.connect()
            self.register()
            return self.reversal(
                receipt_number
            )

        finally:
            self.close()

    def register_and_end_of_day(self):
        try:
            self.connect()
            self.register(config_byte=0x8C)
            return self.end_of_day()
        finally:
            self.close()


    # -------------------------
    # Tagesabschluss
    # -------------------------

    def end_of_day(self):
        """
        Führt den ZVT-Tagesabschluss aus und
        sammelt den vollständigen Abschlussbeleg.
        """
        self._send(build_end_of_day())

        dialog = self._run_dialog()

        receipt_parts = []

        for payload in dialog.get("receipts", []):
            parsed = parse_receipt(payload)

            if parsed["text"]:
                receipt_parts.append(parsed["text"])

        closing_receipt = "\n".join(receipt_parts)

        status = dialog.get("status") or {}
        result_code = status.get("result_code")

        if dialog.get("aborted"):
            result_code = dialog.get("result_code")

        success = (
            not dialog.get("aborted")
            and status.get("success") is True
            and result_code == 0
        )

        return {
            "success": success,
            "result_code": result_code,
            "closing_receipt": closing_receipt,
            "status": status,
            "status_messages": dialog.get("status_messages", []),
        }
