from odoo import fields, models


class PosPayment(models.Model):
    _inherit = "pos.payment"

    fleurop_card_id = fields.Char(copy=False)
    fleurop_card_type = fields.Char(copy=False)
    fleurop_ean = fields.Char(copy=False)

    fleurop_booking_action = fields.Selection(
        [
            ("redeem", "Festwerteinlösung"),
            ("redeem_type", "Flexible Einlösung"),
        ],
        copy=False,
    )

    fleurop_amount_cent = fields.Integer(copy=False)