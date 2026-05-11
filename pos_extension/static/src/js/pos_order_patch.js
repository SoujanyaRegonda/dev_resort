/** @odoo-module */
import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch } from "@web/core/utils/patch";

patch(PosOrder.prototype, {
    serialize() {
        const data = super.serialize(...arguments);

        /* HIGH-LEVEL FIX:
           As seen in your logs, the note often arrives inside the lines array.
           This logic "lifts" it to the order level so the backend 'general_note'
           field is populated and correctly shown in the 'General Notes' tab.
        */
        if (!data.general_note || data.general_note === "") {
            // Check for top-level 'note' first
            if (data.note) {
                data.general_note = data.note;
            }
            // Scan lines if order-level note is missing (as seen in Order 34142/34143 logs)
            else if (data.lines && data.lines.length > 0) {
                for (let line of data.lines) {
                    if (line[2] && line[2].note) {
                        data.general_note = line[2].note;
                        break;
                    }
                }
            }
        }

        // Clean up 'note' to prevent conflicts with standard Odoo dictionary processing
        delete data.note;

        // Standard Odoo 18 preparation change check
        if (data.last_order_preparation_change && typeof data.last_order_preparation_change === "object") {
            data.last_order_preparation_change = JSON.stringify(data.last_order_preparation_change);
        }

        return data;
    }
});