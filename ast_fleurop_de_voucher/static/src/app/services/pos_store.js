import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { PosStore } from "@point_of_sale/app/services/pos_store";

import { FleuropCardPopup } from "@ast_fleurop_de_voucher/app/components/popups/fleurop_card_popup/fleurop_card_popup";

patch(PosStore.prototype, {

    async addLineToOrder(vals, order, opts = {}, configure = true) {
        const saleProduct = this.config.fleurop_sale_product_id;

        const templateId = typeof vals.product_tmpl_id === "number"
            ? vals.product_tmpl_id
            : vals.product_tmpl_id?.id;

        if (
            !saleProduct
            || templateId !== saleProduct.product_tmpl_id.id
        ) {
            return super.addLineToOrder(...arguments);
        }

        if (!this.config.fleurop_enabled) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop-Gutschein"),
                body: _t(
                    "Fleurop ist an dieser Kasse nicht aktiviert."
                ),
            });
            return;
        }

        const payload = await makeAwaitable(
            this.dialog,
            FleuropCardPopup,
            {
                title: _t("Fleurop-Gutschein verkaufen"),
            }
        );

        if (!payload) {
            return;
        }

        try {
            if (!["sell", "recharge_type"].includes(
                payload.bookingAction
            )) {
                throw new Error(
                    "Dieser Gutschein kann nicht verkauft "
                    + "oder aufgeladen werden."
                );
            }

            const alreadyAdded = order.getOrderlines().some(
                (line) => line.fleurop_card_id === payload.cardId
            );

            if (alreadyAdded) {
                throw new Error(
                    "Dieser Gutschein befindet sich "
                    + "bereits im Warenkorb."
                );
            }

            const status = await this.data.call(
                "pos.config",
                "fleurop_read_card",
                [
                    [this.config.id],
                    payload.cardId,
                    payload.cardType,
                    payload.ean || "",
                ]
            );

            if (
                status.bookingAction !== payload.bookingAction
                || status.valueCent !== payload.valueCent
            ) {
                throw new Error(
                    "Der Gutscheinstatus hat sich geändert. "
                    + "Bitte den Gutschein erneut einlesen."
                );
            }

            return await super.addLineToOrder(
                {
                    ...vals,
                    product_tmpl_id: saleProduct.product_tmpl_id,
                    product_id: saleProduct,
                    price_unit: payload.amountCent / 100,
                    qty: 1,

                    fleurop_card_id: status.cardId,
                    fleurop_card_type: status.cardType,
                    fleurop_ean: status.ean || false,
                    fleurop_booking_action: status.bookingAction,
                    fleurop_amount_cent: payload.amountCent,
                },
                order,
                {
                    ...opts,
                    merge: false,
                },
                false
            );

        } catch (error) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop-Gutschein"),
                body: error.data?.message
                    || error.message
                    || _t("Fehler bei der Gutscheinvorbereitung."),
            });

            return;
        }
    },

});