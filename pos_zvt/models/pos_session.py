import logging

from odoo import fields, models
from odoo.exceptions import UserError

from ..zvt.zvt_client import ZVTClient


_logger = logging.getLogger(__name__)


class PosSession(models.Model):
    _inherit = "pos.session"

    zvt_closing_receipt = fields.Text(
        string="ZVT-Tagesabschlussbeleg",
        readonly=True,
        copy=False,
    )

    zvt_closing_state = fields.Selection(
        [
            ("not_started", "Nicht gestartet"),
            ("running", "Reserviert"),
            ("executing","Terminalabschluss gestartet"),
            ("done", "Erfolgreich"),
            ("uncertain", "Ergebnis unklar"),
        ],
        string="ZVT-Abschlussstatus",
        default="not_started",
        readonly=True,
        copy=False,
    )

    zvt_closing_started_at = fields.Datetime(
        string="ZVT-Abschluss gestartet",
        readonly=True,
        copy=False,
    )

    zvt_closing_claimed = fields.Boolean(
        string="ZVT-Ausführung beansprucht",
        default=False,
        readonly=True,
        copy=False,
    )

    zvt_closing_error = fields.Text(
        string="ZVT-Abschlussfehler",
        readonly=True,
        copy=False,
    )

    def _zvt_get_closing_payment_method(self):
        self.ensure_one()

        methods = self.config_id.payment_method_ids.filtered(
            lambda pm: pm.use_payment_terminal == "zvt"
        )

        if len(methods) != 1:
            raise UserError(
                "Für diese Kasse muss genau eine "
                "ZVT-Zahlungsmethode eingerichtet sein."
            )

        method = methods[0]

        if not method.zvt_terminal_ip:
            raise UserError(
                "Für die ZVT-Zahlungsmethode ist "
                "keine Terminal-IP eingetragen."
            )

        return method

    def zvt_prepare_closing(self):
        self.ensure_one()

        if self.state not in ("opened", "closing_control"):
            raise UserError(
                "Die Kassensitzung ist nicht mehr geöffnet."
            )

        self._zvt_get_closing_payment_method()

        # Datenbankzeile sperren: parallele Aufrufe
        # dürfen den Abschluss nicht doppelt reservieren.
        self.env.cr.execute(
            "SELECT id FROM pos_session WHERE id = %s FOR UPDATE",
            (self.id,),
        )

        self.invalidate_recordset([
            "zvt_closing_state",
            "zvt_closing_receipt",
        ])

        if self.zvt_closing_state != "not_started":
            raise UserError(
                "Der ZVT-Tagesabschluss wurde bereits "
                "gestartet oder durchgeführt. "
                "Ein erneuter Start ist gesperrt."
            )

        if self.zvt_closing_receipt:
            raise UserError(
                "Für diese Sitzung ist bereits ein "
                "ZVT-Tagesabschlussbeleg gespeichert."
            )

        self.write({
            "zvt_closing_state": "running",
            "zvt_closing_started_at": fields.Datetime.now(),
            "zvt_closing_error": False,
        })

        _logger.info(
            "ZVT-Tagesabschluss reserviert: session_id=%s",
            self.id,
        )

        return {"success": True}

    def zvt_begin_execution(self):
        self.ensure_one()

        self.env.cr.execute(
            "SELECT id FROM pos_session WHERE id = %s FOR UPDATE",
            (self.id,),
        )

        self.invalidate_recordset(["zvt_closing_state"])

        if self.zvt_closing_state != "running":
            raise UserError(
                "Der ZVT-Tagesabschluss ist nicht "
                "zur Ausführung freigegeben."
            )

        self.write({
            "zvt_closing_state": "executing",
        })

        _logger.info(
            "ZVT-Tagesabschluss zur Ausführung markiert: session_id=%s",
            self.id,
        )

        return {"success": True}

    def zvt_execute_closing(self):
        self.ensure_one()

        method = self._zvt_get_closing_payment_method()
        host = method.zvt_terminal_ip
        port = method.zvt_terminal_port or 20007
        session_id = self.id

        # Einmalige Beanspruchung in einer eigenen Transaktion.
        # Keine Terminalkommunikation innerhalb dieser Transaktion.
        with self.env.registry.cursor() as cr:
            cr.execute(
                """
                UPDATE pos_session
                   SET zvt_closing_claimed = TRUE
                 WHERE id = %s
                   AND zvt_closing_state = 'executing'
                   AND zvt_closing_claimed = FALSE
                   AND COALESCE(zvt_closing_receipt, '') = ''
                RETURNING id
                """,
                (session_id,),
            )
            claimed = cr.fetchone() is not None
            cr.commit()

        if not claimed:
            raise UserError(
                "Der ZVT-Tagesabschluss wurde bereits beansprucht "
                "oder ausgeführt. Kein weiterer Terminalbefehl."
            )

        _logger.info(
            "ZVT-Tagesabschluss einmalig beansprucht: session_id=%s",
            session_id,
        )

        receipt = None
        error = None
        client = None

        try:
            client = ZVTClient(host=host, port=port, debug=False)
            result = client.register_and_end_of_day()

            if result.get("success"):
                receipt = result.get("closing_receipt")
                if not receipt:
                    raise ValueError(
                        "Terminal meldet Erfolg, aber kein "
                        "Abschlussbeleg wurde empfangen."
                    )
            else:
                error = (
                    "Terminalabschluss nicht bestätigt. "
                    f"Ergebniscode: {result.get('result_code')}"
                )

        except Exception as exc:
            _logger.exception(
                "ZVT-Tagesabschluss unklar: session_id=%s",
                session_id,
            )
            error = str(exc)

        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    _logger.exception(
                        "Fehler beim Schließen der ZVT-Verbindung: session_id=%s",
                        session_id,
                    )

        # Ergebnis in einer NEUEN Transaktion speichern.
        # Kein self.write() auf der ursprünglichen RPC-Transaktion!
        values = {
            "zvt_closing_state": "done" if receipt else "uncertain",
            "zvt_closing_receipt": receipt,
            "zvt_closing_error": None if receipt else error,
        }

        with self.env.registry.cursor() as cr:
            cr.execute(
                """
                UPDATE pos_session
                   SET zvt_closing_state = %s,
                       zvt_closing_receipt = %s,
                       zvt_closing_error = %s
                 WHERE id = %s
                   AND zvt_closing_state = 'executing'
                   AND zvt_closing_claimed = TRUE
                RETURNING id
                """,
                (
                    values["zvt_closing_state"],
                    values["zvt_closing_receipt"],
                    values["zvt_closing_error"],
                    session_id,
                ),
            )
            saved = cr.fetchone() is not None
            cr.commit()

        if not saved:
            _logger.error(
                "ZVT-Ergebnis konnte nicht gespeichert werden: session_id=%s",
                session_id,
            )
            return {
                "success": False,
                "error": (
                    "Terminalvorgang beendet, aber das Ergebnis "
                    "konnte nicht gespeichert werden. "
                    "Bitte Terminal prüfen."
                ),
            }

        if receipt:
            _logger.info(
                "ZVT-Tagesabschluss erfolgreich gespeichert: session_id=%s",
                session_id,
            )
            return {"success": True}

        return {
            "success": False,
            "error": (
                "Der ZVT-Tagesabschluss konnte nicht eindeutig "
                "bestätigt werden. Bitte Terminal prüfen. "
                "Kein automatischer Wiederholungsversuch."
            ),
        }



    def zvt_get_closing_status(self):
        self.ensure_one()

        return {
            "state": self.zvt_closing_state or "not_started",
            "has_receipt": bool(self.zvt_closing_receipt),
            "error": self.zvt_closing_error or False,
        }

