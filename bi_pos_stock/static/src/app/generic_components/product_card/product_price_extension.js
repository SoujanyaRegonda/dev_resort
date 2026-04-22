/** @odoo-module */
import { ProductCard } from "@point_of_sale/app/generic_components/product_card/product_card";
import { patch } from "@web/core/utils/patch";

patch(ProductCard.prototype, {
    get productPrice() {
        if (!this.env.services?.pos) {
            return this.env.utils.formatCurrency(0);
        }

        const pos = this.env.services.pos;
        const product = this.props.product;

        if (!product) {
            return this.env.utils.formatCurrency(0);
        }

        let price = 0;

        try {
            // Native Odoo 18 method: Handles tax inclusion automatically based on POS config
            if (typeof pos.getProductPrice === 'function') {
                price = pos.getProductPrice(product, false);
            } else {
                // Fallback for custom pricelists if native method fails
                let pricelist = null;
                const currentOrder = pos.get_order?.();

                if (currentOrder?.pricelist_id) {
                    pricelist = currentOrder.pricelist_id;
                } else if (pos.config?.pricelist_id) {
                    pricelist = pos.config.pricelist_id;
                } else if (typeof pos.getDefaultPricelist === 'function') {
                    pricelist = pos.getDefaultPricelist();
                }

                price = pricelist && typeof product.get_price === 'function'
                    ? product.get_price(pricelist, 1)
                    : product.lst_price || 0;
            }
        } catch (error) {
            console.warn('Error calculating product price:', error);
            price = product.lst_price || 0;
        }

        try {
            return this.env.utils.formatCurrency(price);
        } catch (error) {
            console.warn('Error formatting currency:', error);
            return price.toFixed(2);
        }
    }
});