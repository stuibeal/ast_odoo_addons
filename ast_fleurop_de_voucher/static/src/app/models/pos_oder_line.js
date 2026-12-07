import { patch } from "@web/core/utils/patch";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";


patch(PosOrderline.prototype, {

    setOptions(options) {
        const result = super.setOptions(...arguments);

        if (
            options.eWalletGiftCardProgram?.is_fleurop
            && options.giftBarcode
        ) {
            this.gift_code = options.giftBarcode;
        }

        if (options.fleuropBooking) {
            const booking = options.fleuropBooking;

            this.update({
                fleurop_card_id: booking.cardId,
                fleurop_card_type: booking.cardType,
                fleurop_ean: booking.ean || false,
                fleurop_booking_action: booking.bookingAction,
                fleurop_amount_cent: booking.amountCent,
            });
        }

        return result;
    },

});