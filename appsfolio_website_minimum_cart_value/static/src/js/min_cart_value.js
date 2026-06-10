/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import "@website_sale/js/website_sale"; // Ensure standard shop widget is loaded before patching

publicWidget.registry.WebsiteSale.include({
    // Safely append to the existing WebsiteSale events.
    // By merging with the prototype, core Odoo 18 legacy bindings are naturally preserved.
    // We only declare the custom events here to avoid duplicate binding conflicts.
    events: Object.assign({}, publicWidget.registry.WebsiteSale.prototype.events, {
        'change form .js_product:first input[name="add_qty"]': '_onChangeAddQuantity',
        'mouseup .js_publish': '_onMouseupPublish',
        'touchend .js_publish': '_onMouseupPublish',
        'change .oe_cart input.js_quantity[data-product-id]': '_onChangeCartQuantity',
        'click .oe_cart a.js_add_suggested_products': '_onClickSuggestedProduct',
        'click a.js_add_cart_json': '_onClickAddCartJSON',
        'click .a-submit': '_onClickSubmit',
        'change form.js_attributes input, form.js_attributes select': '_onChangeAttribute',
        'mouseup form.js_add_cart_json label': '_onMouseupAddCartLabel',
        'touchend form.js_add_cart_json label': '_onMouseupAddCartLabel',
        'click .show_coupon': '_onClickShowCoupon',
        'submit .o_wsale_products_searchbar_form': '_onSubmitSaleSearch',
        'change select[name="country_id"]': '_onChangeCountry',
        'change #shipping_use_same': '_onChangeShippingUseSame',
        'click .toggle_summary': '_onToggleSummary',
        'click #add_to_cart, #buy_now, #products_grid .o_wsale_product_btn .a-submit': 'async _onClickAdd',
        'click input.js_product_change': 'onChangeVariant',
        'change .js_main_product [data-attribute_exclusions]': 'onChangeVariant',
        'change oe_optional_products_modal [data-attribute_exclusions]': 'onChangeVariant',

        // Custom Minimum Cart Value events
        'click .cart_update': '_onchangepricetarget',
        'click .js_delete_product': '_onchangepricetarget',
        'change input.js_quantity': '_onchangepricetarget',
    }),

    _onchangepricetarget: function () {
        // Delay execution for 750 milliseconds using an arrow function to maintain 'this' scope
        // If we use standard function(), this.$ will throw an error in Odoo 18.
        setTimeout(() => {
            // Retrieve and parse the values of price and amount_total
            var price = this.$('.company_price').val();
            var prices = parseFloat(price);
            var amount_total = this.$('.amount_total').val();
            var amount_totals = parseFloat(amount_total);

            // Read the bypass flag from the DOM (injected via QWeb)
            var bypassValidation = this.$('.bypass_min_validation').val() === 'true';

            // Allow checkout if bypass is true OR the minimum amount is met
            if (bypassValidation || amount_totals >= prices) {
                $(".d-xl-inline-block").attr('style', 'display:none');
                $(".warning-grater-value").hide();
            } else {
                $(".d-xl-inline-block").attr('style', 'display:none !important');
                $(".warning-grater-value").show();
            }

            // Reload the page to trigger the QWeb template re-evaluation
            // for the button state and warning banner
            location.reload();
        }, 750);
    },
});