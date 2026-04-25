/** @odoo-module **/
import { Component }         from "@odoo/owl";
import { useService }        from "@web/core/utils/hooks";
import { _t }                from "@web/core/l10n/translation";
import { ControlButtons }    from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { NumberPopup }       from "@point_of_sale/app/utils/input_popups/number_popup";
import { makeAwaitable }     from "@point_of_sale/app/store/make_awaitable_dialog";

// 1. Add the static import here
import { AlertDialog }       from "@web/core/confirmation_dialog/confirmation_dialog";

export class FixedDiscountButton extends Component {
    static template = "pos_fixed_discount.FixedDiscountButton";
    static props = { '*': true };

    setup() {
        super.setup();
        this.pos = useService("pos");
        this.dialog = useService("dialog"); // Odoo 18 relies strictly on dialog
    }

    get currentOrder() {
        return this.pos.get_order();
    }

    get isOrderEmpty() {
        return !this.currentOrder || this.currentOrder.get_orderlines().length === 0;
    }

    async onClick() {
        if (this.isOrderEmpty) {
            // 2. Reference the statically imported AlertDialog
            this.dialog.add(
                AlertDialog,
                {
                    title: _t("No Items in Order"),
                    body:  _t("Please add items to the order before applying a discount."),
                }
            );
            return;
        }

        const currentDiscount = this.currentOrder.get_fixed_discount_amount() || 0;

        // makeAwaitable returns the payload directly, not an object with 'confirmed'
        const payload = await makeAwaitable(this.dialog, NumberPopup, {
            title: _t('Fixed Discount Amount'),
            startingValue: currentDiscount,
        });

        if (payload !== false && payload !== null && payload !== undefined) {
            const discountAmount = parseFloat(payload) || 0;
            this.currentOrder.apply_fixed_discount(discountAmount);
        }
    }
}

ControlButtons.components = {
    ...ControlButtons.components,
    FixedDiscountButton,
};