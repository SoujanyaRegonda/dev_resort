/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { OrderWidget } from "@point_of_sale/app/generic_components/order_widget/order_widget";
import { useService } from "@web/core/utils/hooks";

patch(OrderWidget.prototype, {
    setup() {
        super.setup();
        // Standardizes the POS access to prevent undefined crashes
        this.pos = useService("pos");
    },
    get orderlines() {
        const order = this.pos.get_order();
        return order ? order.get_orderlines() : [];
    },
    get product_total() {
        return this.orderlines.length;
    },
});