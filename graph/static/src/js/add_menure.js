/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

function updateBedIds(cropId) {
    if (!cropId || isNaN(parseInt(cropId))) {
        console.error('Invalid crop ID:', cropId);
        return;
    }
    rpc('/fetch_bed_ids', {
        'crop_id': cropId,
    }).then(function (response) {
        console.log("OOOOOOOOOOOOOO", response);
        if (response) {
            var bedIds = response.join(',');
            $('#menure_bed').val(bedIds);
        } else {
            $('#menure_bed').val('');
        }
    });
}

publicWidget.registry.AddMenureWidget = publicWidget.Widget.extend({
    selector: 'body',

    start() {
        this._super(...arguments);

        $('#add-menure').on('click', function () {
            var greenhouse = $(this).data('greenhousename');
            console.log("kkkkkkkkkkkk", greenhouse);
            var zoneId = $(this).data('zonename');
            window.location.href = '/' + greenhouse + '/' + zoneId + '/adding-menure';
        });

        $('#crop_id').on('change', function () {
            var selectedCropId = $(this).val();
            updateBedIds(selectedCropId);
        });

        return Promise.resolve();
    },
});

export default publicWidget.registry.AddMenureWidget;