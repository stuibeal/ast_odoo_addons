/** @odoo-module **/

import { PosPayment } from "@point_of_sale/app/models/pos_payment";
import { patch } from "@web/core/utils/patch";
import { PaymentInterface } from "@point_of_sale/app/utils/payment/payment_interface";
import { register_payment_method } from "@point_of_sale/app/services/pos_store";
import { rpc } from "@web/core/network/rpc";

const CENTS_PER_UNIT = 100;

patch(PosPayment.prototype, {
    setup() {
        super.setup(...arguments);

        this.uiState = {
            ...(this.uiState ?? {}),
            zvtOriginalReceiptNumber: null,
            zvtOriginalTraceNumber: null,
            zvtOriginalTerminalId: null,
        };
    },

    getZvtStatusMessage() {
        return this.zvt_status_message || "";
    },

    setZvtStatusMessage(value) {
        this.zvt_status_message = value || "";
    },

    setZvtTransactionData(status) {
        this.zvt_terminal_id = status.terminal_id || false;
        this.zvt_trace_number = status.trace_number || false;
        this.zvt_receipt_number = status.receipt_number || false;
        this.zvt_card_name = status.card_name || false;
        this.zvt_merchant_receipt = status.merchant_receipt || null;
    },

    updateRefundPaymentLine(refundedPaymentLine) {
        super.updateRefundPaymentLine(refundedPaymentLine);

        this.uiState.zvtOriginalReceiptNumber =
            refundedPaymentLine?.zvt_receipt_number || null;

        this.uiState.zvtOriginalTraceNumber =
            refundedPaymentLine?.zvt_trace_number || null;

        this.uiState.zvtOriginalTerminalId =
            refundedPaymentLine?.zvt_terminal_id || null;

        console.log(
            "ZVT Refund Original:",
            this.uiState.zvtOriginalReceiptNumber,
            this.uiState.zvtOriginalTraceNumber,
            this.uiState.zvtOriginalTerminalId
        );
    },
});

export class PaymentZVT extends PaymentInterface {
    setup() {
        super.setup(...arguments);
        console.log("ZVT Payment Interface geladen");
    }

    async _runZvtOperation(
        paymentLine,
        operation,
        amountCents = null,
        receiptNumber = null
    ) {
        const startResult = await rpc(
            "/pos_zvt/payment/start",
            {
                payment_method_id: this.payment_method_id.id,
                operation: operation,
                amount_cents: amountCents,
                receipt_number: receiptNumber,
            }
        );

        console.log(
            "ZVT Start Antwort:",
            operation,
            startResult
        );

        if (
            startResult.success !== true ||
            !startResult.transaction_id
        ) {
            console.error(
                "ZVT: Vorgang konnte nicht gestartet werden",
                operation,
                startResult
            );

            return {
                success: false,
                uncertain: true,
            };
        }

        const transactionId = startResult.transaction_id;
        this.transactionId = transactionId;

        console.log(
            "ZVT Transaction ID:",
            transactionId
        );

        let lastStatusKey = null;

        while (true) {
            const status = await rpc(
                "/pos_zvt/payment/status",
                {
                    transaction_id: transactionId,
                }
            );

            const statusKey = [
                status.state,
                status.status_code,
                status.result_code,
                status.message,
            ].join("|");

            if (statusKey !== lastStatusKey) {
                console.log(
                    "ZVT Status:",
                    status.state,
                    status.status_code,
                    status.message
                );

                if (status.state === "running") {
                    if (status.status_code === 0x0A) {
                        paymentLine.setPaymentStatus(
                            "waitingCard"
                        );
                    } else {
                        paymentLine.setPaymentStatus(
                            "waiting"
                        );
                    }
                }

                paymentLine.setZvtStatusMessage(
                    status.message || ""
                );

                lastStatusKey = statusKey;
            }

            if (status.state === "done") {
                console.log(
                    "ZVT Endergebnis:",
                    operation,
                    status.success,
                    status.result_code
                );

                return {
                    ...status,
                    uncertain: false,
                };
            }

            if (status.state === "cancelled") {
                return {
                    ...status,
                    success: false,
                    uncertain: false,
                };
            }

            if (status.state === "unknown") {
                console.error(
                    "ZVT: Transaktion nicht gefunden",
                    status
                );

                return {
                    ...status,
                    success: false,
                    uncertain: true,
                };
            }

            await new Promise(
                (resolve) => setTimeout(resolve, 250)
            );
        }
    }

    async sendPaymentRequest(uuid) {
        console.log("ZVT sendPaymentRequest", uuid);

        const order = this.pos.getOrder();

        if (!order) {
            console.error(
                "ZVT: Keine Bestellung vorhanden"
            );
            return false;
        }

        const paymentLine = order.payment_ids.find(
            (line) =>
                line.uuid === uuid &&
                line.payment_method_id === this.payment_method_id
        );

        if (!paymentLine) {
            console.error(
                "ZVT: Zahlungszeile nicht gefunden"
            );
            return false;
        }

        const amountCents = Math.round(
            paymentLine.amount * CENTS_PER_UNIT
        );

        console.log(
            "ZVT Betrag:",
            amountCents,
            "Cent"
        );

        try {
            let result;

            // ---------------------------------------------
            // Normale Zahlung
            // ---------------------------------------------

            if (amountCents >= 0) {
                result = await this._runZvtOperation(
                    paymentLine,
                    "payment",
                    amountCents
                );
            }

            // ---------------------------------------------
            // Rückerstattung
            // ---------------------------------------------

            else {
                const refundAmountCents =
                    Math.abs(amountCents);

                const originalReceiptNumber =
                    paymentLine.uiState
                        ?.zvtOriginalReceiptNumber;

                // -----------------------------------------
                // Originalbeleg vorhanden:
                // zuerst Storno versuchen
                // -----------------------------------------

                if (originalReceiptNumber) {
                    console.log(
                        "ZVT Refund: Storno wird versucht, Originalbeleg:",
                        originalReceiptNumber
                    );

                    result = await this._runZvtOperation(
                        paymentLine,
                        "reversal",
                        null,
                        originalReceiptNumber
                    );

                    // -------------------------------------
                    // Storno erfolgreich
                    // -------------------------------------

                    if (result.success !== true) {

                        // ---------------------------------
                        // Nur eindeutig abgelehnter Storno
                        // darf zur Gutschrift führen.
                        //
                        // 0x15 = 21 Beleg bereits storniert
                        // 0xB5  Storno nicht möglich <---!
                        // ---------------------------------

                        if (
                            result.uncertain !== true &&
                            result.result_code === 0xB5
                        ) {
                            console.log(
                                "ZVT Storno nicht möglich; Gutschrift wird versucht"
                            );

                            result =
                                await this._runZvtOperation(
                                    paymentLine,
                                    "refund",
                                    refundAmountCents
                                );
                        } else {
                            console.error(
                                "ZVT Storno fehlgeschlagen; keine automatische Gutschrift",
                                result.result_code
                            );

                            return false;
                        }
                    }
                }

                // -----------------------------------------
                // Kein Original-ZVT-Beleg:
                // direkt Gutschrift
                // -----------------------------------------

                else {
                    console.log(
                        "ZVT Refund: Kein Originalbeleg, Gutschrift wird ausgeführt"
                    );

                    result = await this._runZvtOperation(
                        paymentLine,
                        "refund",
                        refundAmountCents
                    );
                }
            }

            // ---------------------------------------------
            // Endgültiges Ergebnis speichern
            // ---------------------------------------------

            if (result.success === true) {
                paymentLine.setZvtTransactionData(
                    result
                );

                if (result.customer_receipt) {
                    paymentLine.setReceiptInfo(
                        "\n" +
                        result.customer_receipt +
                        "\n"
                    );
                }

                return true;
            }

            return false;

        } catch (error) {
            console.error(
                "ZVT Backend Fehler:",
                error
            );

            return false;
        }
    }

    async sendPaymentCancel(order, uuid) {
        console.log(
            "ZVT sendPaymentCancel",
            uuid,
            this.transactionId
        );

        if (!this.transactionId) {
            console.error(
                "ZVT: Keine laufende Transaktion zum Abbrechen"
            );
            return false;
        }

        try {
            const result = await rpc(
                "/pos_zvt/payment/cancel",
                {
                    transaction_id: this.transactionId,
                }
            );

            console.log(
                "ZVT Cancel Antwort:",
                result
            );

            return result.success === true;

        } catch (error) {
            console.error(
                "ZVT Cancel Backend Fehler:",
                error
            );

            return false;
        }
    }


        //  storno später
}

register_payment_method("zvt", PaymentZVT);
