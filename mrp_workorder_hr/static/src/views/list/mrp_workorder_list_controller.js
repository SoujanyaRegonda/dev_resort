/** @odoo-module */

import { SelectionPopup } from "@mrp_workorder_hr/components/popup";
import { PinPopup } from "@mrp_workorder_hr/components/pin_popup";
import { useService, useBus } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { MrpWorkorderListController } from "@mrp_workorder/views/list/mrp_workorder_list_controller";
import { onWillStart, useState, onMounted } from "@odoo/owl";

MrpWorkorderListController.components = {
    ...MrpWorkorderListController.components,
    SelectionPopup,
    PinPopup,
};

patch(MrpWorkorderListController.prototype, {
    setup() {
        // ✅ FIXED: Replaced legacy `this._super()`
        super.setup(...arguments);

        this.popup = useState({
            PinPopup: { isShown: false, data: {} },
            SelectionPopup: { isShown: false, data: {} }
        });

        this.notification = useService("notification");
        this.orm = useService("orm");
        this.barcodeService = useService("barcode");

        useBus(this.barcodeService.bus, "barcode_scanned", (ev) => this._onBarcodeScanned(ev.detail.barcode));

        this.workcenterId = this.props.context.default_workcenter_id;
        this.workcenter = false;

        this.employee = useState({
            name: this.props.context.employee_name || false,
            id: this.props.context.employee_id || 0,
        });

        onWillStart(async () => {
            await this.onWillStart();
        });

        onMounted(() => {
             this.onMount();
        });
    },

    async onWillStart() {
        if (!this.workcenterId) return;

        const workcenter = await this.orm.read(
            "mrp.workcenter", [this.workcenterId], ["allow_employee", "employee_ids"]
        );
        this.workcenter = workcenter[0];

        if (!this.workcenter.allow_employee) return;

        const fieldsToRead = ["id", "name"];
        const employees_domain = [];
        if (this.workcenter.employee_ids.length) {
            employees_domain.push(["id", "in", this.workcenter.employee_ids]);
        }
        this.employees = await this.orm.searchRead(
             "hr.employee", employees_domain, fieldsToRead,
        );
    },

    onMount() {
        if (this.employeeId) {
            this.selectEmployee(this.employeeId);
        }
    },

    openEmployeeSelection() {
        const employeeList = this.employees.map(employee => ({
            id: employee.id,
            item: employee,
            label: employee.name,
            isSelected: employee.id === this.employee.id,
        }));

        this.popup.SelectionPopup = {
            data: { title: this.env._t("Select Employee"), list: employeeList },
            isShown: true,
        };
    },

    async selectEmployee(employeeId, pin) {
        const employee = this.employees.find(e => e.id === employeeId);
        const employee_function = this.employee.name && this.employee.id === employeeId ? "logout" : "login";

        const pinValid = await this.orm.call(
            "hr.employee", employee_function, [employeeId, pin],
        );

        if (!pinValid && this.popup.PinPopup.isShown) {
            this.notification.add(this.env._t("Wrong password !"), {type: "danger"});
            return;
        }
        if (!pinValid) {
            this._askPin(employee);
            return;
        }

        if (employee_function === "login") {
            this.notification.add(this.env._t("Logged in!"), {type: "success"});
            // ✅ FIXED: Safely mutating the useState object instead of overwriting it
            this.employee.name = employee.name;
            this.employee.id = employee.id;

            if (this.context && this.context.openRecord) {
                this.openRecord(...this.context.openRecord);
            }
        } else {
            this.employee.name = false;
            this.employee.id = 0;
        }
    },

    closePopup(popupName) {
        this.popup[popupName].isShown = false;
    },

    _askPin(employee) {
        this.popup.PinPopup = {
            data: {employee: employee},
            isShown: true,
        };
    },

    async _onBarcodeScanned(barcode) {
        const employeeId = await this.orm.call("mrp.workcenter", "get_employee_barcode", [this.workcenterId, barcode])
        if (employeeId) {
            this.selectEmployee(employeeId);
        } else {
            this.notification.add(this.env._t("This employee is not allowed on this workcenter"), {type: "danger"});
        }
    },

    async openRecord(record, mode) {
        if (this.employees && !this.employee.name) {
            if (!this.context) this.context = {};
            this.context.openRecord = [record, mode];
            this.openEmployeeSelection();
            return;
        }

        if (this.context && this.context.openRecord) {
            delete this.context.openRecord;
        }

        if (!this.context) this.context = {};
        Object.assign(this.context, {employee_id: this.employee.id});

        // ✅ FIXED: Replaced legacy `this._super`
        return super.openRecord(record, mode);
    },
});