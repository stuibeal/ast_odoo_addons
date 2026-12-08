import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";

patch(OrderPaymentValidation.prototype, {

    async validateOrder(...args) {
        this.fleuropValidationFailed = false;

        const result = await super.validateOrder(...args);

        return this.fleuropValidationFailed ? false : result;
    },

    async shouldHideValidationBehindFeedbackScreen() {
        const order = this.order;

        const saleProductId =
            this.pos.config.fleurop_sale_product_id?.id;

        const hasFleuropData = (position) => (
            position.fleurop_booking_action
            || position.fleurop_card_id
            || position.fleurop_card_type
            || position.fleurop_ean
            || position.fleurop_amount_cent
        );

        const hasFleurop =
            order.lines.some(
                (line) => (
                    (saleProductId
                        && line.product_id?.id === saleProductId)
                    || hasFleuropData(line)
                )
            )
            || order.payment_ids.some(
                (payment) => (
                    payment.payment_method_id?.payment_method_type
                        === "fleurop"
                    || hasFleuropData(payment)
                )
            );

        if (!hasFleurop) {
            return super.shouldHideValidationBehindFeedbackScreen(
                ...arguments
            );
        }

        this.pos.env.services.ui.block();

        try {
            // Auftrag zunächst als Entwurf synchronisieren.
            const syncedOrders = await this.pos.syncAllOrders({
                orders: [order],
                force: true,
                throw: true,
            });

            const syncedOrder = syncedOrders?.find(
                (record) => record.uuid === order.uuid
            );

            if (!syncedOrder || syncedOrder.state !== "draft") {
                throw new Error(
                    _t("Der Fleurop-Auftrag konnte nicht als Entwurf gespeichert werden.")
                );
            }

            // Externe Fleurop-Buchung ausführen.
            const result = await this.pos.data.call(
                "pos.config",
                "fleurop_book_order",
                [
                    [this.pos.config.id],
                    syncedOrder.session_id.id,
                    syncedOrder.uuid,
                ]
            );

            if (!result?.success) {
                throw new Error(
                    _t("Die Fleurop-Buchung wurde nicht bestätigt.")
                );
            }

        } catch (error) {
            this.fleuropValidationFailed = true;

            this.pos.dialog.add(AlertDialog, {
                title: _t("Fleurop-Buchung"),
                body:
                    error.data?.message ||
                    error.message ||
                    _t("Die Fleurop-Buchung konnte nicht abgeschlossen werden."),
            });

            return false;

        } finally {
            this.pos.env.services.ui.unblock();
        }

        // Regulärer Odoo-Kassenabschluss inklusive Swissbit.
        return super.shouldHideValidationBehindFeedbackScreen(
            ...arguments
        );
    },
});