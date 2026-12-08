from odoo import api, fields, models
from odoo.exceptions import UserError

from .fleurop_api import (
    FleuropAPIError,
    FleuropAPIUncertainError,
)


class FleuropBooking(models.Model):
    _name = "fleurop.booking"
    _description = "Fleurop-Buchungsjournal"
    _order = "create_date desc, id desc"
    _rec_name = "card_id"

    order_uuid = fields.Char(
        string="Auftrags-UUID",
        required=True,
        readonly=True,
        index=True,
    )

    line_uuid = fields.Char(
        string="Positions-UUID",
        required=True,
        readonly=True,
        index=True,
    )

    config_id = fields.Many2one(
        comodel_name="pos.config",
        string="Kasse",
        required=True,
        readonly=True,
        ondelete="restrict",
    )

    source_type = fields.Selection(
        selection=[
            ("sale", "Verkaufsposition"),
            ("payment", "Zahlungsposition"),
        ],
        string="Buchungsquelle",
        required=True,
        readonly=True,
    )
    
    session_id = fields.Many2one(
        comodel_name="pos.session",
        string="Kassensitzung",
        required=True,
        readonly=True,
        ondelete="restrict",
        index=True,
    )

    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Benutzer",
        required=True,
        readonly=True,
        ondelete="restrict",
    )

    fleurop_partner = fields.Char(
        string="Fleurop-Partner-ID",
        required=True,
        readonly=True,
    )

    fleurop_environment = fields.Selection(
        selection=[
            ("test", "Testsystem"),
            ("production", "Produktivsystem"),
        ],
        string="Fleurop-Umgebung",
        required=True,
        readonly=True,
    )

    company_id = fields.Many2one(
        related="config_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )

    card_id = fields.Char(
        string="Gutscheinnummer",
        required=True,
        readonly=True,
        index=True,
    )

    card_type = fields.Char(
        string="Kartenart",
        required=True,
        readonly=True,
    )

    ean = fields.Char(
        string="EAN",
        readonly=True,
    )

    booking_action = fields.Selection(
        selection=[
            ("sell", "Verkauf"),
            ("recharge_type", "Aufladung"),
            ("redeem", "Festwerteinlösung"),
            ("redeem_type", "Flexible Einlösung"),
        ],
        string="Buchungsaktion",
        required=True,
        readonly=True,
    )

    amount_cent = fields.Integer(
        string="Buchungsbetrag in Cent",
        required=True,
        readonly=True,
    )

    state = fields.Selection(
        selection=[
            ("pending", "In Bearbeitung"),
            ("done", "Erfolgreich"),
            ("failed", "Abgelehnt"),
            ("uncertain", "Ungeklärt"),
        ],
        string="Buchungsstatus",
        required=True,
        default="pending",
        readonly=True,
        index=True,
    )

    response_message = fields.Text(
        string="Fleurop-Rückmeldung",
        readonly=True,
    )

    booked_at = fields.Datetime(
        string="Buchungszeitpunkt",
        readonly=True,
    )

    _unique_line_uuid = models.Constraint(
        "UNIQUE(line_uuid)",
        "Für diese Auftragsposition existiert bereits "
        "eine Fleurop-Buchung.",
    )

    _positive_amount = models.Constraint(
        "CHECK(amount_cent > 0)",
        "Der Fleurop-Buchungsbetrag muss positiv sein.",
    )

    @api.model
    def _reserve_booking(self, values):
        """Buchung unabhängig vom Kassenauftrag reservieren."""

        with self.env.registry.cursor() as cr:
            env = api.Environment(
                cr,
                self.env.uid,
                dict(self.env.context),
            )

            Booking = env["fleurop.booking"].sudo()

            # Buchungen derselben Karte serialisieren.
            lock_key = (
                f"fleurop:"
                f"{values['fleurop_environment']}:"
                f"{values['card_id']}"
            )

            cr.execute(
                """
                SELECT pg_try_advisory_xact_lock(
                    hashtextextended(%s, 0)
                )
                """,
                (lock_key,),
            )

            if not cr.fetchone()[0]:
                raise UserError(
                    "Dieser Fleurop-Gutschein wird gerade "
                    "an einer anderen Kasse bearbeitet."
                )

            existing = Booking.search([
                ("line_uuid", "=", values["line_uuid"]),
            ], limit=1)

            if existing:
                for name, value in values.items():
                    field = existing._fields[name]
                    current = existing[name]

                    if field.type == "many2one":
                        current = current.id

                    if (current or False) != (value or False):
                        raise UserError(
                            "Die Fleurop-Buchungsdaten wurden "
                            "nachträglich verändert."
                        )

                if existing.state == "done":
                    return {
                        "id": existing.id,
                        "state": "done",
                    }

                raise UserError(
                    "Für diese Position existiert bereits "
                    "eine nicht abgeschlossene Fleurop-Buchung. "
                    "Bitte das Buchungsjournal prüfen."
                )

            blocking = Booking.search([
                ("card_id", "=", values["card_id"]),
                (
                    "fleurop_environment",
                    "=",
                    values["fleurop_environment"],
                ),
                ("state", "in", ["pending", "uncertain"]),
            ], limit=1)

            if blocking:
                raise UserError(
                    "Für diesen Fleurop-Gutschein existiert "
                    "eine ungeklärte Buchung."
                )

            booking = Booking.create({
                **values,
                "state": "pending",
            })

            return {
                "id": booking.id,
                "state": "pending",
            }

    @api.model
    def _finish_booking(self, booking_id, state, message=""):
        """Buchungsergebnis unabhängig vom Auftrag speichern."""

        if state not in ("done", "failed", "uncertain"):
            raise UserError(
                "Ungültiger Fleurop-Buchungsstatus."
            )

        with self.env.registry.cursor() as cr:
            env = api.Environment(
                cr,
                self.env.uid,
                dict(self.env.context),
            )

            Booking = env["fleurop.booking"].sudo()

            cr.execute(
                """
                SELECT id
                  FROM fleurop_booking
                 WHERE id = %s
                   FOR UPDATE
                """,
                (booking_id,),
            )

            if not cr.fetchone():
                raise UserError(
                    "Fleurop-Buchung nicht gefunden."
                )

            booking = Booking.browse(booking_id)

            if booking.state != "pending":
                raise UserError(
                    "Diese Fleurop-Buchung wurde bereits "
                    "abgeschlossen."
                )

            booking.write({
                "state": state,
                "response_message": str(message or ""),
                "booked_at": (
                    fields.Datetime.now()
                    if state == "done"
                    else False
                ),
            })

    @api.model
    def _execute_booking(self, config, values):
        """Fleurop-Buchung mit dauerhaftem Buchungsjournal."""

        config.ensure_one()

        reservation = self._reserve_booking(values)

        # Bereits erfolgreich gebucht:
        # Keine erneute Anfrage an Fleurop.
        if reservation["state"] == "done":
            return {
                "success": True,
                "booking_id": reservation["id"],
                "already_booked": True,
            }

        booking_id = reservation["id"]
        api_client = None
        booking_started = False

        try:
            api_client = config._get_fleurop_api()
            api_client.login()

            operator = self.env.user.name

            status = api_client.get_card_status(
                card_id=values["card_id"],
                card_type=values["card_type"],
                operator=operator,
                ean=values.get("ean") or "",
            )

            self._validate_booking_status(values, status)

            # Ab hier kann eine externe Buchung erfolgt sein.
            booking_started = True

            result = api_client.execute_booking(
                booking_action=values["booking_action"],
                card_id=values["card_id"],
                card_type=values["card_type"],
                ean=values.get("ean") or "",
                value_cent=values["amount_cent"],
                operator=operator,
            )

        except Exception as exc:
            state = (
                "uncertain"
                if booking_started
                else "failed"
            )

            message = (
                str(exc)
                if isinstance(exc, (FleuropAPIError, UserError))
                else f"Interner Fehler: {type(exc).__name__}"
            )

            self._finish_booking(
                booking_id,
                state,
                message,
            )

            if booking_started:
                raise UserError(
                    "Das Fleurop-Buchungsergebnis ist ungeklärt.\n"
                    "Bitte nicht erneut buchen und das "
                    "Buchungsjournal prüfen.\n\n"
                    f"{message}"
                ) from None

            raise UserError(
                f"Fleurop-Buchung nicht ausgeführt:\n{message}"
            ) from None

        finally:
            if api_client is not None:
                api_client.close()

        self._finish_booking(
            booking_id,
            "done",
            result.get("statusMessage") or "OK",
        )

        return {
            "success": True,
            "booking_id": booking_id,
            "already_booked": False,
        }

    @api.model
    def _validate_booking_status(self, values, status):
        """Aktuellen Fleurop-Status gegen Buchungsdaten prüfen."""

        action = values["booking_action"]
        amount = values["amount_cent"]

        if type(amount) is not int or amount <= 0:
            raise UserError(
                "Ungültiger Fleurop-Buchungsbetrag."
            )

        if status["cardId"] != values["card_id"]:
            raise UserError(
                "Die Fleurop-Gutscheinnummer stimmt nicht überein."
            )

        if status["cardType"] != values["card_type"]:
            raise UserError(
                "Die Fleurop-Kartenart stimmt nicht überein."
            )

        if status["bookingAction"] != action:
            raise UserError(
                "Der Fleurop-Gutscheinstatus hat sich geändert. "
                "Die vorgesehene Buchung ist nicht mehr möglich."
            )

        if action in ("sell", "redeem"):
            if amount != status["valueCent"]:
                raise UserError(
                    "Der Festwert des Fleurop-Gutscheins "
                    "stimmt nicht mit dem Buchungsbetrag überein."
                )

        if action == "sell":
            if (
                not status["ean"]
                or status["ean"] != values.get("ean")
            ):
                raise UserError(
                    "Die EAN des Fleurop-Gutscheins "
                    "stimmt nicht überein."
                )

        elif action == "recharge_type":
            if not 500 <= amount <= 30000:
                raise UserError(
                    "Der Aufladebetrag muss zwischen "
                    "5,00 € und 300,00 € liegen."
                )

        elif action == "redeem_type":
            if amount > status["valueCent"]:
                raise UserError(
                    "Das Fleurop-Guthaben reicht nicht aus."
                )

        elif action != "redeem":
            raise UserError(
                "Unbekannte Fleurop-Buchungsaktion."
            )