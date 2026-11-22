/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { CashMovePopup } from "@point_of_sale/app/components/popups/cash_move_popup/cash_move_popup";

patch(CashMovePopup.prototype, {
    get bookingReason() {
        const selected = this.availableMoveReasons.find((r) => r.id === Number(this.state.moveReasonId));
        const note = this.state.reason.trim();
        return selected ? (note ? `${selected.name} - ${note}` : selected.name) : note;
    },
    get availableMoveReasons() {
        const reasons = this.pos.models["pos.move.reason"]?.getAll() || [];
        return reasons.filter((r) => this.state.type === "in" ? r.is_income_reason : r.is_expense_reason);
    },
    async confirm() {
        if (!this.isValidCashMove()) {
            return;
        }
        const originalPrint = this.printer.print;
        this.printer.print = (component, props, ...args) => originalPrint.call(this.printer, component, { ...props, reason: this.bookingReason }, ...args);
        try {
            return await super.confirm();
        } finally {
            this.printer.print = originalPrint;
        }
    },
    onClickButton(type) {
        super.onClickButton(type);
        this.state.moveReasonId = "";
    },
    isValidCashMove() {
        const selected = this.availableMoveReasons.find((r) => r.id === Number(this.state.moveReasonId));
        return this.env.utils.isValidFloat(this.state.amount) && Boolean(selected);
    },
    _prepareTryCashInOutPayload(type, amount, reason, partnerId, extras) {
        const payload = super._prepareTryCashInOutPayload(type, amount, reason, partnerId, extras);
        const selected = this.availableMoveReasons.find((r) => r.id === Number(this.state.moveReasonId));
        if (!selected) {
            throw new Error("Bitte einen gültigen Bargeldgrund auswählen.");
        }
        payload[3] = this.bookingReason;
        payload[5].move_reason_id = selected.id;
        return payload;
    },
});
