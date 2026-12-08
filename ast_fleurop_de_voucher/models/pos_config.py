from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .fleurop_api import FleuropAPI, FleuropAPIError


_FLEUROP_SECRET_FIELDS = (
    "fleurop_partner",
    "fleurop_username",
    "fleurop_password",
    "fleurop_base_url",
)


class PosConfig(models.Model):
    _inherit = "pos.config"

    fleurop_enabled = fields.Boolean(
        string="Fleurop aktivieren",
        default=False,
        copy=False,
        help="Fleurop-Gutscheine an dieser Kasse verwalten.",
    )

    fleurop_partner = fields.Char(
        string="Fleurop-Partner-ID",
        groups="point_of_sale.group_pos_manager",
        copy=False,
    )

    fleurop_username = fields.Char(
        string="Fleurop-Benutzername",
        groups="point_of_sale.group_pos_manager",
        copy=False,
    )

    fleurop_password = fields.Char(
        string="Fleurop-Passwort",
        groups="point_of_sale.group_pos_manager",
        copy=False,
    )

    fleurop_base_url = fields.Char(
        string="Fleurop REST-API Base-URL",
        groups="point_of_sale.group_pos_manager",
        copy=False,
    )

    fleurop_sale_product_id = fields.Many2one(
        "product.product",
        string="Fleurop-Verkaufsartikel",
        domain=[("available_in_pos", "=", True)],
        check_company=True,
        copy=False,
        help="Artikel für den Verkauf und die "
            "Aufladung von Fleurop-Gutscheinen.",
    )

    fleurop_remainder_product_id = fields.Many2one(
        "product.product",
        string="Restwert-Artikel",
        domain=[("available_in_pos", "=", True)],
        check_company=True,
        copy=False,
        help="Artikel, der bei einer Festwerteinlösung "
            "über den offenen Zahlungsbetrag hinaus "
            "mit dem verbleibenden Restbetrag hinzugefügt wird. "
            "Üblicherweise ein eigener Geschenkgutschein.",
    )

    @api.constrains(
        "fleurop_enabled",
        "fleurop_partner",
        "fleurop_username",
        "fleurop_password",
        "fleurop_base_url",
    )
    def _check_fleurop_credentials(self):
        for config in self.sudo():
            if not config.fleurop_enabled:
                continue

            if not all((
                config.fleurop_partner,
                config.fleurop_username,
                config.fleurop_password,
                config.fleurop_base_url,
            )):
                raise ValidationError(
                    "Bitte alle Fleurop-Zugangsdaten hinterlegen."
                )

            try:
                url = urlsplit(config.fleurop_base_url)
            except ValueError:
                raise ValidationError(
                    "Ungültige Fleurop REST-API Base-URL."
                ) from None

            if (
                url.scheme != "https"
                or url.hostname not in (
                    "merkurportal.fleurop.de",
                    "merkurportaltest.fleurop.de",
                )
                or url.username is not None
                or url.password is not None
                or url.query
                or url.fragment
            ):
                raise ValidationError(
                    "Bitte eine gültige HTTPS-Adresse "
                    "des Fleurop-MerkurPortals hinterlegen."
                )

    @api.model
    def _load_pos_data_read(self, records, config):
        read_records = super()._load_pos_data_read(records, config)

        for record in read_records:
            for name in _FLEUROP_SECRET_FIELDS:
                record.pop(name, None)

        return read_records

    def _get_fleurop_api(self):
        """Kassenspezifischen Fleurop-API-Client erzeugen."""
        self.ensure_one()
        self.check_access("read")

        if not self.fleurop_enabled:
            raise UserError(
                "Fleurop ist an dieser Kasse nicht aktiviert."
            )

        config = self.sudo()
        config._check_fleurop_credentials()

        return FleuropAPI(
            base_url=config.fleurop_base_url,
            partner=config.fleurop_partner,
            username=config.fleurop_username,
            password=config.fleurop_password,
            device_id=f"KASSE-{self.id}",
        )

    def action_fleurop_test_connection(self):
        """Fleurop-Verbindung dieser Kasse testen."""
        self.ensure_one()

        if not self.env.user.has_group(
            "point_of_sale.group_pos_manager"
        ):
            raise AccessError(
                "Nur Kassenadministratoren dürfen "
                "die Fleurop-Verbindung testen."
            )

        self.check_access("write")

        api = self._get_fleurop_api()

        try:
            api.login()

            card_types = ", ".join(
                card["name"] for card in api.card_list
            )

            is_test = (
                urlsplit(api.BASE_URL).hostname
                == "merkurportaltest.fleurop.de"
            )

            environment = (
                "Testsystem" if is_test else "Produktivsystem"
            )

        except FleuropAPIError as exc:
            raise UserError(str(exc)) from None

        finally:
            api.close()

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Fleurop – Verbindung erfolgreich",
                "message": (
                    f"Umgebung: {environment}\n"
                    f"Device-ID: KASSE-{self.id}\n"
                    f"Kartenarten: {card_types}"
                ),
                "type": "success",
                "sticky": True,
            },
        }

    def fleurop_get_card_types(self):
        self.ensure_one()

        api = self._get_fleurop_api()

        try:
            api.login()

            return [
                {
                    "type": card["type"],
                    "name": card["name"],
                }
                for card in api.card_list
            ]

        except FleuropAPIError as exc:
            raise UserError(str(exc)) from None

        finally:
            api.close()

    def fleurop_read_card(self, card_id, card_type, ean=""):
        self.ensure_one()

        card_id = str(card_id or "").strip()
        card_type = str(card_type or "").strip()
        ean = str(ean or "").strip()

        if not card_id:
            raise UserError(
                "Bitte eine Gutscheinnummer eingeben."
            )

        api = self._get_fleurop_api()

        try:
            api.login()

            if card_type not in [
                card["type"] for card in api.card_list
            ]:
                raise UserError("Ungültige Fleurop-Kartenart.")

            return api.get_card_status(
                card_id=card_id,
                card_type=card_type,
                operator=self.env.user.name,
                ean=ean,
            )

        except FleuropAPIError as exc:
            raise UserError(str(exc)) from None

        finally:
            api.close()

    def _fleurop_check_booking_session(self, session_id):
        """Berechtigung und Kassensitzung prüfen."""

        self.ensure_one()
        self.check_access("read")

        if not self.env.user.has_group(
            "point_of_sale.group_pos_user"
        ):
            raise AccessError(
                "Keine Berechtigung für Fleurop-Buchungen."
            )

        if not self.fleurop_enabled:
            raise UserError(
                "Fleurop ist an dieser Kasse nicht aktiviert."
            )

        if type(session_id) is not int or session_id <= 0:
            raise UserError(
                "Ungültige Kassensitzung."
            )

        session = self.env["pos.session"].browse(
            session_id
        ).exists()

        if not session:
            raise UserError(
                "Kassensitzung nicht gefunden."
            )

        session.check_access("read")

        if session.config_id != self:
            raise UserError(
                "Die Kassensitzung gehört zu einer "
                "anderen Kasse."
            )

        if session != self.current_session_id:
            raise UserError(
                "Die Kassensitzung ist nicht mehr aktuell."
            )

        if session.state != "opened":
            raise UserError(
                "Die Kassensitzung ist nicht geöffnet."
            )

        if (
            session.user_id != self.env.user
            and not self.env.user.has_group(
                "point_of_sale.group_pos_manager"
            )
        ):
            raise AccessError(
                "Keine Berechtigung für diese Kassensitzung."
            )

        if self.currency_id.name != "EUR":
            raise UserError(
                "Fleurop-Buchungen sind nur in Euro möglich."
            )

        return session

    def _fleurop_get_booking_environment(self):
        """Partner und Umgebung für das Journal ermitteln."""

        self.ensure_one()
        self.check_access("read")

        config = self.sudo()
        config._check_fleurop_credentials()

        hostname = urlsplit(
            config.fleurop_base_url
        ).hostname

        environment = (
            "test"
            if hostname == "merkurportaltest.fleurop.de"
            else "production"
        )

        return {
            "fleurop_partner": config.fleurop_partner,
            "fleurop_environment": environment,
        }

    def fleurop_book_order(self, session_id, order_uuid):
        """Fleurop-Positionen eines Auftragsentwurfs buchen."""

        self.ensure_one()

        session = self._fleurop_check_booking_session(
            session_id
        )

        if not isinstance(order_uuid, str) or not order_uuid:
            raise UserError(
                "Ungültige Auftrags-UUID."
            )

        order = self.env["pos.order"].search([
            ("uuid", "=", order_uuid),
            ("session_id", "=", session.id),
        ], limit=1)

        if not order:
            raise UserError(
                "Der Kassenauftrag wurde noch nicht "
                "synchronisiert."
            )

        order.check_access("write")

        order._check_fleurop_payment()

        bookings = order._prepare_fleurop_bookings()

        if not bookings:
            raise UserError(
                "Der Auftrag enthält keine "
                "Fleurop-Buchungspositionen."
            )

        # Während der Entwicklung ausschließlich Testbuchungen.
        if any(
            values["fleurop_environment"] != "test"
            for values in bookings
        ):
            raise UserError(
                "Fleurop-Buchungen sind derzeit nur "
                "im Testsystem freigegeben."
            )

        Booking = self.env["fleurop.booking"]

        results = []

        for values in bookings:
            results.append(
                Booking._execute_booking(self, values)
            )

        return {
            "success": True,
            "bookings": results,
        }

    def _fleurop_prepare_sale_booking(
        self,
        order,
        line,
        session,
        environment,
    ):
        """Buchungsdaten einer Verkaufsposition prüfen."""

        if (
            not self.fleurop_sale_product_id
            or line.product_id != self.fleurop_sale_product_id
        ):
            raise UserError(
                "Ungültiger Fleurop-Verkaufsartikel."
            )

        if line.fleurop_booking_action not in (
            "sell",
            "recharge_type",
        ):
            raise UserError(
                "Ungültige Fleurop-Verkaufsaktion."
            )

        if line.qty != 1 or line.discount != 0:
            raise UserError(
                "Menge und Rabatt einer Fleurop-Verkaufsposition "
                "dürfen nicht verändert werden."
            )

        if order.currency_id.compare_amounts(
            line.price_subtotal_incl,
            line.fleurop_amount_cent / 100,
        ) != 0:
            raise UserError(
                "Positionsbetrag und Fleurop-Buchungsbetrag "
                "stimmen nicht überein."
            )

        return self._fleurop_prepare_booking_values(
            order,
            line,
            session,
            environment,
            "sale",
        )

    def _fleurop_prepare_payment_booking(
        self,
        order,
        payment,
        session,
        environment,
    ):
        """Buchungsdaten einer Zahlungsposition prüfen."""

        if (
            payment.payment_method_id.payment_method_type
            != "fleurop"
        ):
            raise UserError(
                "Ungültige Fleurop-Zahlungsmethode."
            )

        if payment.fleurop_booking_action not in (
            "redeem",
            "redeem_type",
        ):
            raise UserError(
                "Ungültige Fleurop-Einlösungsaktion."
            )

        if payment.is_change:
            raise UserError(
                "Fleurop darf nicht als Rückgeld verwendet werden."
            )

        if order.currency_id.compare_amounts(
            payment.amount,
            payment.fleurop_amount_cent / 100,
        ) != 0:
            raise UserError(
                "Zahlungsbetrag und Fleurop-Buchungsbetrag "
                "stimmen nicht überein."
            )

        return self._fleurop_prepare_booking_values(
            order,
            payment,
            session,
            environment,
            "payment",
        )

    def _fleurop_prepare_booking_values(
        self,
        order,
        position,
        session,
        environment,
        source_type,
    ):
        """Gemeinsame Buchungsdaten für das Journal erzeugen."""

        if (
            not order.uuid
            or not position.uuid
            or not position.fleurop_card_id
            or not position.fleurop_card_type
            or not position.fleurop_booking_action
            or position.fleurop_amount_cent <= 0
        ):
            raise UserError(
                "Unvollständige Fleurop-Buchungsdaten."
            )

        return {
            "order_uuid": order.uuid,
            "line_uuid": position.uuid,
            "source_type": source_type,
            "config_id": self.id,
            "session_id": session.id,
            "user_id": self.env.uid,
            "card_id": position.fleurop_card_id,
            "card_type": position.fleurop_card_type,
            "ean": position.fleurop_ean or False,
            "booking_action": position.fleurop_booking_action,
            "amount_cent": position.fleurop_amount_cent,
            **environment,
        }