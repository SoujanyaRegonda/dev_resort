/** @odoo-module **/
/**
 * Migration Notes (Odoo 16 → Odoo 18) — OrderSummary.js
 *
 * BREAKING CHANGES ADDRESSED:
 * 1. Removed legacy `odoo.define(...)` wrapper → ES module syntax with `/** @odoo-module **\/`
 * 2. `require('point_of_sale.OrderSummary')` →
 *    `import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary"`
 * 3. `require('point_of_sale.Registries')` + `Registries.Component.add(OrderSummary)` →
 *    `import { patch } from "@web/core/utils/patch"` + `patch(OrderSummary.prototype, {...})`
 * 4. `require('web.utils')` / `float_is_zero` removed (was unused in the actual methods)
 * 5. `this.props.order.orderlines` →
 *    `this.pos.get_order().get_orderlines()` (Odoo 18 POS service API)
 * 6. `this.props.order.pos.config['discount_product_id'][0]` →
 *    safe accessor via `this.pos.config.discount_product_id` with Array.isArray guard
 * 7. `this.env.pos.format_currency(amount)` →
 *    `this.pos.format_currency(amount)` (env.pos deprecated in Odoo 18)
 * 8. `this.props.order.orderlines[i].price` → `line.price_unit`
 * 9. `this.props.order.orderlines[i].quantity` → `line.qty`
 * 10. Class-based `extends PosComponent` pattern replaced with prototype patch
 *
 * PRESERVED FUNCTIONALITY:
 * - getSubTotalPrice(): sums price×qty for all lines except the discount product
 * - getMrpPrice(): sums get_price_with_tax_before_discount() for all lines
 * - Both methods return formatted currency strings for display in the OrderSummary component
 * - Template still calls getSubTotalPrice() and getMrpPrice() (see OrderSummary.xml)
 */

import { patch } from "@web/core/utils/patch";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";

patch(OrderSummary.prototype, {

    /**
     * Returns the formatted subtotal price for the current order,
     * excluding any order line whose product matches pos.config.discount_product_id.
     *
     * Displayed in the POS Order Summary panel as "SubTotal: <value>".
     *
     * @returns {string} formatted currency string (e.g. "₹1,234.00")
     */
    getSubTotalPrice() {
        const order = this.pos.get_order();
        if (!order) {
            return this.pos.format_currency(0);
        }

        let subtotal = 0.0;

        // Safely resolve the discount product ID.
        // Odoo 18 stores Many2one as plain int; Odoo 16/17 used [id, name] tuples.
        const configDiscountProduct = this.pos.config.discount_product_id;
        const discountProductId = Array.isArray(configDiscountProduct)
            ? configDiscountProduct[0]
            : configDiscountProduct;

        for (const line of order.get_orderlines()) {
            // Exclude the special discount product from subtotal calculation
            if (line.product.id !== discountProductId) {
                // Odoo 18: price_unit (price after pricelist) × qty
                subtotal += line.price_unit * line.qty;
            }
        }

        console.log("llllllllllllllllll", subtotal); // TODO: remove debug log before production
        return this.pos.format_currency(subtotal);
    },

    /**
     * Returns the formatted total MRP (Maximum Retail Price) for the current order.
     * MRP = price with tax before any discount, summed across all order lines.
     *
     * Displayed in the POS Order Summary panel as "TOTAL MRP: <value>".
     *
     * @returns {string} formatted currency string (e.g. "₹1,234.00")
     */
    getMrpPrice() {
        const order = this.pos.get_order();
        if (!order) {
            return this.pos.format_currency(0);
        }

        let mrp_prices = 0.0;
        for (const line of order.get_orderlines()) {
            mrp_prices += line.get_price_with_tax_before_discount();
        }

        console.log("MMMMMMMMRRRRRPPPPPPPPP", mrp_prices); // TODO: remove debug log before production
        return this.pos.format_currency(mrp_prices);
    },
});
