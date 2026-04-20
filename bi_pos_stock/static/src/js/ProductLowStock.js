/** @odoo-module **/
import { Component } from "@odoo/owl";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";

export class ProductLowStock extends Component {
    static template = "bi_pos_stock.ProductLowStock";
    static props = {};
    setup() {
        this.pos = usePos();
        this.orm = useService("orm");
    }
    async show_products() {
        const low_stock = this.pos.config.low_stock;
        const data = await this.orm.call("product.product", "get_low_stock_products", [low_stock]);
        this.pos.low_stock_products = [];
        for (const id of data) {
            const product = this.pos.models['product.product'] ? this.pos.models['product.product'].get(id) : null;
            if (product) {
                this.pos.low_stock_products.push(product);
            }
        }
        this.pos.showScreen("LowStockProducts");
    }
}