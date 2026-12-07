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

    fleurop_remainder_program_id = fields.Many2one(
        comodel_name="loyalty.program",
        string="Restwert-Geschenkkartenprogramm",
        domain=[
            ("program_type", "=", "gift_card"),
            ("is_fleurop", "=", False),
            ("active", "=", True),
            ("pos_ok", "=", True),
        ],
        check_company=True,
        copy=False,
        help=(
            "Geschenkkartenprogramm zur Ausstellung eigener "
            "Restwertgutscheine bei der Einlösung von "
            "Fleurop-Festwertgutscheinen."
        ),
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

    @api.constrains(
        "fleurop_enabled",
        "fleurop_remainder_program_id",
        "company_id",
    )
    def _check_fleurop_remainder_program(self):
        for config in self.sudo():
            if not config.fleurop_enabled:
                continue

            program = config.fleurop_remainder_program_id

            if not program:
                continue

            if (
                program.program_type != "gift_card"
                or program.is_fleurop
                or not program.active
                or not program.pos_ok
            ):
                raise ValidationError(
                    "Als Restwertprogramm muss ein aktives, "
                    "eigenes POS-Geschenkkartenprogramm "
                    "ausgewählt werden."
                )

            if (
                program.pos_config_ids
                and config not in program.pos_config_ids
            ):
                raise ValidationError(
                    "Das Restwert-Geschenkkartenprogramm "
                    "ist für diese Kasse nicht freigegeben."
                )

            if (
                program.company_id
                and program.company_id != config.company_id
            ):
                raise ValidationError(
                    "Das Restwert-Geschenkkartenprogramm "
                    "gehört zu einem anderen Unternehmen."
                )

            if program.currency_id != config.currency_id:
                raise ValidationError(
                    "Das Restwert-Geschenkkartenprogramm "
                    "verwendet eine andere Währung."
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

    def fleurop_prepare_sale(self, program_id, card_id, card_type, ean=""):
        """Physische Fleurop-Karte für den POS-Verkauf vorbereiten."""
        self.ensure_one()
        self.check_access("read")

        program = self.env["loyalty.program"].browse(
            program_id
        ).exists()

        if (
            not program
            or not program.is_fleurop
            or program.program_type != "gift_card"
            or not program.active
            or not program.pos_ok
        ):
            raise UserError(
                "Ungültiges Fleurop-Geschenkkartenprogramm."
            )

        if (
            program.pos_config_ids
            and self not in program.pos_config_ids
        ):
            raise UserError(
                "Das Fleurop-Programm ist für diese "
                "Kasse nicht freigegeben."
            )

        if (
            program.company_id
            and program.company_id != self.company_id
        ):
            raise UserError(
                "Das Fleurop-Programm gehört zu "
                "einem anderen Unternehmen."
            )

        if program.currency_id != self.currency_id:
            raise UserError(
                "Das Fleurop-Programm verwendet "
                "eine andere Währung."
            )

        status = self.fleurop_read_card(
            card_id, card_type, ean
        )

        if status["bookingAction"] not in (
            "sell",
            "recharge_type",
        ):
            raise UserError(
                "Dieser Fleurop-Gutschein kann "
                "nicht verkauft oder aufgeladen werden."
            )

        Card = self.env["loyalty.card"].sudo()

        card = Card.search([
            ("code", "=", status["cardId"]),
        ], limit=1)

        if card:
            if card.program_id != program:
                raise UserError(
                    "Diese Gutscheinnummer ist bereits "
                    "einem anderen Programm zugeordnet."
                )
        else:
            card = Card.with_context(
                loyalty_no_mail=True,
                action_no_send_mail=True,
            ).create({
                "program_id": program.id,
                "code": status["cardId"],
                "points": 0.0,
            })

        card_fields = card._load_pos_data_fields(self)

        return {
            "status": status,
            "data": {
                "loyalty.card": card.read(
                    card_fields, load=False
                ),
            },
        }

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

    def _fleurop_check_booking_program(self, program_id):
        """Fleurop-Geschenkkartenprogramm prüfen."""

        self.ensure_one()
        self.check_access("read")

        if type(program_id) is not int or program_id <= 0:
            raise UserError(
                "Ungültiges Fleurop-Geschenkkartenprogramm."
            )

        program = self._get_program_ids().filtered(
            lambda p: p.id == program_id
        )

        if (
            not program
            or not program.active
            or not program.is_fleurop
            or program.program_type != "gift_card"
        ):
            raise UserError(
                "Das Fleurop-Geschenkkartenprogramm "
                "ist an dieser Kasse nicht verfügbar."
            )

        if (
            program.company_id
            and program.company_id != self.company_id
        ):
            raise UserError(
                "Das Fleurop-Programm gehört zu "
                "einem anderen Unternehmen."
            )

        return program

    def fleurop_book_order(self, session_id, order_uuid):
        """Fleurop-Verkaufspositionen eines Entwurfs buchen."""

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

        if order.state != "draft":
            raise UserError(
                "Der Kassenauftrag befindet sich nicht "
                "mehr im Entwurfszustand."
            )

        environment = self._fleurop_get_booking_environment()

        order._check_fleurop_payment()

        # Während der Entwicklung ausschließlich Testbuchungen.
        if environment["fleurop_environment"] != "test":
            raise UserError(
                "Fleurop-Buchungen sind derzeit nur "
                "im Testsystem freigegeben."
            )

        Booking = self.env["fleurop.booking"]

        bookings = []

        for line in order._check_fleurop_order_lines():
            values = self._fleurop_prepare_sale_booking(
                order,
                line,
                session,
                environment,
            )

            bookings.append(values)

        if not bookings:
            raise UserError(
                "Der Auftrag enthält keine "
                "Fleurop-Buchungspositionen."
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

        if line.fleurop_booking_action not in (
            "sell",
            "recharge_type",
        ):
            raise UserError(
                "Diese Fleurop-Buchungsaktion wird "
                "noch nicht unterstützt."
            )

        if (
            not line.uuid
            or not line.fleurop_card_id
            or not line.fleurop_card_type
            or line.fleurop_amount_cent <= 0
        ):
            raise UserError(
                "Unvollständige Fleurop-Buchungsdaten."
            )

        if line.qty != 1 or line.discount != 0:
            raise UserError(
                "Menge und Rabatt einer Fleurop-Verkaufsposition "
                "dürfen nicht verändert werden."
            )

        amount = line.fleurop_amount_cent / 100

        if order.currency_id.compare_amounts(
            line.price_subtotal_incl,
            amount,
        ) != 0:
            raise UserError(
                "Positionsbetrag und Fleurop-Buchungsbetrag "
                "stimmen nicht überein."
            )

        card = self.env["loyalty.card"].sudo().search([
            ("code", "=", line.fleurop_card_id),
        ], limit=1)

        if not card:
            raise UserError(
                "Die Fleurop-Karte wurde noch nicht "
                "in Odoo registriert."
            )

        program = self._fleurop_check_booking_program(
            card.program_id.id
        )

        if (
            program.pricelist_ids
            and order.pricelist_id not in program.pricelist_ids
        ):
            raise UserError(
                "Das Fleurop-Programm ist für die "
                "Auftragspreisliste nicht verfügbar."
            )

        if line.product_id not in program.trigger_product_ids:
            raise UserError(
                "Das Produkt gehört nicht zum "
                "Fleurop-Geschenkkartenprogramm."
            )

        return {
            "order_uuid": order.uuid,
            "line_uuid": line.uuid,
            "config_id": self.id,
            "session_id": session.id,
            "program_id": program.id,
            "user_id": self.env.uid,
            "card_id": line.fleurop_card_id,
            "card_type": line.fleurop_card_type,
            "ean": line.fleurop_ean or False,
            "booking_action": line.fleurop_booking_action,
            "amount_cent": line.fleurop_amount_cent,
            **environment,
        }