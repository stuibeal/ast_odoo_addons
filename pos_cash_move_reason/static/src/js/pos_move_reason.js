/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Base } from "@point_of_sale/app/models/related_models";

export class PosMoveReason extends Base {
    static pythonModel = "pos.move.reason";
}

registry.category("pos_available_models").add(PosMoveReason.pythonModel, PosMoveReason);
