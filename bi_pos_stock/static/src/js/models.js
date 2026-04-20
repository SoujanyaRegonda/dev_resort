/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/store/pos_store";

patch(PosStore.prototype, {
    async setup(...args) {
        await super.setup(...args);
        this.custom_stock_locations = [];
        this.is_sync = true;
        this.low_stock_products = [];
    },

    async _processData(loadedData) {
        await super._processData(loadedData);
        this.custom_stock_locations = loadedData["stock.location"] || [];
    },
});