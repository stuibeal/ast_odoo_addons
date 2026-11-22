from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = "pos.config"

    ast_receipt_paper_mm = fields.Selection(
        [("58", "58 mm"), ("80", "80 mm")],
        string="Receipt paper width",
        default="80",
        required=True,
    )
    ast_receipt_dpi = fields.Selection(
        [("180", "180 dpi"), ("203", "203 dpi"), ("300", "300 dpi")],
        string="Printer resolution",
        default="180",
        required=True,
    )
    ast_receipt_printable_mm = fields.Float(
        string="Printable width (mm)",
        default=72.0,
        digits=(6, 2),
        help="Physical printable width, not the full paper width. E.g. 72 mm for many 80 mm printers or 48 mm for many 58 mm printers.",
    )
    ast_receipt_override_px = fields.Integer(
        string="Override raster width (px)",
        default=512,
        help="Set to 0 for automatic calculation from printable width and DPI. Default 512 preserves existing Odoo behavior.",
    )
    ast_receipt_effective_px = fields.Integer(
        string="Effective raster width (px)",
        compute="_compute_ast_receipt_effective_px",
    )

    @api.depends("ast_receipt_printable_mm", "ast_receipt_dpi", "ast_receipt_override_px")
    def _compute_ast_receipt_effective_px(self):
        for rec in self:
            rec.ast_receipt_effective_px = (
                rec.ast_receipt_override_px
                if rec.ast_receipt_override_px > 0
                else round(rec.ast_receipt_printable_mm * int(rec.ast_receipt_dpi or "180") / 25.4)
            )

    @api.constrains("ast_receipt_paper_mm", "ast_receipt_printable_mm", "ast_receipt_override_px", "ast_receipt_dpi")
    def _check_ast_receipt_width(self):
        for rec in self:
            if not 0 < rec.ast_receipt_printable_mm <= int(rec.ast_receipt_paper_mm):
                raise ValidationError("Printable width must be greater than zero and not exceed paper width.")
            if rec.ast_receipt_override_px < 0:
                raise ValidationError("Raster width override must be 0 or a positive number.")
            if not 128 <= rec.ast_receipt_effective_px <= 2048:
                raise ValidationError("Effective raster width must be between 128 and 2048 pixels.")

    @api.onchange("ast_receipt_paper_mm")
    def _onchange_ast_receipt_paper_mm(self):
        for rec in self:
            rec.ast_receipt_printable_mm = 48.0 if rec.ast_receipt_paper_mm == "58" else 72.0
            rec.ast_receipt_override_px = 0

    @api.onchange("ast_receipt_dpi", "ast_receipt_printable_mm")
    def _onchange_ast_receipt_dpi_or_printable(self):
        for rec in self:
            if rec.ast_receipt_override_px == 512:
                # Switching away from the backwards-compatible default enables calculation.
                rec.ast_receipt_override_px = 0

    @api.model
    def _load_pos_data_fields(self, config):
        fields_to_load = super()._load_pos_data_fields(config)
        return list(dict.fromkeys(fields_to_load + ["ast_receipt_effective_px"]))
