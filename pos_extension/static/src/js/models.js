/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";

// PATCH 1: The POS Order (Printing and Totals)
patch(PosOrder.prototype, {
    export_for_printing() {
        const result = super.export_for_printing(...arguments);
        result.sub_total = this.get_sub_total_price() || 0.0;
        result.mrp_price = this.get_mrp_price() || 0.0;

        // Failsafe: Ensure amount_total is always a strict number
        result.amount_total = result.amount_total || 0.0;
        return result;
    },

    get_sub_total_price(config = null) {
        let subtotal = 0.0;
        let resolvedConfig = config || this.pos?.config || this.store?.config;

        let discountProductId = null;
        if (resolvedConfig?.discount_product_id) {
            discountProductId = Array.isArray(resolvedConfig.discount_product_id)
                ? resolvedConfig.discount_product_id[0]
                : resolvedConfig.discount_product_id;
        }

        for (const line of this.get_orderlines()) {
            const prodId = line.product_id?.id || line.get_product?.()?.id;
            if (!discountProductId || prodId !== discountProductId) {
                subtotal += (line.price_unit || 0) * (line.qty || 0);
            }
        }
        return subtotal;
    },

    get_mrp_price() {
        let mrp_prices = 0.0;
        for (const line of this.get_orderlines()) {
            mrp_prices += (line.get_price_with_tax_before_discount() || 0);
        }
        return mrp_prices;
    }
});

// PATCH 2: The POS Order Line (Formatting data for the UI & Receipt)
patch(PosOrderline.prototype, {

    // NEW: Intercept receipt data to prevent base Odoo modules from crashing
    export_for_printing() {
        const result = super.export_for_printing(...arguments);

        // BUGFIX: Provide a strict number for the French certification module
        // so it stops crashing the receipt lifecycle.
        result.taxed_lst_unit_price = result.taxed_lst_unit_price || 0.0;

        // Safeguard standard price just in case another module converted it to a string
        if (typeof result.price !== 'number') {
            result.price = parseFloat(result.price) || 0.0;
        }
        return result;
    },

    getDisplayData() {
        const data = super.getDisplayData();
        const mrp = this.get_price_with_tax_before_discount() || 0;
        const prices = this.get_all_prices();

        // Calculate taxes in JS to avoid XML function crashes
        let totalTaxAmt = 0.0;
        const taxDetailsArray = (prices.taxesData || []).map(taxData => {
            const taxAmt = prices.taxDetails[taxData.tax.id]?.amount || 0;
            totalTaxAmt += taxAmt;
            return {
                id: taxData.tax.id,
                name: taxData.tax.name,
                amount_display: this.pos ? this.pos.format_currency(taxAmt) : taxAmt.toFixed(2)
            };
        });

        return {
            ...data,
            uuid: this.uuid, // Pass UUID for t-key
            mrp_price_display: this.pos ? this.pos.format_currency(mrp) : mrp.toFixed(2),
            custom_tax_details: taxDetailsArray,
            custom_total_tax_display: this.pos ? this.pos.format_currency(totalTaxAmt) : totalTaxAmt.toFixed(2),
            custom_raw_product_name: this.get_product()?.display_name || '',
        };
    }
});

// PATCH 3: Component Prop Validation (Bypass)
if (Orderline.props?.line?.shape) {
    Object.assign(Orderline.props.line.shape, {
        uuid: { type: String, optional: true },
        mrp_price_display: { type: String, optional: true },
        custom_tax_details: { type: Array, optional: true },
        custom_total_tax_display: { type: String, optional: true },
        custom_raw_product_name: { type: String, optional: true },
    });
}