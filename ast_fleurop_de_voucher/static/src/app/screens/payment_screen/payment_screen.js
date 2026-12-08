import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { FleuropCardPopup } from "@ast_fleurop_de_voucher/app/components/popups/fleurop_card_popup/fleurop_card_popup";

patch(PaymentScreen.prototype, {

        paymentMethodImage(id) {
        if (this.paymentMethod.payment_method_type === "fleurop") {
            return "/ast_fleurop_de_voucher/static/src/img/fleurop.png";
        }

        return super.paymentMethodImage(...arguments);
    },
    
    async addNewPaymentLine(paymentMethod) {
        if (paymentMethod.payment_method_type !== "fleurop") {
            return super.addNewPaymentLine(...arguments);
        }

        const order = this.currentOrder;

        if (!this.pos.config.fleurop_enabled) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop"),
                body: _t("Fleurop ist an dieser Kasse nicht aktiviert."),
            });
            return false;
        }

        const dueAmountCent = Math.round(
            order.remainingDue * 100
        );

        if (dueAmountCent <= 0) {
            return false;
        }

        const payload = await makeAwaitable(
            this.dialog,
            FleuropCardPopup,
            {
                title: _t("Fleurop-Gutschein einlösen"),
                mode: "redeem",
                dueAmountCent,
            }
        );

        if (!payload) {
            return false;
        }

        if (order.payment_ids.some(
            (line) => line.fleurop_card_id === payload.cardId
        )) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop"),
                body: _t("Dieser Gutschein wurde bereits erfasst."),
            });
            return false;
        }

        let remainderLine = null;

        if (payload.remainderCent > 0) {
            const product =
                this.pos.config.fleurop_remainder_product_id;

            if (!product) {
                this.dialog.add(AlertDialog, {
                    title: _t("Fleurop"),
                    body: _t("Es ist kein Restwert-Artikel hinterlegt."),
                });
                return false;
            }

            remainderLine = await this.pos.addLineToOrder(
                {
                    product_tmpl_id: product.product_tmpl_id,
                    product_id: product,
                    price_unit: payload.remainderCent / 100,
                    qty: 1,
                },
                order,
                { merge: false }
            );

            if (!remainderLine) {
                return false;
            }
        }

        const result = order.addPaymentline(paymentMethod);

        if (!result.status) {
            if (remainderLine) {
                remainderLine.delete({ backend: true });
            }

            this.dialog.add(AlertDialog, {
                title: _t("Fleurop"),
                body: result.data,
            });
            return false;
        }

        const paymentLine = result.data;

        paymentLine.update({
            fleurop_card_id: payload.cardId,
            fleurop_card_type: payload.cardType,
            fleurop_ean: payload.ean || false,
            fleurop_booking_action: payload.bookingAction,
            fleurop_amount_cent: payload.amountCent,
        });

        paymentLine.setAmount(payload.amountCent / 100);

        this.numberBuffer.reset();

        return true;
    },

});