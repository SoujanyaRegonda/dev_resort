/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import "@website_sale/js/website_sale"; // Ensure standard shop widget is loaded before patching

publicWidget.registry.WebsiteSale.include({
    // Only declare your custom events here.
    // Odoo will automatically and safely merge these with its core events without breaking them.
    events: Object.assign({}, publicWidget.registry.WebsiteSale.prototype.events || {}, {
        'click .cart_update': '_onchangepricetarget',
        'click .js_delete_product': '_onchangepricetarget',
        'change input.js_quantity': '_onchangepricetarget',
    }),

    _onchangepricetarget: function () {
        // Increased timeout to 1500ms. This gives the Odoo database enough time
        // to finish saving the new quantity before we check the total.
        setTimeout(() => {
            // Retrieve and parse the values of price and amount_total
            var price = $('.company_price').val();
            var prices = parseFloat(price);
            var amount_total = $('.amount_total').val();
            var amount_totals = parseFloat(amount_total);

            // Read the bypass flag from the DOM
            var bypassValidation = $('.bypass_min_validation').val() === 'true';

            // Allow checkout if bypass is true OR the minimum amount is met
            if (bypassValidation || amount_totals >= prices) {
                $(".d-xl-inline-block").attr('style', 'display:none');
                $(".warning-grater-value").hide();
            } else {
                $(".d-xl-inline-block").attr('style', 'display:none !important');
                $(".warning-grater-value").show();
            }

            // DO NOT put location.reload() here.
            // The DOM manipulation above instantly hides/shows the warning
            // without needing to forcefully refresh the page and crash the database.
        }, 1500);
    },
});