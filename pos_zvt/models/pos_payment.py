from odoo import fields, models


class PosPayment(models.Model):
    _inherit = "pos.payment"

    zvt_terminal_id = fields.Char(
        string="ZVT Terminal ID",
        readonly=True,
    )

    zvt_trace_number = fields.Char(
        string="ZVT Trace Number",
        readonly=True,
    )

    zvt_receipt_number = fields.Char(
        string="ZVT Receipt Number",
        readonly=True,
    )

    zvt_card_name = fields.Char(
        string="ZVT Card",
        readonly=True,
    )

    zvt_merchant_receipt = fields.Text(
        string="ZVT Merchant Receipt",
        readonly=True,
    )
