from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class PosMoveReason(models.Model):
    _name = "pos.move.reason"
    _inherit = "pos.load.mixin"
    _description = "POS Cash Move Reason"
    _order = "name"

    name = fields.Char(string="Grund", required=True, translate=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", string="Gesellschaft", required=True, default=lambda self: self.env.company)
    journal_ids = fields.Many2many("account.journal", string="Erlaubte Kassenjournale", domain="[(\"type\", \"=\", \"cash\")]")
    is_income_reason = fields.Boolean(string="Für Einzahlungen")
    is_expense_reason = fields.Boolean(string="Für Entnahmen")
    income_account_id = fields.Many2one("account.account", string="Gegenkonto Einzahlung")
    dsfinvk_gv_typ_in = fields.Selection(
       selection=[
            ("Privateinlage", "Privateinlage"),
            ("Geldtransit", "Geldtransit"),
            ("Einzahlung", "Einzahlung"),
        ],
        string="DSFinV-K Einzahlung",
    )
    expense_account_id = fields.Many2one("account.account", string="Gegenkonto Entnahme")
    dsfinvk_gv_typ_out = fields.Selection(
        selection=[
            ("Privatentnahme", "Privatentnahme"),
            ("Geldtransit", "Geldtransit"),
            ("Lohnzahlung", "Lohnzahlung"),
            ("Auszahlung", "Auszahlung"),
        ],
        string="DSFinV-K Entnahme",
    )


    @api.constrains("company_id", "journal_ids", "is_income_reason", "is_expense_reason", "income_account_id", "expense_account_id")
    def _check_move_reason_configuration(self):
        for rec in self:
            if not rec.is_income_reason and not rec.is_expense_reason:
                raise ValidationError(_("Bitte mindestens eine Buchungsrichtung aktivieren."))
            if not rec.journal_ids:
                raise ValidationError(_("Bitte mindestens ein Kassenjournal auswählen."))
            if any(j.type != "cash" or j.company_id != rec.company_id for j in rec.journal_ids):
                raise ValidationError(_("Die Kassenjournale müssen zur Gesellschaft gehören und vom Typ Kasse sein."))
            for enabled, account in ((rec.is_income_reason, rec.income_account_id), (rec.is_expense_reason, rec.expense_account_id)):
                if enabled and (not account or not account.active or rec.company_id not in account.company_ids):
                    raise ValidationError(_("Für jede aktivierte Buchungsrichtung ist ein aktives Sachkonto der Gesellschaft erforderlich."))

    def _load_pos_data_domain(self, data, config):
        cash_method = config.payment_method_ids.filtered("is_cash_count")[:1]
        cash_journal = cash_method.journal_id
        return [
            ("active", "=", True),
            ("company_id", "=", config.company_id.id),
            ("journal_ids", "in", [cash_journal.id] if cash_journal else []),
            "|", ("is_income_reason", "=", True), ("is_expense_reason", "=", True),
        ]

    def _load_pos_data_fields(self, config):
        return ["id", "name", "is_income_reason", "is_expense_reason"]
