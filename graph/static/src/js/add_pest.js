/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

function updatePestBedIds(cropId) {
    if (!cropId || isNaN(parseInt(cropId))) {
        console.error('Invalid crop ID:', cropId);
        return;
    }
    rpc('/fetch_pest_bed_ids', {
        'crop_id': cropId,
    }).then(function (response) {
        console.log("OOOOOOOOOOOOOO", response);
        if (response) {
            var bedIds = response.join(',');
            $('#pest_bed').val(bedIds);
        } else {
            $('#pest_bed').val('');
        }
    });
}

publicWidget.registry.AddPestWidget = publicWidget.Widget.extend({
    selector: 'body',

    start() {
        this._super(...arguments);

        $('#add-pest').on('click', function () {
            var greenhouse = $(this).data('greenhousename');
            console.log("kkkkkkkkkkkk", greenhouse);
            var zoneId = $(this).data('zonename');
            window.location.href = '/' + greenhouse + '/' + zoneId + '/adding-pest';
        });

        $('#crop_id').on('change', function () {
            var selectedCropId = $(this).val();
            updatePestBedIds(selectedCropId);
        });

        return Promise.resolve();
    },
});

export default publicWidget.registry.AddPestWidget;