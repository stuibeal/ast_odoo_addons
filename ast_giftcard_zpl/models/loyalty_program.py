from odoo import fields, models


class LoyaltyProgram(models.Model):
    _inherit = "loyalty.program"

    zpl_label_id = fields.Many2one(
        comodel_name="printing.label.zpl2",
        string="ZPL2-Gutscheinvorlage",
        domain=[("model_id.model", "=", "loyalty.card")],
    )

    zpl_printer_id = fields.Many2one(
        comodel_name="printing.printer",
        string="ZPL2-Gutscheindrucker",
    )