/** @odoo-module **/
// ─────────────────────────────────────────────────────────────────────────────
//  pos_fixed_discount · OrderPatch.js
//
//  Extends the native PosOrder model (Odoo 18) to carry a fixed-discount
//  amount and to expose an apply_fixed_discount() method that calculates an
//  equivalent global percentage and distributes it across all order lines
//  via the existing set_discount() mechanism.
//
//  KEY MIGRATION NOTES (Odoo 16 → 18)
//  ────────────────────────────────────
//  • odoo.define()   → removed.  Use standard ES6 `import / export`.
//  • Registries.Model.extend()  → removed.  Use patch() from @web/core/utils/patch.
//  • The Order class is now PosOrder in @point_of_sale/app/models/pos_order.
//  • Odoo 18 models use setup() (called by the reactive system) instead of
//    a raw JS constructor.  Always call super.setup(...arguments) first.
// ─────────────────────────────────────────────────────────────────────────────

import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch }    from "@web/core/utils/patch";

patch(PosOrder.prototype, {

    // ── Lifecycle ─────────────────────────────────────────────────────────────

    /**
     * Odoo 18 reactive models call setup() instead of a constructor.
     * We initialise fixed_discount_amount here so it always exists on the
     * instance before any getter or setter is called.
     */
    setup() {
        super.setup(...arguments);
        this.fixed_discount_amount = this.fixed_discount_amount ?? 0;
    },

    // ── Public API ────────────────────────────────────────────────────────────

    /**
     * Returns the currently stored fixed-discount amount (in currency units).
     * @returns {number}
     */
    get_fixed_discount_amount() {
        return this.fixed_discount_amount || 0;
    },

    /**
     * Applies a fixed currency-amount discount to the whole order by:
     *   1. Resetting every line's discount to 0 (prevents compounding).
     *   2. Computing a global percentage: pct = (amount / total_with_tax) × 100.
     *   3. Rounding the percentage to exactly 2 decimal places – this is
     *      CRITICAL: Odoo's numeric(5,2) column in pos_order_line will
     *      raise a DataError if we send more decimal places.
     *   4. Calling line.set_discount(pct) on every line so the backend
     *      validation path (native to Odoo) handles the rest.
     *
     * @param {number} amount  Fixed discount in the current currency.
     */
    apply_fixed_discount(amount) {
        const orderlines = this.get_orderlines();

        // ── Step 1: always reset first to prevent discount compounding ──────
        for (const line of orderlines) {
            line.set_discount(0);
        }

        if (amount <= 0 || orderlines.length === 0) {
            this.fixed_discount_amount = 0;
            return;
        }

        // ── Step 2: base total AFTER the discount reset above ───────────────
        const base_total = this.get_total_with_tax();

        if (base_total <= 0) {
            this.fixed_discount_amount = 0;
            return;
        }

        if (amount >= base_total) {
            // Full discount edge-case: set exactly 100 % on every line.
            for (const line of orderlines) {
                line.set_discount(100);
            }
            this.fixed_discount_amount = base_total;
            return;
        }

        // ── Step 3: percentage, clamped + rounded to 2 dp ───────────────────
        const raw_pct     = (amount / base_total) * 100;          // e.g. 12.3456789
        const rounded_pct = parseFloat(raw_pct.toFixed(2));       // → 12.35

        // ── Step 4: distribute the same percentage to every line ─────────────
        for (const line of orderlines) {
            line.set_discount(rounded_pct);
        }

        this.fixed_discount_amount = amount;
    },

    // ── Serialisation ─────────────────────────────────────────────────────────

    /**
     * Persist fixed_discount_amount in the order JSON so it survives a
     * browser refresh or session reload.
     */
    export_as_JSON() {
        const json = super.export_as_JSON(...arguments);
        json.fixed_discount_amount = this.fixed_discount_amount || 0;
        return json;
    },

    /**
     * Re-hydrate fixed_discount_amount when loading a saved order.
     * We deliberately do NOT re-apply the discount here: the individual
     * line discounts are already stored and restored through their own
     * serialisation – re-applying would double the discount.
     */
    init_from_JSON(json) {
        super.init_from_JSON(...arguments);
        this.fixed_discount_amount = json.fixed_discount_amount || 0;
    },
});
