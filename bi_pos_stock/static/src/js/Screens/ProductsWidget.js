/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { onMounted, onWillUnmount } from "@odoo/owl";

patch(ProductScreen.prototype, {
    setup() {
        super.setup();
        this.pos = usePos();
        this.busService = useService("bus_service");
        this._busHandler = null;

        onMounted(() => {
            this._mounted();
        });
        onWillUnmount(() => {
            if (this._busHandler) {
                this.busService.removeEventListener("notification", this._busHandler);
            }
        });
    },

    _mounted() {
        this._applyColors();
        this._busHandler = ({ detail: notifications }) => {
            this._syncProdData(notifications);
        };
        this.busService.addEventListener("notification", this._busHandler);

        const order = this.pos.get_order();
        if (order) {
            const interval = setInterval(() => this._applyColors(), 1200);
            this.colorInterval = interval;
        }
    },

    _applyColors() {
        const config = this.pos.config;
        const bg = config.color_background;
        const fg = config.font_background;
        const apply = (selector, bgColor, fgColor) => {
            document.querySelectorAll(selector).forEach(el => {
                el.style.backgroundColor = bgColor;
                el.style.color = fgColor;
            });
        };
        if (config.pos_stock_type === "onhand" || config.pos_stock_type === "available") {
            if (config.stock_position === "top_left") {
                apply(".qty-left-label", bg || "#4caf50", fg || "#ffffff");
                apply(".qty-image-label", bg || "#4caf50", fg || "#ffffff");
            }
            if (config.stock_position === "top_right") {
                apply(".qty-tright-label", bg || "#4caf50", fg || "#ffffff");
            }
            if (config.stock_position === "bottom_right") {
                apply(".qty-bright-label", bg || "#4caf50", fg || "#ffffff");
            }
        }
    },

    _syncProdData(notifications) {
        for (let ntf of notifications) {
            ntf = JSON.parse(JSON.stringify(ntf));
            if (ntf && ntf.type === "product.product/sync_data") {
                const prod = ntf.payload.product[0];
                if(this.pos.models['product.product']) {
                    let existingProduct = this.pos.models['product.product'].get(prod.id);
                    if (existingProduct) {
                        Object.assign(existingProduct, prod);
                    }
                }
            }
        }
        this.pos.is_sync = true;
    },

    get productsToDisplay() {
        const prods = super.productsToDisplay ? super.productsToDisplay : this.pos.get_product_list();
        const location = this.pos.custom_stock_locations;
        const config = this.pos.config;

        this._applyColors();

        if (config.show_stock_location === "specific") {
            if (config.pos_stock_type === "onhand") {
                for (const prd of prods) {
                    prd.bi_on_hand = 0;
                    const loc_onhand = JSON.parse(prd.quant_text || "{}");
                    for (const [k, v] of Object.entries(loc_onhand)) {
                        if (location[0] && location[0].id === parseInt(k)) {
                            prd.bi_on_hand = v[0];
                        }
                    }
                }
                this.pos.is_sync = false;
            }
            if (config.pos_stock_type === "available") {
                for (const prd of prods) {
                    prd.bi_available = 0;
                    const loc_available = JSON.parse(prd.quant_text || "{}");
                    for (const [k, v] of Object.entries(loc_available)) {
                        if (location[0] && location[0].id === parseInt(k)) {
                            const total = v[0] || 0;
                            const inc = v[2] || 0;
                            prd.bi_available = total + inc;
                            prd.virtual_available = prd.bi_available;
                        }
                    }
                }
                this.pos.is_sync = false;
            }
        } else {
            for (const prd of prods) {
                prd.bi_on_hand = prd.qty_available;
                prd.bi_available = prd.virtual_available;
            }
        }
        return prods;
    },
});