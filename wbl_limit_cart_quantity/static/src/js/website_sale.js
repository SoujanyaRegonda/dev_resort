/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.WblLimitCartQuantity = publicWidget.Widget.extend({
    selector: '#wrapwrap', // Binds to the global wrapper to catch all cart/shop events

    events: {
        'change .js_quantity': '_onChangeQuantity',
        'click .wbl-close-modal': '_onClickCloseModal',
        'change input[name="add_qty"]': '_onChangeAddQty',
        'click .js_add_cart_json': '_onClickAddCartJson',
    },

    _onChangeQuantity: function (ev) {
        var $input = $(ev.currentTarget);
        var inputQty = $input.val();
        var minQty = $input.attr('data-min');
        var maxQty = $input.attr('data-max');
        $('#wbl-min-max-qty-limit-error').empty();
        
        if (minQty && parseInt(inputQty) < parseInt(minQty)) {
            $input.val(minQty);
            var message = 'The fewest you may purchase is ' + minQty + '.';
            $('#wbl-min-max-qty-limit-error').html(message);
            $('#wbl-min-max-order-qty-modal').modal('show');
            setTimeout(function() {
                $('#wbl-min-max-order-qty-modal').modal('hide');
            }, 3000);
        }
        if (maxQty && parseInt(inputQty) > parseInt(maxQty)) {
            $input.val(maxQty);
            var message= "The requested qty exceeds the maximum qty allowed in shopping cart";
            $('#wbl-min-max-qty-limit-error').html(message);
            $('#wbl-min-max-order-qty-modal').modal('show');
            setTimeout(function() {
                $('#wbl-min-max-order-qty-modal').modal('hide');
            }, 3000);
        }
    },

    _onClickCloseModal: function () {
        $('#wbl-min-max-order-qty-modal').modal('hide');
    },

    _onChangeAddQty: function (ev) {
        var $input = $(ev.currentTarget);
        var inputQty = $input.val();
        var minQty = $("input[name='add_qty']").attr('data-min');
        var maxQty = $("input[name='add_qty']").attr('data-max');
        $('#wbl-min-max-qty-limit-error').empty();
        
        if (minQty && parseInt(inputQty) < parseInt(minQty)) {
            $input.val(minQty);
            var message = 'The fewest you may purchase is ' + minQty + '.';
            $('#wbl-min-max-qty-limit-error').html(message);
            $('#wbl-min-max-order-qty-modal').modal('show');
            setTimeout(function() {
                $('#wbl-min-max-order-qty-modal').modal('hide');
            }, 3000);
        }
        if (maxQty && parseInt(inputQty) > parseInt(maxQty)) {
            $input.val(maxQty);
            var message= "The requested qty exceeds the maximum qty allowed in shopping cart";
            $('#wbl-min-max-qty-limit-error').html(message);
            $('#wbl-min-max-order-qty-modal').modal('show');
            setTimeout(function() {
                $('#wbl-min-max-order-qty-modal').modal('hide');
            }, 3000);
        }
    },

    _onClickAddCartJson: function (ev) {
        var link = $(ev.currentTarget);
        var input = link.parent().find('input[name="add_qty"]');
        var inputQty = input.val();
        var btnTitle = ev.currentTarget.title;
        var minQty = $("input[name='add_qty']").attr('data-min');
        var maxQty = $("input[name='add_qty']").attr('data-max');
        $('#wbl-min-max-qty-limit-error').empty();
        
        if (btnTitle == 'Remove one') {
            if (minQty && parseInt(inputQty) == parseInt(minQty)) {
                var message = 'The fewest you may purchase is ' + minQty + '.';
                $('#wbl-min-max-qty-limit-error').html(message);
                $('#wbl-min-max-order-qty-modal').modal('show');
                setTimeout(function() {
                    $('#wbl-min-max-order-qty-modal').modal('hide');
                }, 3000);
            }
        } else if (btnTitle == 'Add one') {
            if (maxQty && parseInt(inputQty) == parseInt(maxQty)) {
                var message= "The requested qty exceeds the maximum qty allowed in shopping cart";
                $('#wbl-min-max-qty-limit-error').html(message);
                $('#wbl-min-max-order-qty-modal').modal('show');
                setTimeout(function() {
                    $('#wbl-min-max-order-qty-modal').modal('hide');
                }, 3000);
            }
        }
    }
});

export default publicWidget.registry.WblLimitCartQuantity;