/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { BarcodeDialog } from "@web/core/barcode/barcode_dialog";

export class MainMenu extends Component {
    setup() {
        this.home = useService("home_menu");
        this.notificationService = useService("notification");
        this.rpc = useService("rpc");
        this.dialog = useService("dialog");
        this.barcodeService = useService("barcode");

        // Odoo 18 supports camera scanning natively via the BarcodeDialog
        this.mobileScanner = true;

        this.state = useState({
            giftCardData: null,
            showGiftCardData: false,
        });

        // Bind the method to 'this' so the event listener works correctly
        this._onBarcodeScanned = this._onBarcodeScanned.bind(this);

        onMounted(() => {
            // Listen to hardware barcode scanners using the new Odoo 18 barcode service bus
            if (this.barcodeService) {
                this.barcodeService.bus.addEventListener("barcode_scanned", this._onBarcodeScanned);
            }
        });

        onWillUnmount(() => {
            if (this.barcodeService) {
                this.barcodeService.bus.removeEventListener("barcode_scanned", this._onBarcodeScanned);
            }
        });
    }

    // New Odoo 18 Method to go back to the app menu
    goBack() {
        if (this.home) {
            this.home.toggle(true);
        }
    }

    openMobileScanner() {
        // Open the modern Odoo 18 camera dialog
        this.dialog.add(BarcodeDialog, {
            title: this.env._t("Scan Coupon QR Code"),
            onBarcodeScanned: async (barcode) => {
                if (barcode) {
                    await this._handleBarcode(barcode);
                    if ('vibrate' in window.navigator) {
                        window.navigator.vibrate(100);
                    }
                } else {
                    this.notificationService.add(this.env._t("Please, Scan again !"), { type: "warning" });
                }
            },
        });
    }

    _onBarcodeScanned(ev) {
        // Hardware scanner passes the barcode inside the event detail
        const barcode = ev.detail.barcode;
        this._handleBarcode(barcode);
    }

    async _handleBarcode(qrcode) {
        // Standardized Odoo 18 RPC call
        const res = await this.rpc('/pragati_coupon_scanner/scan', { qrcode });
        if (res.data) {
            this.state.giftCardData = res.data;
            this.state.showGiftCardData = true;
        } else {
            this.notificationService.add(res.warning || this.env._t("Invalid Coupon"), { type: 'danger' });
            this.state.showGiftCardData = false;
        }
    }
}

MainMenu.template = 'pragati_coupon_scanner.MainMenu';

registry.category('actions').add('scan_reward_rcode', MainMenu);