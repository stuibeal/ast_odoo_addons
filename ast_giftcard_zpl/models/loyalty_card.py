from odoo import _, models
from odoo.exceptions import UserError


class LoyaltyCard(models.Model):
    _inherit = "loyalty.card"

    def action_print_zpl_label(self):
        for card in self:
            program = card.program_id

            if program.program_type != "gift_card":
                raise UserError(_("This is not a gift card."))

            if not program.zpl_label_id or not program.zpl_printer_id:
                raise UserError(_(
                    "No ZPL label or printer configured "
                    "for this gift card program."
                ))

            program.zpl_label_id.print_label(
                program.zpl_printer_id,
                card,
            )

        return True