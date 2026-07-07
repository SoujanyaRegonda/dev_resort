$(document).ready(function() {
    // Instead of forcing a duplicate AJAX request that crashes the database,
    // we safely hook into Odoo's core event bus to know when the cart updates natively.

    if (typeof odoo !== 'undefined' && odoo.define) {
        odoo.define('deliver_slot.cart_update', function (require) {
            var core = require('web.core');

            // Listen for Odoo's core cart update event globally
            core.bus.on('cart_updated', this, function (data) {
                if (data && data.line_id && data.total_amount) {
                    // Update the custom total price element in your theme's cart view
                    var totalAmountElement = $('#total_amount_' + data.line_id);
                    if (totalAmountElement.length) {
                        totalAmountElement.text(data.total_amount);
                    }
                }
            });
        });
    }
});