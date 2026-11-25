import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PosOrder(models.Model):
    _inherit = "pos.order"

    def confirm_coupon_programs(self, coupon_data):
        result = super().confirm_coupon_programs(coupon_data)

        coupon_report = result.get("coupon_report", {})

        for report_id, coupon_ids in list(coupon_report.items()):
            remaining_ids = []

            for coupon in self.env["loyalty.card"].sudo().browse(coupon_ids):
                program = coupon.program_id

                if (
                    program.program_type != "gift_card"
                    or not program.zpl_label_id
                    or not program.zpl_printer_id
                ):
                    remaining_ids.append(coupon.id)
                    continue

                try:
                    program.zpl_label_id.print_label(
                        program.zpl_printer_id,
                        coupon,
                    )

                    _logger.info(
                        "ZPL gift card printed (ID: %s)",
                        coupon.id,
                    )

                except Exception:
                    _logger.exception(
                        "ZPL gift card printing failed (ID: %s)",
                        coupon.id,
                    )
                    remaining_ids.append(coupon.id)

            if remaining_ids:
                coupon_report[report_id] = remaining_ids
            else:
                del coupon_report[report_id]

        return result