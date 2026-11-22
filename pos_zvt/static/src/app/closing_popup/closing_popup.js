/** @odoo-module **/

import { ClosePosPopup } from "@point_of_sale/app/components/popups/closing_popup/closing_popup";
import { patch } from "@web/core/utils/patch";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

patch(ClosePosPopup.prototype, {
    isZvtPaymentMethod(paymentMethodId) {
        return this.pos.config.payment_method_ids.some(
            (method) =>
                method.id === paymentMethodId &&
                method.use_payment_terminal === "zvt"
        );
    },

    showZvtMessage(title, message) {
        this.dialog.add(AlertDialog, {
            title,
            body: message,
        });
    },

    async runZvtClosing() {
        // Schutz gegen versehentlichen Doppelklick.
        if (this._zvtClosingBusy) {
            return;
        }

        this._zvtClosingBusy = true;

        try {
            const sessionId = this.pos.session.id;
            const call = (method) =>
                this.pos.data.call("pos.session", method, [sessionId]);

            const status = await call("zvt_get_closing_status");

            if (status.state === "done") {
                this.showZvtMessage(
                    "ZVT-Tagesabschluss",
                    "Der Terminalabschluss wurde bereits erfolgreich durchgeführt."
                );
                return;
            }

            if (status.state !== "not_started") {
                this.showZvtMessage(
                    "ZVT-Tagesabschluss",
                    `Der Terminalabschluss kann nicht erneut gestartet werden.\n\n` +
                    `Status: ${status.state}\n` +
                    `${status.error || ""}\n\n` +
                    "Bitte das Kartenterminal prüfen."
                );
                return;
            }

            await call("zvt_prepare_closing");
            await call("zvt_begin_execution");

            const result = await call("zvt_execute_closing");

            if (result.success) {
                this.showZvtMessage(
                    "ZVT-Tagesabschluss erfolgreich",
                    "Der Terminalabschluss wurde durchgeführt und der Z-Bon in Odoo gespeichert."
                );
            } else {
                this.showZvtMessage(
                    "ZVT-Tagesabschluss",
                    result.error || "Der Terminalabschluss konnte nicht bestätigt werden."
                );
            }
        } catch (error) {
            this.showZvtMessage(
                "ZVT-Tagesabschluss",
                "Der Vorgang konnte nicht eindeutig abgeschlossen werden.\n\n" +
                "Bitte den Status in Odoo und am Kartenterminal prüfen. " +
                "Es wird kein automatischer Wiederholungsversuch gestartet.\n\n" +
                "Der normale Odoo-Kassenabschluss bleibt möglich."
            );
        } finally {
            this._zvtClosingBusy = false;
        }
    },
});
