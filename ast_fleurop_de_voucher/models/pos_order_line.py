from odoo import api, fields, models


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    fleurop_card_id = fields.Char(
        string="Fleurop-Gutscheinnummer",
        copy=False,
    )

    fleurop_card_type = fields.Char(
        string="Fleurop-Kartenart",
        copy=False,
    )

    fleurop_ean = fields.Char(
        string="Fleurop-EAN",
        copy=False,
    )

    fleurop_booking_action = fields.Selection(
        selection=[
            ("sell", "Verkauf"),
            ("recharge_type", "Aufladung"),
            ("redeem", "Festwerteinlösung"),
            ("redeem_type", "Flexible Einlösung"),
        ],
        string="Fleurop-Buchungsaktion",
        copy=False,
    )

    fleurop_amount_cent = fields.Integer(
        string="Fleurop-Buchungsbetrag in Cent",
        copy=False,
    )

    @api.model
    def _load_pos_data_fields(self, config):
        return super()._load_pos_data_fields(config) + [
            "fleurop_card_id",
            "fleurop_card_type",
            "fleurop_ean",
            "fleurop_booking_action",
            "fleurop_amount_cent",
        ]