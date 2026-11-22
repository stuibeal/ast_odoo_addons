import logging
import threading
import uuid

from odoo import http
from odoo.http import request

from ..zvt.zvt_client import ZVTClient


_logger = logging.getLogger(__name__)


_transactions = {}
_transactions_lock = threading.Lock()


class ZVTController(http.Controller):

    def _update_transaction(self, transaction_id, **values):
        with _transactions_lock:
            transaction = _transactions.get(transaction_id)

            if transaction is not None:
                transaction.update(values)

    def _payment_worker(
        self,
        transaction_id,
        host,
        port,
        operation,
        amount_cents=None,
        receipt_number=None,
    ):
        def status_callback(status_code, status_text):
            self._update_transaction(
                transaction_id,
                state="running",
                status_code=status_code,
                message=status_text,
            )

            _logger.info(
                "ZVT %s: %02x %s",
                transaction_id,
                status_code,
                status_text,
            )

        client = ZVTClient(
            host=host,
            port=port,
            debug=False,
            status_callback=status_callback,
        )

        with _transactions_lock:
            transaction = _transactions.get(transaction_id)

            if transaction is not None:
                transaction["client"] = client

        try:
            if operation == "payment":
                result = client.register_and_payment(
                    amount_cents
                )

            elif operation == "refund":
                result = client.register_and_refund(
                    amount_cents
                )

            elif operation == "reversal":
                result = client.register_and_reversal(
                    receipt_number
                )

            else:
                raise ValueError(
                    f"Unbekannte ZVT-Operation: {operation}"
                )

            with _transactions_lock:
                transaction = _transactions.get(transaction_id)

                cancel_requested = bool(
                    transaction
                    and transaction.get("cancel_requested")
                )

            if cancel_requested and not result.get("success"):
                result_text = "Vorgang durch Kassierer abgebrochen"
            elif result.get("success"):
                result_text = {
                    "payment": "Zahlung erfolgreich",
                    "refund": "Gutschrift erfolgreich",
                    "reversal": "Storno erfolgreich",
                }.get(
                    operation,
                    result.get("result_text"),
                )
            else:
                result_text = result.get("result_text")

            _logger.info(
                "ZVT Transaktion %s beendet: "
                "operation=%s success=%s result_code=%s "
                "amount_cents=%s terminal_id=%s "
                "trace_number=%s receipt_number=%s",
                transaction_id,
                operation,
                bool(result.get("success")),
                result.get("result_code"),
                result.get("amount_cents"),
                result.get("terminal_id"),
                result.get("trace_number"),
                result.get("receipt_number"),
            )

            self._update_transaction(
                transaction_id,
                state="done",
                operation=operation,
                success=bool(result.get("success")),
                status_code=result.get("result_code"),
                message=result_text,
                result_code=result.get("result_code"),
                amount_cents=result.get("amount_cents"),
                terminal_id=result.get("terminal_id"),
                trace_number=result.get("trace_number"),
                receipt_number=result.get("receipt_number"),
                card_name=result.get("card_name"),
                merchant_receipt=result.get("merchant_receipt"),
                customer_receipt=result.get("customer_receipt"),
            )

        except Exception as exc:
            _logger.exception(
                "ZVT Hintergrundtransaktion fehlgeschlagen"
            )

            self._update_transaction(
                transaction_id,
                state="done",
                operation=operation,
                success=False,
                error=str(exc),
            )

        finally:
            client.close()

    @http.route(
        "/pos_zvt/payment/start",
        type="jsonrpc",
        auth="user",
        methods=["POST"],
    )

    def payment_start(
        self,
        payment_method_id,
        amount_cents=None,
        operation="payment",
        receipt_number=None,
    ):
        payment_method = request.env[
            "pos.payment.method"
        ].browse(int(payment_method_id))

        if not payment_method.exists():
            return {
                "success": False,
                "error": "Zahlungsmethode nicht gefunden",
            }

        host = payment_method.zvt_terminal_ip
        port = payment_method.zvt_terminal_port or 20007

        if not host:
            return {
                "success": False,
                "error": "Keine ZVT-Terminal-IP konfiguriert",
            }

        if operation not in (
            "payment",
            "refund",
            "reversal",
        ):
            return {
                "success": False,
                "error": "Ungültige ZVT-Operation",
            }

        if operation in ("payment", "refund"):
            if amount_cents is None:
                return {
                    "success": False,
                    "error": "Betrag fehlt",
                }

            amount_cents = int(amount_cents)

            if amount_cents <= 0:
                return {
                    "success": False,
                    "error": "Betrag muss größer als 0 sein",
                }

        if operation == "reversal":
            if receipt_number is None:
                return {
                    "success": False,
                    "error": "Original-Belegnummer fehlt",
                }

            receipt_number = int(receipt_number)


        transaction_id = str(uuid.uuid4())

        with _transactions_lock:
            _transactions[transaction_id] = {
                "state": "starting",
                "success": None,
                "status_code": None,
                "message": "ZVT-Vorgang wird gestartet",
            }

        thread = threading.Thread(
            target=self._payment_worker,
            args=(
                transaction_id,
                host,
                port,
                operation,
                amount_cents,
                receipt_number,
            ),
            daemon=True,
        )

        _logger.info(
            "ZVT ASYNC START: "
            "transaction_id=%s operation=%s "
            "amount=%s receipt_number%s",
            transaction_id,
            operation,
            amount_cents,
            receipt_number,
        )

        thread.start()

        return {
            "success": True,
            "transaction_id": transaction_id,
        }

    @http.route(
        "/pos_zvt/payment/status",
        type="jsonrpc",
        auth="user",
        methods=["POST"],
    )
    def payment_status(self, transaction_id):
        with _transactions_lock:
            transaction = _transactions.get(
                transaction_id
            )

            if transaction is None:
                return {
                    "success": False,
                    "state": "unknown",
                    "error": "Transaktion nicht gefunden",
                }

            # JSON-taugliche Kopie für den Browser erzeugen
            # Den ZVTClient niemals an den Browser zurückgeben
            result = {
               key: value
               for key, value in transaction.items()
               if key != "client"
            }

            # Fertige Transaktion wurde jetzt vom Browser abgeholt.
            # Danach brauchen wir sie nicht mehr.
            if transaction.get("state") == "done":
                _transactions.pop(transaction_id, None)

                _logger.info(
                    "ZVT Transaktion %s aufgeräumt",
                    transaction_id,
                )

        _logger.debug(
            "ZVT ASYNC STATUS %s: "
            "state=%s success=%s status_code=%s result_code=%s",
            transaction_id,
            result.get("state"),
            result.get("success"),
            result.get("status_code"),
            result.get("result_code"),
        )
        return result

    @http.route(
        "/pos_zvt/payment/cancel",
        type="jsonrpc",
        auth="user",
        methods=["POST"],
    )
    def payment_cancel(self, transaction_id):
        with _transactions_lock:
            transaction = _transactions.get(transaction_id)

            if transaction is None:
                return {
                    "success": False,
                    "error": "Transaktion nicht gefunden",
                }

            client = transaction.get("client")

            # Abbruch wurde vom Kassierer in Odoo angefordert.
            transaction["cancel_requested"] = True

        if client is None:
            return {
                "success": False,
                "error": "Kein laufender ZVT-Client vorhanden",
            }

        try:
            _logger.info(
                "ZVT Abbruch angefordert: %s",
                transaction_id,
            )

            client.cancel()

            return {
                "success": True,
            }

        except Exception as exc:
            _logger.exception(
                "ZVT Abbruch fehlgeschlagen: %s",
                transaction_id,
            )

            return {
                "success": False,
                "error": str(exc),
            }
