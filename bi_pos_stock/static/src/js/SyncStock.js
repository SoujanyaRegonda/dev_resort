/** @odoo-module **/
import { Component } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class SyncStock extends Component {
    static template = "bi_pos_stock.SyncStock";
    static props = {};
    setup() {
        // Using the service directly is safer in Odoo 18 Navbar components
        this.pos = useService("pos");
    }
    pos_stock_sync() {
        if (this.pos) {
            this.pos.is_sync = true;
        }
    }
}