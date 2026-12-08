from odoo import models
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _get_fleurop_order_lines(self):
        """Alle Fleurop-relevanten Artikelpositionen ermitteln."""

        self.ensure_one()

        product = self.session_id.config_id.fleurop_sale_product_id

        return self.lines.filtered(
            lambda line: (
                (product and line.product_id == product)
                or line.fleurop_booking_action
                or line.fleurop_card_id
                or line.fleurop_card_type
                or line.fleurop_ean
                or line.fleurop_amount_cent
            )
        )

    def _get_fleurop_payments(self):
        """Alle Fleurop-relevanten Zahlungspositionen ermitteln."""

        self.ensure_one()

        return self.payment_ids.filtered(
            lambda payment: (
                payment.payment_method_id.payment_method_type
                == "fleurop"
                or payment.fleurop_booking_action
                or payment.fleurop_card_id
                or payment.fleurop_card_type
                or payment.fleurop_ean
                or payment.fleurop_amount_cent
            )
        )

    def _prepare_fleurop_bookings(self):
        """Alle Fleurop-Buchungsdaten des Auftrags vorbereiten."""

        self.ensure_one()

        lines = self._get_fleurop_order_lines()
        payments = self._get_fleurop_payments()

        if not lines and not payments:
            return []

        session = self.session_id
        config = session.config_id

        if not config.fleurop_enabled:
            raise UserError(
                "Fleurop ist an dieser Kasse nicht aktiviert."
            )

        if self.currency_id.name != "EUR":
            raise UserError(
                "Fleurop-Buchungen sind nur in Euro möglich."
            )

        environment = config._fleurop_get_booking_environment()

        bookings = []

        for line in lines:
            bookings.append(
                config._fleurop_prepare_sale_booking(
                    self,
                    line,
                    session,
                    environment,
                )
            )

        for payment in payments:
            bookings.append(
                config._fleurop_prepare_payment_booking(
                    self,
                    payment,
                    session,
                    environment,
                )
            )

        card_ids = [
            values["card_id"]
            for values in bookings
        ]

        if len(card_ids) != len(set(card_ids)):
            raise UserError(
                "Ein Fleurop-Gutschein ist mehrfach "
                "im Auftrag enthalten."
            )

        position_uuids = [
            values["line_uuid"]
            for values in bookings
        ]

        if len(position_uuids) != len(set(position_uuids)):
            raise UserError(
                "Doppelte Fleurop-Positions-UUID."
            )

        return bookings

    def _check_fleurop_bookings(self):
        """Verbindliche Fleurop-Buchungen des Auftrags prüfen."""

        self.ensure_one()

        prepared = self._prepare_fleurop_bookings()

        Booking = self.env["fleurop.booking"].sudo()

        bookings = Booking.search([
            ("order_uuid", "=", self.uuid),
            ("state", "in", ["pending", "done", "uncertain"]),
        ])

        # Auch entfernte Buchungspositionen erkennen.
        if set(bookings.mapped("line_uuid")) != {
            values["line_uuid"]
            for values in prepared
        }:
            raise UserError(
                "Die Fleurop-Buchungen stimmen nicht "
                "mit den Auftragspositionen überein."
            )

        for values in prepared:
            booking = bookings.filtered(
                lambda b: b.line_uuid == values["line_uuid"]
            )

            if len(booking) != 1 or booking.state != "done":
                raise UserError(
                    "Für den Fleurop-Gutschein "
                    f"{values['card_id']} "
                    "liegt keine bestätigte Buchung vor."
                )

            for name, value in values.items():
                # Der abschließende Benutzer darf vom
                # ursprünglichen Buchungsbenutzer abweichen.
                if name == "user_id":
                    continue

                current = booking[name]

                if booking._fields[name].type == "many2one":
                    current = current.id

                if (current or False) != (value or False):
                    raise UserError(
                        "Die Fleurop-Buchungsdaten wurden "
                        "nachträglich verändert."
                    )

    def action_pos_order_paid(self):
        """Fleurop-Buchungen vor dem Abschluss sicherstellen."""

        for order in self:
            order._check_fleurop_bookings()

        return super().action_pos_order_paid()

    def _check_fleurop_payment(self):
        """Zahlungsbetrag vor externer Fleurop-Buchung prüfen."""

        self.ensure_one()

        if self.state != "draft":
            raise UserError(
                "Der Fleurop-Auftrag muss sich im "
                "Entwurfszustand befinden."
            )

        if not self.lines:
            raise UserError(
                "Der Kassenauftrag enthält keine Positionen."
            )

        if self.currency_id.name != "EUR":
            raise UserError(
                "Fleurop-Buchungen sind nur in Euro möglich."
            )

        if self.currency_id.compare_amounts(
            self.amount_total, 0
        ) <= 0:
            raise UserError(
                "Der Auftragsbetrag muss positiv sein."
            )

        paid = sum(self.payment_ids.mapped("amount"))

        if self.currency_id.compare_amounts(
            paid, self.amount_total
        ) != 0:
            raise UserError(
                "Der Fleurop-Auftrag ist nicht vollständig "
                "oder nicht korrekt bezahlt."
            )

    def _get_fleurop_blocking_bookings(self):
        """Buchungen ermitteln, die nicht verworfen werden dürfen."""

        self.ensure_one()

        return self.env["fleurop.booking"].sudo().search([
            ("order_uuid", "=", self.uuid),
            ("state", "in", [
                "pending",
                "done",
                "uncertain",
            ]),
        ])

    def unlink(self):
        """Löschen bereits gebuchter Fleurop-Aufträge verhindern."""

        for order in self:
            if order._get_fleurop_blocking_bookings():
                raise UserError(
                    "Dieser Auftrag enthält bereits ausgeführte "
                    "oder ungeklärte Fleurop-Buchungen und "
                    "darf nicht gelöscht werden."
                )

        return super().unlink()