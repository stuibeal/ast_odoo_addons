from odoo import _, models
from odoo.exceptions import UserError


class PosSession(models.Model):
    _inherit = "pos.session"

    def _prepare_account_bank_statement_line_vals(self, session, sign, amount, reason, partner_id, extras):
        vals = super()._prepare_account_bank_statement_line_vals(session, sign, amount, reason, partner_id, extras)
        reason_id = extras.get("move_reason_id") if isinstance(extras, dict) else None
        if reason_id is None:
            return vals
        if type(reason_id) is not int or reason_id <= 0:
            raise UserError(_("Ungültiger Bargeldgrund."))
        move_reason = self.env["pos.move.reason"].sudo().browse(reason_id).exists()
        if not move_reason or not move_reason.active or move_reason.company_id != session.company_id:
            raise UserError(_("Der ausgewählte Bargeldgrund ist nicht zulässig."))
        if session.cash_journal_id not in move_reason.journal_ids:
            raise UserError(_("Der Bargeldgrund ist für dieses Kassenjournal nicht freigegeben."))
        if sign > 0:
            if not move_reason.is_income_reason:
                raise UserError(_("Dieser Grund ist nicht für Einzahlungen freigegeben."))
            account = move_reason.income_account_id
        else:
            if not move_reason.is_expense_reason:
                raise UserError(_("Dieser Grund ist nicht für Entnahmen freigegeben."))
            account = move_reason.expense_account_id
        if not account or not account.active or session.company_id not in account.company_ids:
            raise UserError(_("Für diesen Bargeldgrund ist kein gültiges Sachkonto hinterlegt."))
        vals["counterpart_account_id"] = account.id
        vals["dsfinvk_gv_typ"] = (
            move_reason.dsfinvk_gv_typ_in
            if sign > 0
            else move_reason.dsfinvk_gv_typ_out
        )
        return vals

    def _load_pos_data_models(self, config):
        models_to_load = super()._load_pos_data_models(config)
        return models_to_load + ["pos.move.reason"]
