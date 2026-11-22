/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";

patch(PosStore.prototype, {
    async setup() {
        await super.setup(...arguments);

        const width = Number(this.config?.ast_receipt_effective_px);

        console.info(
            "[AST Receipt Width] POS config:",
            width
        );

        if (Number.isFinite(width) && width >= 128 && width <= 2048) {
            document.documentElement.style.setProperty(
                "--ast-pos-receipt-width",
                `${width}px`
            );

            console.info(
                "[AST Receipt Width] Rasterbreite gesetzt:",
                `${width}px`
            );
        } else {
            console.warn(
                "[AST Receipt Width] Ungültige Rasterbreite:",
                width
            );
        }
    },
});