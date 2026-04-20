/** @odoo-module **/

document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    const $slotDateInput = $("input[name='slot_date']");
    const $lastDate = $("input[name='last_date']");
    const $disableDates = $("input[name='disable_dates']");
    const $datePicker = $("#ACSDatePicker");
    const $appointmentContainer = $(".acs_appointment");

    function disableDates(date) {
        const disabledDatesValue = $disableDates.val() || "";
        const string = $.datepicker.formatDate("yy-mm-dd", date);
        return [disabledDatesValue.indexOf(string) === -1];
    }

    function getActiveLanguageCode() {
        const language = document.querySelector(".js_change_lang.active");
        return language ? (language.getAttribute("data-url_code") || "") : "";
    }

    function setSpanishDatepickerLocaleIfNeeded() {
        const lang = getActiveLanguageCode();
        if (!lang || !lang.startsWith("es") || !$.datepicker) {
            return;
        }

        $.datepicker.regional.es = {
            closeText: "Cerrar",
            prevText: "< Ant",
            nextText: "Sig >",
            currentText: "Hoy",
            monthNames: [
                "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
            ],
            monthNamesShort: [
                "Ene", "Feb", "Mar", "Abr", "May", "Jun",
                "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
            ],
            dayNames: [
                "Domingo", "Lunes", "Martes", "Miércoles",
                "Jueves", "Viernes", "Sábado",
            ],
            dayNamesShort: ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"],
            dayNamesMin: ["Do", "Lu", "Ma", "Mi", "Ju", "Vi", "Sá"],
            weekHeader: "Sm",
            dateFormat: "yy-mm-dd",
            firstDay: 1,
            isRTL: false,
            showMonthAfterYear: false,
            yearSuffix: "",
        };
        $.datepicker.setDefaults($.datepicker.regional.es);
    }

    function updateSlotsByDate(date) {
        const selectedDate = moment(date).format("YYYY-MM-DD");
        const records = document.getElementsByClassName("acs_appointment_slot");
        const acsNoSlots = document.getElementsByClassName("acs_no_slots");
        let slotToShow = false;

        for (let i = 0; i < records.length; i++) {
            const recDate = records[i].getAttribute("data-date");
            if (selectedDate === recDate) {
                records[i].style.display = "";
                slotToShow = true;
            } else {
                records[i].style.display = "none";
            }
        }

        if (acsNoSlots.length > 0) {
            acsNoSlots[0].style.display = slotToShow ? "none" : "";
        }
    }

    function initDatePicker() {
        if (!$datePicker.length || !$.datepicker) {
            return;
        }

        setSpanishDatepickerLocaleIfNeeded();

        $datePicker.datepicker({
            numberOfMonths: 1,
            dateFormat: "yy-mm-dd",
            beforeShowDay: disableDates,
            onSelect: function (date) {
                $slotDateInput.val(date);
                updateSlotsByDate(date);
            },
            minDate: new Date(),
            maxDate: $lastDate.val() ? new Date($lastDate.val()) : null,
            selectWeek: true,
            inline: true,
        });

        const $currentDay = $(".ui-datepicker-current-day a");
        if ($currentDay.length) {
            $currentDay[0].click();
        }

        const currentInputValue = $slotDateInput.val();
        if (currentInputValue) {
            updateSlotsByDate(currentInputValue);
        }
    }

    function initSlotSelection() {
        $(document).on("click", ".acs_appointment_slot", function () {
            const $currentSlot = $(this);
            const $scheduleSlotInput = $("input[name='schedule_slot_id']");
            const acsSlotSelected = document.getElementsByClassName("acs_slot_selected")[0];
            const acsSlotNotSelected = document.getElementsByClassName("acs_slot_not_selected")[0];
            const $appointmentSlots = $currentSlot.closest(".acs_appointment, body").find(".acs_appointment_slot");

            if ($currentSlot.hasClass("acs_active")) {
                $currentSlot.removeClass("acs_active");
                $scheduleSlotInput.val("");

                if (acsSlotSelected) {
                    acsSlotSelected.style.display = "none";
                }
                if (acsSlotNotSelected) {
                    acsSlotNotSelected.style.display = "";
                }
                return;
            }

            $appointmentSlots.removeClass("acs_active");
            $currentSlot.addClass("acs_active");

            const slotlineId = $currentSlot.data("slotline-id");
            $scheduleSlotInput.val(slotlineId || "");

            if (acsSlotSelected) {
                acsSlotSelected.style.display = "";
            }
            if (acsSlotNotSelected) {
                acsSlotNotSelected.style.display = "none";
            }
        });
    }

    function initPhysicianSearch() {
        $("#AcsRecordSearch").on("keyup", function () {
            const input = document.getElementById("AcsRecordSearch");
            const filter = (input?.value || "").toUpperCase();
            const records = document.getElementsByClassName("acs_physician_block");

            for (let i = 0; i < records.length; i++) {
                const rec = records[i].getElementsByClassName("acs_physician_name")[0];
                const txtValue = rec ? (rec.textContent || rec.innerText || "") : "";
                records[i].style.display = txtValue.toUpperCase().indexOf(filter) > -1 ? "" : "none";
            }

            const physicians = $(this).closest(".acs_appointment, body").find(".appoint_person_panel:visible");
            if (physicians.length) {
                physicians[0].click();
            }

            if (input) {
                input.focus();
            }
        });
    }

    function initAppointmentByToggle() {
        $appointmentContainer.on("change", "input[name='appoitment_by']", function () {
            const $appointmentBy = $(this);
            const $container = $appointmentBy.closest(".acs_appointment");
            const $physicianDatas = $container.find("#acs_physician_datas");
            const $departmentDatas = $container.find("#acs_department_datas");

            if ($appointmentBy.val() === "department") {
                $physicianDatas.addClass("acs_hide");
                $departmentDatas.removeClass("acs_hide");

                const departments = $container.find(".appoint_department_panel");
                if (departments.length) {
                    departments[0].click();
                }
            } else {
                $departmentDatas.addClass("acs_hide");
                $physicianDatas.removeClass("acs_hide");

                const physicians = $container.find(".appoint_person_panel");
                if (physicians.length) {
                    physicians[0].click();
                }
            }
        });

        const $appointmentBy = $("input[name='appoitment_by']");
        if ($appointmentBy.length) {
            $appointmentBy.first().prop("checked", true).trigger("change");
        }
    }

    initDatePicker();
    initSlotSelection();
    initPhysicianSearch();
    initAppointmentByToggle();
});