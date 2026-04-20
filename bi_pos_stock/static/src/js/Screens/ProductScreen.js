/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

patch(ProductScreen.prototype, {
    setup() {
        super.setup();
        this.pos = useService("pos");
        this.dialog = useService("dialog");

        // -------------------------------------------------------------------------
        // CRITICAL FIX: GLOBAL CURRENCY FORMATTER SHIELD
        // Odoo 18 formatCurrency crashes if passed 'false' or 'null' (leftovers from v16).
        // This globally forces bad database values to 0 so the Receipt NEVER crashes.
        // -------------------------------------------------------------------------
        if (this.env?.utils?.formatCurrency && !this.env.utils.formatCurrency.isPatched) {
            const origFormat = this.env.utils.formatCurrency.bind(this.env.utils);
            this.env.utils.formatCurrency = (value, hasSymbol) => {
                if (value === false || value === null || value === undefined || Number.isNaN(value)) {
                    value = 0;
                } else if (typeof value === 'string') {
                    value = parseFloat(value) || 0;
                }
                return origFormat(value, hasSymbol);
            };
            this.env.utils.formatCurrency.isPatched = true;
        }
    },

    async _clickProduct(event) {
        const product = event.detail;
        const pos_config = this.pos.config;
        const allow_order = pos_config.pos_allow_order;
        const deny_order = parseFloat(pos_config.pos_deny_order) || 0;
        let call_super = true;

        if (pos_config.pos_display_stock && product.type === "product") {
            const stock_val = pos_config.pos_stock_type === "onhand" ? product.bi_on_hand : product.bi_available;
            if (!allow_order && stock_val <= 0) {
                call_super = false;
            } else if (allow_order && stock_val <= deny_order) {
                call_super = false;
            }

            if (!call_super) {
                this.dialog.add(AlertDialog, {
                    title: _t("Deny Order"),
                    body: _t("Deny Order (%s) is Out of Stock.", product.display_name),
                });
            }
        }
        if (call_super) {
            return super._clickProduct(event);
        }
    },

    async _onClickPay() {
        const order = this.pos.get_order();
        const lines = order ? order.get_orderlines() : [];
        const pos_config = this.pos.config;
        const allow_order = pos_config.pos_allow_order;
        const deny_order = parseFloat(pos_config.pos_deny_order) || 0;
        let call_super = true;

        if (pos_config.pos_display_stock) {
            for (const line of lines) {
                const prd = line.product;
                if (prd.type !== "product") continue;
                const stock = pos_config.pos_stock_type === "onhand" ? prd.bi_on_hand : prd.bi_available;

                if ((!allow_order && stock < line.quantity) || (allow_order && (stock - line.quantity) < deny_order)) {
                    call_super = false;
                    this.dialog.add(AlertDialog, {
                        title: _t("Deny Order"),
                        body: _t("Deny Order (%s) is Out of Stock.", prd.display_name),
                    });
                    break;
                }
            }
        }
        if (call_super) {
            return super._onClickPay();
        }
    },
});