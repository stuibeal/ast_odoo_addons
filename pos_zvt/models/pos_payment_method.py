from odoo import fields, models


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    def _get_payment_terminal_selection(self):
        selection = super()._get_payment_terminal_selection()
        selection.append(("zvt", "ZVT"))
        return selection

    zvt_terminal_ip = fields.Char(
        string="ZVT Terminal IP",
    )

    zvt_terminal_port = fields.Integer(
        string="ZVT Terminal Port",
        default=20007,
    )
