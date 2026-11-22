from odoo import models


class ReportSaleDetails(models.AbstractModel):
    _inherit = "report.point_of_sale.report_saledetails"

    def _get_report_values(self, docids, data=None):
        values = super()._get_report_values(docids, data=data)

        values["zvt_closing_receipt"] = False

        session_ids = values.get("session_ids") or []

        if len(session_ids) == 1:
            session = self.env["pos.session"].browse(session_ids[0]).exists()
            if session:
                values["zvt_closing_receipt"] = session.zvt_closing_receipt or False

        return values
