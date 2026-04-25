/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

function updateCropId(productId, greenhouse) {
    console.log("XXXXXXXXXXXXXXXXXXX", greenhouse);
    if (!productId || isNaN(parseInt(productId))) {
        console.error('Invalid productId ID:', productId);
        return;
    }
    rpc('/fetch_crop_ids', {
        'product_id': productId,
        'greenhouse': greenhouse,
    }).then(function (response) {
        console.log("OOOOOOOOOOOOOOcrop", response);
        if (response) {
            $('#crop_id').empty();
            $('#harvest_bed').val("");
            response.forEach(function (option) {
                $('#crop_id').append($('<option>', {
                    value: option.value,
                    text: option.text
                }));
                if (option.bed_names) {
                    $('#harvest_bed').val(option.bed_names);
                }
            });
        }
    });
}

function updateBedIds(givenCropId) {
    console.log(givenCropId);
    if (!givenCropId || isNaN(parseInt(givenCropId))) {
        console.error('Invalid givenCropId ID:', givenCropId);
        return;
    }

    rpc('/fetch_harvest_bed_ids', {
        'given_crop_id': givenCropId,
    }).then(function (response) {
        console.log("OOOOOOOOOOOOOOOharvest", response);
        if (response) {
            var bedIds = response.join(',');
            $('#harvest_bed').val(bedIds);
        }
    });
}

publicWidget.registry.AddHarvestWidget = publicWidget.Widget.extend({
    selector: 'body',

    start() {
        this._super(...arguments);

        $('#add-harvest').on('click', function () {
            var greenhouse = $(this).data('greenhousename');
            var zoneId = $(this).data('zonename');
            window.location.href = '/' + greenhouse + '/' + zoneId + '/adding-daily-harvest';
        });

        $('#product_id').on('change', function () {
            var selectedProductId = $(this).val();
            var greenhouse = $(this).data('greenhouse');
            updateCropId(selectedProductId, greenhouse);
        });

        return Promise.resolve();
    },
});

export default publicWidget.registry.AddHarvestWidget;