from odoo import models
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = "pos.order"

    def _get_fleurop_order_lines(self):
        """Alle Fleurop-relevanten Auftragspositionen ermitteln."""

        self.ensure_one()

        programs = self.env["loyalty.program"].sudo().search([
            ("is_fleurop", "=", True),
            ("program_type", "=", "gift_card"),
        ])

        products = programs.mapped("trigger_product_ids")

        return self.lines.filtered(
            lambda line: (
                line.product_id in products
                or line.fleurop_booking_action
                or line.fleurop_card_id
                or line.fleurop_card_type
                or line.fleurop_ean
                or line.fleurop_amount_cent
                or line.coupon_id.program_id.is_fleurop
                or line.reward_id.program_id.is_fleurop
            )
        )

    def _check_fleurop_order_lines(self):
        """Vollständigkeit der Fleurop-Buchungsdaten prüfen."""

        self.ensure_one()

        lines = self._get_fleurop_order_lines()

        if not lines:
            return lines

        if not self.session_id.config_id.fleurop_enabled:
            raise UserError(
                "Fleurop ist an dieser Kasse nicht aktiviert."
            )

        for line in lines:
            if (
                not line.uuid
                or not line.fleurop_card_id
                or not line.fleurop_card_type
                or not line.fleurop_booking_action
                or line.fleurop_amount_cent <= 0
            ):
                raise UserError(
                    "Unvollständige Fleurop-Buchungsdaten "
                    f"für {line.product_id.display_name}."
                )

        return lines

    def _check_fleurop_bookings(self):
        """Verbindliche Fleurop-Buchungen des Auftrags prüfen."""

        self.ensure_one()

        lines = self._check_fleurop_order_lines()

        Booking = self.env["fleurop.booking"].sudo()

        bookings = Booking.search([
            ("order_uuid", "=", self.uuid),
            ("state", "in", ["pending", "done", "uncertain"]),
        ])

        # Auch entfernte Buchungspositionen erkennen.
        if set(bookings.mapped("line_uuid")) != set(
            lines.mapped("uuid")
        ):
            raise UserError(
                "Die Fleurop-Buchungen stimmen nicht "
                "mit den Auftragspositionen überein."
            )

        if not lines:
            return

        config = self.session_id.config_id

        environment = config._fleurop_get_booking_environment()

        for line in lines:
            booking = bookings.filtered(
                lambda b: b.line_uuid == line.uuid
            )

            if len(booking) != 1 or booking.state != "done":
                raise UserError(
                    "Für den Fleurop-Gutschein "
                    f"{line.fleurop_card_id} "
                    "liegt keine bestätigte Buchung vor."
                )

            values = config._fleurop_prepare_sale_booking(
                self,
                line,
                self.session_id,
                environment,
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