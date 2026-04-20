/** @odoo-module */

import { SelectionPopup } from "@mrp_workorder_hr/components/popup";
import { PinPopup } from "@mrp_workorder_hr/components/pin_popup";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { MrpWorkorderKanbanController } from "@mrp_workorder/views/kanban/mrp_workorder_kanban_controller";
import { onWillStart, onMounted, useState } from "@odoo/owl";

MrpWorkorderKanbanController.components = {
    ...MrpWorkorderKanbanController.components,
    SelectionPopup,
    PinPopup,
};

patch(MrpWorkorderKanbanController.prototype, {
    setup() {
        super.setup(...arguments);

        this.orm = this.orm || useService("orm");
        this.notification = useService("notification");
        this.barcode = useService("barcode");

        this.workcenter = null;
        this.employees = [];
        this.pendingOpenRecord = null;
        this.workcenterId = this.props.context.default_workcenter_id;

        this.popup = useState({
            PinPopup: { isShown: false, data: {} },
            SelectionPopup: { isShown: false, data: {} },
        });

        this.employee = useState({
            name: this.props.context.employee_name || false,
            id: this.props.context.employee_id || 0,
        });

        useBus(this.barcode.bus, "barcode_scanned", (event) =>
            this._onBarcodeScanned(event.detail.barcode)
        );

        onWillStart(async () => {
            if (!this.workcenterId) {
                return;
            }

            const [workcenter] = await this.orm.read(
                "mrp.workcenter",
                [this.workcenterId],
                ["allow_employee", "employee_ids"]
            );
            this.workcenter = workcenter;

            if (this.workcenter?.allow_employee) {
                const domain = this.workcenter.employee_ids.length
                    ? [["id", "in", this.workcenter.employee_ids]]
                    : [];
                this.employees = await this.orm.searchRead(
                    "hr.employee",
                    domain,
                    ["id", "name"]
                );
            }
        });

        onMounted(() => {
            if (this.employee.id) {
                this.selectEmployee(this.employee.id);
            }
        });
    },

    async openRecord(record, mode) {
        if (this.workcenter?.allow_employee && !this.employee.name) {
            this.pendingOpenRecord = { record, mode };
            this.openEmployeeSelection();
            return;
        }

        return super.openRecord(...arguments);
    },

    async selectEmployee(employeeId, pin) {
        const employee = (this.employees || []).find((e) => e.id === employeeId);
        if (!employee) {
            this.notification.add(this.env._t("Employee not found."), {
                type: "danger",
            });
            return;
        }

        const action =
            this.employee.name && this.employee.id === employeeId
                ? "logout"
                : "login";

        const pinValid = await this.orm.call("hr.employee", action, [employeeId, pin]);

        if (!pinValid) {
            if (this.popup.PinPopup.isShown) {
                this.notification.add(this.env._t("Wrong password !"), {
                    type: "danger",
                });
            } else {
                this._askPin(employee);
            }
            return;
        }

        if (action === "login") {
            this.notification.add(this.env._t("Logged in!"), {
                type: "success",
            });
            this.employee.name = employee.name;
            this.employee.id = employee.id;

            if (this.pendingOpenRecord) {
                const { record, mode } = this.pendingOpenRecord;
                this.pendingOpenRecord = null;
                return this.openRecord(record, mode);
            }
        } else {
            this.employee.name = false;
            this.employee.id = 0;
            this.pendingOpenRecord = null;
        }
    },

    openEmployeeSelection() {
        const list = (this.employees || []).map((e) => ({
            id: e.id,
            item: e,
            label: e.name,
            isSelected: e.id === this.employee.id,
        }));

        this.popup.SelectionPopup = {
            data: {
                title: this.env._t("Select Employee"),
                list,
            },
            isShown: true,
        };
    },

    _askPin(employee) {
        this.popup.PinPopup = {
            data: { employee },
            isShown: true,
        };
    },

    async _onBarcodeScanned(barcode) {
        const employeeId = await this.orm.call(
            "mrp.workcenter",
            "get_employee_barcode",
            [this.workcenterId, barcode]
        );

        if (employeeId) {
            this.selectEmployee(employeeId);
        } else {
            this.notification.add(
                this.env._t("This employee is not allowed on this workcenter"),
                { type: "danger" }
            );
        }
    },

    closePopup(popupName) {
        this.popup[popupName].isShown = false;
    },
});
