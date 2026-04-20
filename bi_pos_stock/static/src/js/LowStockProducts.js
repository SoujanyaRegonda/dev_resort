/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { LowStockLine } from "./LowStockLine";

export class LowStockProducts extends Component {
    static template = "bi_pos_stock.LowStockProducts";
    static components = { LowStockLine };
    static props = {};
    setup() {
        this.pos = usePos();
    }
    get low_products() {
        return this.pos.low_stock_products || [];
    }
    back() {
        this.pos.showScreen("ProductScreen");
    }
}
registry.category("pos_screens").add("LowStockProducts", LowStockProducts);