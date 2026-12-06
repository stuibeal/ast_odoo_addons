from odoo import api, fields, models


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    is_fleurop = fields.Boolean(
        string="Fleurop-Gutschein",
        default=False,
        help="Gutscheine dieses Programms werden über "
             "die Fleurop-API verwaltet.",
    )

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + [
            "is_fleurop",
        ]