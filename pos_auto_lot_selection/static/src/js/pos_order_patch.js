/** @odoo-module */

import { PosStore } from "@point_of_sale/app/store/pos_store";
import { patch } from "@web/core/utils/patch";

patch(PosStore.prototype, {
    async editLots(product, packLotLinesToEdit) {
        console.log("🚀 editLots intercepted for product:", product.display_name);

        try {
            const lines = packLotLinesToEdit || [];

            // Extract serials already assigned in the UI
            const existingLots = lines.filter(line => line.text).map(line => line.text);

            // Count how many blank inputs Odoo just generated
            const emptyLinesCount = lines.filter(line => !line.text).length;

            // If it's a completely new product, we need 1. If it's an increment, we need enough to fill the blanks.
            const neededQty = emptyLinesCount > 0 ? emptyLinesCount : 1;

            // Trigger bypass ONLY if it's a new product OR there are blank lines to fill
            if (lines.length === 0 || emptyLinesCount > 0) {
                const configId = this.config.id;

                // Fetch the exact number of required lots from backend (returns an array)
                const assignedLots = await this.env.services.orm.call(
                    'pos.session',
                    'get_fefo_lot_for_pos',
                    [product.id, configId, existingLots, neededQty]
                );

                if (assignedLots && assignedLots.length > 0) {
                    console.log("🚀 Bypassing popup entirely with new lots:", assignedLots);

                    // 1. Preserve the existing serials (like SN 1) so they aren't deleted
                    const modifiedPackLotLines = Object.fromEntries(
                        lines.filter(item => item.id && item.text).map(item => [item.id, item.text])
                    );

                    // 2. Map the fresh serials fetched from Python
                    const newPackLotLines = assignedLots.map(lotName => ({ lot_name: lotName }));

                    // Return the merged payload. Odoo will instantly apply it and skip the UI popup.
                    return { modifiedPackLotLines, newPackLotLines };
                }
            }
        } catch (error) {
            console.error("🚀 Auto Lot Assignment Error: ", error);
        }

        // If no stock is left, or the user manually clicked the "Lot" button to inspect it, open the popup normally.
        return super.editLots(product, packLotLinesToEdit);
    }
});