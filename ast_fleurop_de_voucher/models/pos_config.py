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