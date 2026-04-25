/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

publicWidget.registry.BedInfoWidget = publicWidget.Widget.extend({
    selector: 'body',
    events: {
        'click .bed-item': '_onBedItemClick',
        'click .bed-checkbox': '_onBedCheckboxClick',
    },

    start() {
        this._super(...arguments);
        this._setBedItemBackgroundColors();
        return Promise.resolve();
    },

    _removeModal() {
        $('.my-modal').remove();
    },

    _displayBedsNoCropPlanningInfo(bedName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            ${bedName} Is Empty
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsCropPlanningInfo(cropName, sowingDate, landPrepareDate, cropEndDate, harvestDate, totalGainOutput) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>Crop Name : ${cropName}</p>
                            <p>Sowing Date : ${sowingDate}</p>
                            <p>Land Prepare Date : ${landPrepareDate}</p>
                            <p>Crop End Date : ${cropEndDate}</p>
                            <p>Harvest Date : ${harvestDate}</p>
                            <p>Total Gain Output(Kg's): ${totalGainOutput}</p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsCancelCropPlanningInfo(cropName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>${cropName} Crop Is Cancelled</p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsNoMenureInfo(cropName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>No Menure Available For ${cropName} Crop </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsCancelMenureInfo(cropName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>${cropName} Crop Is Cancelled </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsNoCropMenureInfo(bedName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>No Crop In Bed ${bedName} </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsMenureInfo(menureNames, menureQuantities, cropNameMenure) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>Crop Name: ${cropNameMenure[0]}</p>
                            <ol>
        `;
        for (var i = 0; i < menureNames.length; i++) {
            modalHtml += `
                <li>
                    <p>Menure: ${menureNames[i]}</p>
                    <p>Quantity(Kg's): ${menureQuantities[i]}</p>
                </li>
            `;
        }
        modalHtml += `
                            </ol>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsNoPestInfo(cropName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>No Pest Available For ${cropName} Crop </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsCancelPestInfo(cropName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>${cropName} Crop Is Cancelled </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsNoCropPestInfo(bedName) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>No Crop In Bed ${bedName} </p>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _displayBedsPestInfo(cropNamesPest, pestNames, diseaseNames, pestQuantities) {
        this._removeModal();
        var modalHtml = `
            <div class="my-modal fade" id="errorModal" tabindex="-1" role="dialog" aria-labelledby="errorModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="my-modal-content">
                        <div class="my-modal-body">
                            <p>Crop Name: ${cropNamesPest[0]}</p>
                            <ol>
        `;
        for (var i = 0; i < cropNamesPest.length; i++) {
            modalHtml += `
                <li>
                    <p>Pest Name: ${pestNames[i]}</p>
                    <p>Disease Name: ${diseaseNames[i]}</p>
                    <p>Pest Quantity(Kg's): ${pestQuantities[i]}</p>
                </li>
            `;
        }
        modalHtml += `
                            </ol>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#errorModal').modal('show');
    },

    _setBedItemBackgroundColors() {
        var currentPath = window.location.pathname;

        if (currentPath.endsWith('/crop-planning')) {
            $('.bed-item').each(function () {
                var bedState = $(this).data('bedstate');
                console.log("SSSSSSSSSSSSSSS", bedState);

                var backgroundColor;

                switch (bedState) {
                    case 'draft':
                        backgroundColor = '#03131f';
                        break;
                    case 'confirm':
                        backgroundColor = '#f58d42';
                        break;
                    case 'execute':
                        backgroundColor = '#06c40c';
                        break;
                    case 'complete':
                        backgroundColor = '#1d7cc4';
                        break;
                    case 'cancel':
                        backgroundColor = '#f50905';
                        break;
                    default:
                        backgroundColor = 'grey';
                }
                $(this).css('background-color', backgroundColor);
            });
        }

        if (currentPath.endsWith('/menure')) {
            console.log("yess color menure", $(this).data('menurestate'));
            $('.bed-item').each(function () {
                var bedMenure = $(this).data('menurestate');
                var bedCrop = $(this).data('cropname');

                console.log("FFFFFFFF", bedMenure);
                var backgroundColor;

                if (bedMenure !== undefined && bedCrop !== undefined) {
                    backgroundColor = '#aa4008';
                } else if (bedMenure === undefined && bedCrop !== undefined) {
                    backgroundColor = '#529d25';
                } else {
                    backgroundColor = '#585e32';
                }
                $(this).css({
                    'background-color': backgroundColor,
                });
            });
        }

        if (currentPath.endsWith('/pest')) {
            console.log("yess color pest", $(this).data('peststate'));
            $('.bed-item').each(function () {
                var bedPest = $(this).data('peststate');
                var bedCrop = $(this).data('cropname');
                console.log("FFFFFFFF", bedPest);
                var backgroundColor;

                if (bedPest !== undefined && bedCrop !== undefined) {
                    backgroundColor = '#ad0a1b';
                } else if (bedPest === undefined && bedCrop !== undefined) {
                    backgroundColor = '#529d25';
                } else if (bedPest === 'cancel') {
                    backgroundColor = 'red';
                } else {
                    backgroundColor = '#585e32';
                }
                $(this).css('background-color', backgroundColor);
            });
        }
    },

    _onBedItemClick(event) {
        var selectedOption = $('#filterSelect').val();
        var currentPath = window.location.pathname;

        console.log("Clicked bed-box container");
        var bedBox = $(event.currentTarget);
        var bedName = $(event.currentTarget).data('bedname');
        var bedId = $(event.currentTarget).data('bedid');
        var cropName = $(event.currentTarget).data('cropname');
        var zoneName = $(event.currentTarget).data('zonename');
        var greenhouseName = $(event.currentTarget).data('greenhousename');
        var bedState = $(event.currentTarget).data('bedstate');

        console.log("XXXXXXXXXXX", bedName, cropName, zoneName, greenhouseName);
        $('.beds-info-popup').remove();

        // **********************crop-planning***********************
        if (currentPath.endsWith('/crop-planning')) {
            console.log("yessss crop-planning");
            rpc('/get_bed_info', {
                'bed_name': bedName,
                'bed_id': bedId,
                'crop_name': cropName,
            }).then((response) => {
                console.log("Response from server:", response);
                if ($.isEmptyObject(response)) {
                    console.error("Error: Empty response received");
                    this._displayBedsNoCropPlanningInfo(bedName);
                } else {
                    if (bedState == 'draft' || bedState == 'confirm' || bedState == 'execute') {
                        console.log("SSSSSSSSSSSSSS", bedState);

                        var cropName = response.crop_name;
                        var sowingDate = response.sowing_date;
                        var landPrepareDate = response.land_prepare_date;
                        var cropEndDate = response.crop_end_date;
                        var harvestDate = response.harvest_date;
                        var totalGainOutput = response.total_gain_output;

                        this._displayBedsCropPlanningInfo(cropName, sowingDate, landPrepareDate, cropEndDate, harvestDate, totalGainOutput);
                    } else if (bedState == 'cancel') {
                        var cropName = response.crop_name;
                        this._displayBedsCancelCropPlanningInfo(cropName);
                    }
                }
            }).catch((error) => {
                console.error("Error:", error);
            });
        }

        // ************************menure************************
        if (currentPath.endsWith('/menure')) {
            console.log("yessss menure");
            rpc('/get_menure_info', {
                'bed_name': bedName,
                'zone_name': zoneName,
                'greenhouse_name': greenhouseName,
                'crop_name': cropName,
            }).then((menureResponse) => {
                console.log("Menure Response:", menureResponse);

                if ($.isEmptyObject(menureResponse)) {
                    console.error("Error: Empty response received");
                    if (cropName) {
                        if (bedState !== 'cancel') {
                            console.log("SSSSSSSSSSSSSS", bedState);
                            this._displayBedsNoMenureInfo(cropName);
                        } else {
                            console.log("SSSSSSSSSSSSSS", bedState);
                            this._displayBedsCancelMenureInfo(cropName);
                        }
                    } else if (!cropName) {
                        if (bedState !== 'cancel') {
                            console.log("SSSSSSSSSSSSSSS", bedState);
                            this._displayBedsNoCropMenureInfo(bedName);
                        }
                    }
                } else {
                    if (bedState == 'draft' || bedState == 'confirm' || bedState == 'harvest' || bedState == 'growing') {
                        console.log("PPPPPPPPPPPPPPPPPPPPPPPP", bedState);

                        if (Array.isArray(menureResponse) && menureResponse.length > 0) {
                            var menureNames = [];
                            var menureQuantities = [];
                            var cropNamesMenure = [];

                            menureResponse.forEach(function (menureRecord) {
                                menureNames.push(menureRecord.product_id_menure);
                                menureQuantities.push(menureRecord.stock_change_menure);
                                cropNamesMenure.push(menureRecord.crop_name_in_menure);
                            });

                            this._displayBedsMenureInfo(menureNames, menureQuantities, cropNamesMenure);
                        }
                    }
                }
            }).catch((error) => {
                console.error("Error:", error);
            });
        }

        // ************************pest*************************
        if (currentPath.endsWith('/pest')) {
            console.log("yessss pest");
            rpc('/get_pest_info', {
                'bed_name': bedName,
                'zone_name': zoneName,
                'greenhouse_name': greenhouseName,
                'crop_name': cropName,
            }).then((pestResponse) => {
                console.log("Pest Response:", pestResponse);

                if ($.isEmptyObject(pestResponse)) {
                    console.error("Error: Empty response received");
                    if (cropName) {
                        if (bedState !== 'cancel') {
                            console.log("SSSSSSSSSSSSSS", bedState);
                            this._displayBedsNoPestInfo(cropName);
                        } else {
                            console.log("SSSSSSSSSSSSSS", bedState);
                            this._displayBedsCancelPestInfo(cropName);
                        }
                    } else if (!cropName) {
                        if (bedState !== 'cancel') {
                            console.log("SSSSSSSSSSSSSSS", bedState);
                            this._displayBedsNoCropPestInfo(bedName);
                        }
                    }
                } else {
                    if (bedState == 'draft' || bedState == 'confirm' || bedState == 'harvest' || bedState == 'growing') {
                        console.log("PPPPPPPPPPPPPPPPPPPPPPPP", bedState);

                        if (Array.isArray(pestResponse) && pestResponse.length > 0) {
                            var cropNamesPest = [];
                            var pestNames = [];
                            var diseaseNames = [];
                            var pestQuantities = [];
                            console.log("vvvvvvvvvvvvv", cropNamesPest, pestNames, diseaseNames, pestQuantities);

                            pestResponse.forEach(function (pestRecord) {
                                cropNamesPest.push(pestRecord.crop_name_in_pest);
                                pestNames.push(pestRecord.product_id_pest);
                                diseaseNames.push(pestRecord.disease);
                                pestQuantities.push(pestRecord.stock_change_pest);
                            });

                            this._displayBedsPestInfo(cropNamesPest, pestNames, diseaseNames, pestQuantities);
                        }
                    }
                }
            }).catch((error) => {
                console.error("Error:", error);
            });
        }
    },

    _onBedCheckboxClick(event) {
        event.stopPropagation();
    },
});

export default publicWidget.registry.BedInfoWidget;