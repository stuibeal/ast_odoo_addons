import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { _t } from "@web/core/l10n/translation";

import { FleuropCardPopup } from
    "../components/popups/fleurop_card_popup/fleurop_card_popup";


patch(PosStore.prototype, {

    async _setupGiftCardOptions(program, options) {
        if (!program.is_fleurop) {
            return super._setupGiftCardOptions(...arguments);
        }

        if (!this.config.fleurop_enabled) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop-Gutschein"),
                body: _t(
                    "Fleurop ist an dieser Kasse nicht aktiviert."
                ),
            });
            return false;
        }

        const payload = await makeAwaitable(
            this.dialog,
            FleuropCardPopup,
            {
                title: _t("Fleurop-Gutschein verkaufen"),
            }
        );

        if (!payload) {
            return false;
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

            const order = this.getOrder();

            const alreadyAdded = order.getOrderlines().some(
                (line) => line._gift_barcode === payload.cardId
            );

            if (alreadyAdded) {
                throw new Error(
                    "Dieser Gutschein befindet sich "
                    + "bereits im Warenkorb."
                );
            }

            const result = await this.data.call(
                "pos.config",
                "fleurop_prepare_sale",
                [
                    [this.config.id],
                    program.id,
                    payload.cardId,
                    payload.cardType,
                    payload.ean,
                ]
            );

            const status = result.status;

            if (
                status.bookingAction !== payload.bookingAction
                || status.valueCent !== payload.valueCent
            ) {
                throw new Error(
                    "Der Gutscheinstatus hat sich geändert. "
                    + "Bitte den Gutschein erneut einlesen."
                );
            }

            const cardData = result.data["loyalty.card"][0];

            await this.data.read(
                "loyalty.card",
                [cardData.id]
            );

            const card = this.models["loyalty.card"].get(
                cardData.id
            );

            if (!card) {
                throw new Error(
                    "Die Fleurop-Karte konnte nicht "
                    + "in die Kasse geladen werden."
                );
            }

            const configured = await super._setupGiftCardOptions(
                program,
                options
            );

            if (!configured) {
                return false;
            }

            options.price_unit = payload.amountCent / 100;
            options.giftBarcode = payload.cardId;
            options.giftCardId = card;

            options.fleuropBooking = {
                cardId: status.cardId,
                cardType: status.cardType,
                ean: status.ean,
                bookingAction: status.bookingAction,
                amountCent: payload.amountCent,
            };

            return true;
            
        } catch (error) {
            this.dialog.add(AlertDialog, {
                title: _t("Fleurop-Gutschein"),
                body: error.data?.message
                    || error.message
                    || _t("Fehler bei der Gutscheinvorbereitung."),
            });

            return false;
        }
    },

});