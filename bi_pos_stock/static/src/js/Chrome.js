/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { Navbar } from "@point_of_sale/app/navbar/navbar";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { SyncStock } from "./SyncStock";
import { ProductLowStock } from "./ProductLowStock";

Navbar.components = {
    ...Navbar.components,
    SyncStock,
    ProductLowStock,
};

patch(Navbar.prototype, {
    setup() {
        super.setup();
        this.pos = usePos();
    },
    get is_stock_sync() {
        return this.pos?.config?.show_stock_location === "specific";
    },
});