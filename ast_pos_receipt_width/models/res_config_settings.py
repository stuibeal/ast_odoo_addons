from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ast_receipt_paper_mm = fields.Selection(
        related="pos_config_id.ast_receipt_paper_mm",
        readonly=False,
    )

    ast_receipt_dpi = fields.Selection(
        related="pos_config_id.ast_receipt_dpi",
        readonly=False,
    )

    ast_receipt_printable_mm = fields.Float(
        related="pos_config_id.ast_receipt_printable_mm",
        readonly=False,
    )

    ast_receipt_override_px = fields.Integer(
        related="pos_config_id.ast_receipt_override_px",
        readonly=False,
    )

    ast_receipt_effective_px = fields.Integer(
        related="pos_config_id.ast_receipt_effective_px",
        readonly=True,
    )