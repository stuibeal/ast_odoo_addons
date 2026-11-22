from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    dsfinvk_gv_typ = fields.Char(
        string="DSFinV-K-GV_TYP",
        copy=False,
        readonly=True,
    )
