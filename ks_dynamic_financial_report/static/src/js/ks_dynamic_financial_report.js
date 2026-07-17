/** @odoo-module **/

/**
 * ks_dynamic_financial_report.js
 * Fully migrated to Odoo 18 OWL framework.
 *
 * Migration summary vs Odoo 16 original:
 *  - odoo.define()          → @odoo-module ES module
 *  - require()              → import
 *  - AbstractAction Widget  → OWL Component (ksDynamicReportsWidget)
 *  - this._rpc()            → this.orm.call() via useService("orm")
 *  - do_action()            → this.actionService.doAction() via useService("action")
 *  - Dialog.alert()         → this.dialogService.add(AlertDialog) via useService("dialog")
 *  - StandaloneFieldManagerMixin → ksMany2ManyWidget (plain JS class, Select2-backed)
 *  - super.setup()          → removed (OWL Component.setup has no super to call)
 *  - $(document).ready()   → browser.addEventListener("load", …) / onMounted
 *  - rpc('/web/dataset/…') → rpc() from @web/core/network/rpc
 *  - session.currencies     → currencies fetched via orm on demand
 *  - 100% feature parity maintained
 */

import { registry }        from "@web/core/registry";
import { Component,
         onWillStart,
         onMounted,
         onWillUnmount,
         useRef }           from "@odoo/owl";
import { useService }      from "@web/core/utils/hooks";
import { renderToString }  from "@web/core/utils/render";
import { _t }              from "@web/core/l10n/translation";
import { AlertDialog }     from "@web/core/confirmation_dialog/confirmation_dialog";
import { parseDate,
         formatDate }      from "@web/core/l10n/dates";
import { rpc }             from "@web/core/network/rpc";
const ksGlExpandStateStore = new Map();


// luxon is bundled globally by Odoo 18
// Safely reference luxon from the window object
const { DateTime } = window.luxon || luxon;
// ─────────────────────────────────────────────────────────────────────────────
//  ksMany2ManyWidget
//  Replaces the legacy StandaloneFieldManagerMixin + FieldMany2ManyTags widget.
//  Uses Select2 for backward-compatible multi-select UX without altering any
//  report business logic.
// ─────────────────────────────────────────────────────────────────────────────
class ksMany2ManyWidget {
    /**
     * @param {Object} parent  – the owning ksDynamicReportsWidget instance
     * @param {Object} fields  – map of fieldName → { label, modelName, value[] }
     */
    constructor(parent, fields) {
        this.parent = parent;
        this.fields = fields;
        this.widgets = {};
        this.$el = $('<div class="ks_m2m_widget_container"></div>');
    }

    /** Async initialisation hook (mirrors legacy willStart). */
    async willStart() {
        return Promise.resolve();
    }

    /**
     * Build the DOM, wire up Select2 and change listeners.
     * Mirrors legacy start().
     */
    start() {
        var self = this;

        Object.entries(this.fields).forEach(([fieldName, field]) => {
            // Wrapper label
            var $wrapper = $('<div class="ks_m2m_field_wrapper mb-2"></div>');
            if (field.label) {
                $wrapper.append('<label class="fw-bold">' + field.label + '</label>');
            }

            // The <select> element
            var $input = $('<select multiple="multiple" class="ks_m2m_select2" style="width:100%"></select>');
            $wrapper.append($input);
            self.$el.append($wrapper);

            // Re-populate previously selected values
            if (field.value && field.value.length > 0) {
                field.value.forEach(function (val) {
                    $input.append(new Option(_t("ID: ") + val, val, true, true));
                });
            }

            // Initialise Select2 when available (bundled by the module)
if (typeof $ !== 'undefined' && typeof $.fn.select2 !== 'undefined') {
    $input.select2({
        placeholder: _t("Select…"),
        allowClear:  true,
        width: '100%',
    });
}
            $input.on('change', function () {
                self._confirmChange();
            });

            self.widgets[fieldName] = $input;
        });

        return Promise.resolve();
    }

    /** Append the widget's root element to a jQuery target. */
    appendTo($target) {
        $target.append(this.$el);
    }

    /**
     * Collect selected values from every Select2 widget and propagate the
     * change to the parent report component (mirrors legacy _confirmChange).
     */
    _confirmChange() {
        var data = {};
        for (const fieldName in this.fields) {
            var vals = this.widgets[fieldName].val();
            data[fieldName] = vals ? vals.map(Number) : [];
        }
        // Propagate upward – identical signature to legacy event data
        this.parent.ksPerformOnchange({ data: data });
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  ksDynamicReportsWidget  (OWL Component – Odoo 18)
// ─────────────────────────────────────────────────────────────────────────────
export class ksDynamicReportsWidget extends Component {

    // ── Lifecycle ────────────────────────────────────────────────────────────

    setup() {
        // NOTE: OWL Component.setup() has no super to call – do NOT call super.setup().

        // ── Services ──────────────────────────────────────────────────────
        this.orm            = useService("orm");
        this.actionService  = useService("action");
        this.dialogService  = useService("dialog");
        this.ui             = useService("ui");
        this.companyService = useService("company");

        // ── DOM refs (match t-ref attributes in main_template) ────────────
        this.rootRef         = useRef("root");
        this.controlPanelRef = useRef("controlPanel");
        this.contentRef      = useRef("content");

        // ── Internal state initialisation ─────────────────────────────────
        this.ksSetInitObjects(this, this.props.action);
        this.ksStorageKeyOpt(this.props.action);

        // ── Restore GL drill-down state (expanded account + page) ─────────
        this.ks_gl_expanded_state = {};
        // ── Currency cache (populated in onWillStart) ─────────────────────
        this._currencyCache = {};

        // ── MutationObserver handle (torn down in onWillUnmount) ──────────
        this._ksObserver = null;

        // ── Fetch initial report data before first render ─────────────────
onWillStart(async () => {
    try {
        await this._ksLoadCurrencies();
        const result = await this.orm.call(
            this.ks_dyn_fin_model,
            'ks_get_dynamic_fin_info',
            [this.ks_report_id, this.ks_df_report_opt],
            { context: this.ks_df_context }
        );
        this.ksSetDfRepInfo(result);
    } catch (error) {
        console.error("Failed to load initial report data:", error);
        // Set default values to prevent hanging
        this.ksSetDfRepInfo({ error: true, message: error.message });
    }
});
        // ── Wire up events and perform first render after mount ───────────
        onMounted(() => {
            this.ksBindEvents();
            this.ksRenderReport();
            this.ksLoadGlExpandState();
            this.ksRestoreGlExpandState();
            this._ksStartOppositeAccountsObserver();
        });

        // ── Clean up global listeners on unmount ──────────────────────────
        onWillUnmount(() => {
            if (this._ksObserver) {
                this._ksObserver.disconnect();
                this._ksObserver = null;
            }
            $(document).off('click.ks_custom_currency');
            $(document).off('click.ks_navbar_close');
        });
    }

    // ── Currency helpers ─────────────────────────────────────────────────────

    /**
     * Fetch and cache all company currencies via ORM (replaces session.currencies).
     */
    async _ksLoadCurrencies() {
        try {
            const currencies = await this.orm.searchRead(
                'res.currency',
                [['active', '=', true]],
                ['id', 'name', 'symbol', 'position', 'rounding', 'decimal_places'],
                { limit: 0 }
            );
            currencies.forEach(c => { this._currencyCache[c.id] = c; });
        } catch (_e) {
            // Non-fatal – formatting will fall back to raw numbers
        }
    }

    /**
     * Look up a currency record by id (from the local cache).
     * @param  {number} currency_id
     * @returns {Object|undefined}
     */
    _ksGetCurrency(currency_id) {
        return this._currencyCache[currency_id];
    }

    // ── Initialisation helpers ───────────────────────────────────────────────

    /**
     * Initialise all instance-level properties from the action descriptor.
     * Mirrors legacy init() / ksSetInitObjects().
     */
    ksSetInitObjects(parent, action) {
        this.actionManager      = parent;
        this.ks_dyn_fin_model   = action.context?.model || 'ks.dynamic.financial.base';
        this.ks_report_id       = action.context?.id    || false;
        this.ks_df_context      = action.context        || {};
        this.ks_df_report_opt   = action.ks_df_informations || false;
        this.ignore_session     = action.ignore_session;

        // Report data placeholders
        this.ks_df_reports_ids       = false;
        this.ks_report_manager_id    = false;
        this.ks_remarks              = false;
        this.$ks_buttons             = $();
        this.$ks_searchview_buttons  = $();
        this.ks_currency             = false;
        this.ks_report_lines         = [];
        this.ks_enable_ledger_in_bal = false;
        this.ks_initial_balance      = 0;
        this.ks_current_balance      = 0;
        this.ks_ending_balance       = 0;
        this.ks_diff_filter          = false;
        this.ks_retained             = false;
        this.ks_subtotal             = false;
        this.ks_partner_dict         = false;
        this.ks_period_list          = false;
        this.ks_period_dict          = false;
        this.ks_month_lines          = false;
        this.ks_sub_lines            = false;
        this.ksMany2Many             = null;
    }

    // ── Session storage ──────────────────────────────────────────────────────

    /**
     * Read (action truthy) or write (action falsy) the report options to/from
     * sessionStorage.  Mirrors legacy ksStorageKeyOpt().
     */
    ksStorageKeyOpt(action = false) {
        const action_this = action || this;
        if ((action_this.ignore_session === 'read' || action_this.ignore_session === 'both') !== true) {
            const key = 'report:' + this.ks_dyn_fin_model + ':' + this.ks_report_id + ':' + this.companyService.currentCompany.id;
            if (action) {
                this.ksGetStorageKey(key);
            } else {
                this.ksSetStorageKey(key);
            }
        }
    }

    /** Read report options from sessionStorage. */
    ksGetStorageKey(key) {
        const stored = sessionStorage.getItem(key);
        if (stored) {
            try { this.ks_df_report_opt = JSON.parse(stored); } catch (_e) { /* keep current */ }
        }
    }

    /** Write report options to sessionStorage. */
    ksSetStorageKey(key) {
        sessionStorage.setItem(key, JSON.stringify(this.ks_df_report_opt));
    }

    /**
     * Persist report options when allowed by ignore_session.
     * Mirrors legacy ksSaveReportInfo().
     */
    /**
     * Persist report options when allowed by ignore_session.
     * Mirrors legacy ksSaveReportInfo().
     */
    ksSaveReportInfo() {
        if ((this.ignore_session === 'write' || this.ignore_session === 'both') !== true) {
            const key = 'report:' + this.ks_dyn_fin_model + ':' + this.ks_report_id + ':' + this.companyService.currentCompany.id;
            sessionStorage.setItem(key, JSON.stringify(this.ks_df_report_opt));
        }
    }

    // ── GL drill-down state (expanded account + active page) ──────────────────
    // Kept in its own sessionStorage key so it never gets clobbered by the
    // filter round-trip in ksSetDfRepInfo()/ksSetReportInfo(), which replaces
    // this.ks_df_report_opt wholesale with whatever the server returns.

    /** Build the sessionStorage key for this report + company. */
/** Resolve the current controller's jsId from the breadcrumb stack. */
    ksGlExpandStateKey() {
        const breadcrumbs = (this.env.config && this.env.config.breadcrumbs) ? this.env.config.breadcrumbs : [];
        const currentCrumb = breadcrumbs.length ? breadcrumbs[breadcrumbs.length - 1] : null;
        // Fallback only used if breadcrumbs aren't populated yet — never persists across mounts.
        return (currentCrumb && currentCrumb.jsId) || ('ks_gl_no_jsid:' + this.ks_report_id);
    }

ksSaveGlExpandState(accountId) {
        // accountId, when passed, marks that account as the most recently
        // touched one — this is what restore uses to decide where to scroll.
        if (accountId !== undefined && accountId !== null) {
            this.ks_gl_last_active_account = accountId;
        }
        ksGlExpandStateStore.set(this.ksGlExpandStateKey(), {
            expanded:   this.ks_gl_expanded_state || {},
            lastActive: this.ks_gl_last_active_account || null,
        });
    }

    ksLoadGlExpandState() {
        var stored = ksGlExpandStateStore.get(this.ksGlExpandStateKey());
        this.ks_gl_expanded_state      = (stored && stored.expanded)   || {};
        this.ks_gl_last_active_account = (stored && stored.lastActive) || null;
    }

    /**
     * Fires when a GL account row is actually collapsed by the user
     * (Bootstrap's native collapse lifecycle, not our own click handler).
     * Removes that account from the tracked expand state so restore never
     * re-opens something the user deliberately closed.
     */
 ksOnGlCollapseHidden(event) {
        var $collapseRow = $(event.currentTarget);
        var $headerRow   = $collapseRow.prev('tr[data-bs-account-id]');
        var accountIdStr = $headerRow.attr('data-bs-account-id');
        if (!accountIdStr) { return; }

        if (Object.prototype.hasOwnProperty.call(this.ks_gl_expanded_state, accountIdStr)) {
            delete this.ks_gl_expanded_state[accountIdStr];
            if (String(this.ks_gl_last_active_account) === String(accountIdStr)) {
                this.ks_gl_last_active_account = null;
            }
            this.ksSaveGlExpandState();
        }

        // The user is done looking at this account — clear the loaded content
        // (table rows + pagination bar), not just the tracked page number.
        // Without this, the stale page-3 markup stays in the DOM (just hidden
        // by Bootstrap's collapse class) and the next expand click inherits
        // its pagination state instead of starting clean on page 1.
        $collapseRow.find('td').empty();
    }
/**
     * Store all values returned by ks_get_dynamic_fin_info (initial load).
     */
    ksSetDfRepInfo(values) {
        this.ks_df_reports_ids       = values.ks_df_reports_ids || [];
        this.ks_df_report_opt        = values.ks_df_informations || {
            ks_diff_filter: { ks_debit_credit_visibility: true, ks_diff_filter_enablity: false },
            ks_differ: { ks_intervals: [] },
            date: {}
        };
        this.ks_df_context           = values.context || {};
        this.ks_report_manager_id    = values.ks_report_manager_id;
        this.ks_remarks              = values.ks_remarks || '';
        this.$ks_buttons             = $(values.ks_buttons || '');
        this.$ks_searchview_buttons  = $(values.ks_searchview_html || '');
        this.ks_currency             = values.ks_currency || {};

        this.ks_report_lines         = values.ks_report_lines || [];
        this.ks_enable_ledger_in_bal = values.ks_enable_ledger_in_bal || false;
        this.ks_initial_balance      = values.ks_initial_balance || 0;
        this.ks_current_balance      = values.ks_current_balance || 0;
        this.ks_ending_balance       = values.ks_ending_balance || 0;
        this.ks_diff_filter          = values.ks_diff_filter || false;
        this.ks_retained             = values.ks_retained || [];
        this.ks_subtotal             = values.ks_subtotal || [];
        this.ks_partner_dict         = values.ks_partner_dict || [];
        this.ks_period_list          = values.ks_period_list || [];
        this.ks_period_dict          = values.ks_period_dict || {};
        this.ks_month_lines          = values.ks_month_lines || [];
        this.ks_sub_lines            = values.ks_sub_lines || [];
        this.ksStorageKeyOpt();
    }

    /**
     * Store all values returned by ks_get_dynamic_fin_info (reload).
     */
    ksSetReportInfo(values) {
        this.ks_df_reports_ids       = values.ks_df_reports_ids || [];
        this.ks_df_report_opt        = values.ks_df_informations || {
            ks_diff_filter: { ks_debit_credit_visibility: true, ks_diff_filter_enablity: false },
            ks_differ: { ks_intervals: [] },
            date: {}
        };
        this.ks_df_context           = values.context || {};
        this.ks_report_manager_id    = values.ks_report_manager_id;
        this.ks_remarks              = values.ks_remarks || '';
        this.$ks_buttons             = $(values.ks_buttons || '');
        this.$ks_searchview_buttons  = $(values.ks_searchview_html || '');
        this.ks_currency             = values.ks_currency || {};

        this.ks_report_lines         = values.ks_report_lines || [];
        this.ks_enable_ledger_in_bal = values.ks_enable_ledger_in_bal || false;
        this.ks_initial_balance      = values.ks_initial_balance || 0;
        this.ks_current_balance      = values.ks_current_balance || 0;
        this.ks_ending_balance       = values.ks_ending_balance || 0;
        this.ks_diff_filter          = values.ks_diff_filter || false;
        this.ks_retained             = values.ks_retained || [];
        this.ks_subtotal             = values.ks_subtotal || [];
        this.ks_partner_dict         = values.ks_partner_dict || [];
        this.ks_period_list          = values.ks_period_list || [];
        this.ks_period_dict          = values.ks_period_dict || {};
        this.ks_month_lines          = values.ks_month_lines || [];
        this.ks_sub_lines            = values.ks_sub_lines || [];
        this.ksSaveReportInfo();
    }

    // ── Event binding ────────────────────────────────────────────────────────

    /**
     * Attach all delegated jQuery event listeners to the component root.
     * Preserves every handler from the Odoo 16 events{} dictionary.
     */
    ksBindEvents() {
        const $el = $(this.rootRef.el);

        $el.on('click',            '.ks_py-mline',       this.ksGetMoveLines.bind(this));
        // Bootstrap's own collapse events — fires when the user actually closes
        // an expanded account row (not on expand, which ksGetMoveLines already handles).
        $el.on('hidden.bs.collapse', 'tr.collapse',        this.ksOnGlCollapseHidden.bind(this));
        $el.on('click',            '.ks_pl-py-mline',    this.ksGetPlMoveLines.bind(this));
        $el.on('click',            '.ks_pr-py-mline',    this.ksGetAgedLinesInfo.bind(this));
        $el.on('click',            '.ks_cj-py-mline',    this.ksGetConsolidateInfo.bind(this));
        // ---> ADD THIS NEW LINE FOR PAGINATION <---
        $el.on('click',            '.ks_hierarchy_toggle',this.ksToggleHierarchyView.bind(this));
        $el.on('click',            '.ks_py-mline-page',  this.ksLoadMoreLines.bind(this));
        $el.on('click',            '.ks_report_pdf',     this.ksReportPrintPdf.bind(this));
        $el.on('click',            '.ks_report_xlsx',    this.ksPrintReportXlsx.bind(this));
        $el.on('click',            '[action]',           this.ksGetAction.bind(this));
        $el.on('click',            '.ks_send_email',     this.ksReportSendEmail.bind(this));
        $el.on('hide.bs.dropdown',                       this.ksHideDropDown.bind(this));
        $el.on('click',            '.o_control_panel',   this.ksRemoveDisplayClass.bind(this));
        $el.on('click',            '.ks_thead',          this.ksRemoveDisplayClass.bind(this));
        $el.on('click', '.ks_hierarchy_header', this.ksToggleHierarchyRow.bind(this));
        // Global listener for navbar clicks (scoped to this instance via namespace)
        $(document).on('click.ks_navbar_close', 'header .o_navbar', this.ksRemoveDisplayClass.bind(this));
    }

ksToggleHierarchyView() {
        // Initialize if it doesn't exist yet
        if (!this.ks_df_report_opt) {
            this.ks_df_report_opt = {};
        }

        // Toggle the boolean state
        this.ks_df_report_opt.ks_hierarchy_view = !this.ks_df_report_opt.ks_hierarchy_view;

        // The reload will handle updating the button class automatically when it re-renders
        this.ksReloadReport();
    }


ksToggleHierarchyRow(ev) {
        var $currentTarget = $(ev.currentTarget);
        var targetId = $currentTarget.data('row-id');
        var isExpanded = $currentTarget.attr('data-expanded') === 'true';

        if (isExpanded) {
            // Collapse Action
            $currentTarget.attr('data-expanded', 'false');
            $currentTarget.find('.ks_hierarchy_icon').removeClass('fa-caret-down').addClass('fa-caret-right');

            // Find all descendants using the ancestors string, hide them, and reset their icons
            var $descendants = $(this.rootRef.el).find('tr[data-ancestors*="|' + targetId + '|"]').not($currentTarget);
            $descendants.addClass('d-none');
            $descendants.filter('.ks_hierarchy_header').attr('data-expanded', 'false')
                .find('.ks_hierarchy_icon').removeClass('fa-caret-down').addClass('fa-caret-right');
        } else {
            // Expand Action
            $currentTarget.attr('data-expanded', 'true');
            $currentTarget.find('.ks_hierarchy_icon').removeClass('fa-caret-right').addClass('fa-caret-down');

            // Show only the immediate children
            $(this.rootRef.el).find('tr[data-parent-id="' + targetId + '"]').removeClass('d-none');
        }
    }

/** Hide the custom filter dropdown when anything outside it is clicked. */
    ksRemoveDisplayClass(/* evt */) {
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block show');
    }

    /**
     * Prevent Bootstrap dropdown from closing when clicking inside a
     * ks_stop_propagation container.
     */
/**
     * Prevent Bootstrap dropdown from closing when clicking inside a
     * ks_stop_propagation container.
     */
    ksHideDropDown(event) {
        if (!event.originalEvent) { return true; }
        var target = $(event.originalEvent.target);

        // If clicking inside a custom filter area, stop Bootstrap 5 from closing it
        if (target.hasClass('ks_stop_propagation') || target.parents('.ks_stop_propagation').length) {
            event.preventDefault();
            return false;
        }

        // Clean up any stray classes if allowed to close
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block show');
        return true;
    }
    // ── Reload / render ──────────────────────────────────────────────────────

    /**
     * Re-fetch report data from the server and re-render.
     * Returns a Promise so callers can chain .then().
     */
    ksReloadReport() {
        var self = this;
        return this.orm.call(
            this.ks_dyn_fin_model,
            'ks_get_dynamic_fin_info',
            [self.ks_report_id, self.ks_df_report_opt],
            { context: self.ks_df_context }
        ).then(function (result) {
            self.ksSetReportInfo(result);
            self.ksRenderReport();
        });
    }



/**
     * Orchestrate control-panel and content rendering.
     * Mirrors legacy ksRenderReport().
     */
/**
     * Orchestrate control-panel and content rendering.
     * Mirrors legacy ksRenderReport().
     */
    ksRenderReport() {
        if (!this.rootRef.el) { return; }
        this.ksRenderMainTemplate();
        this.ksRenderSearchViewButtons();

        // Re-populate control-panel area with server-rendered buttons / search HTML
        var $controlPanel = $(this.controlPanelRef.el);
        $controlPanel.empty();

        // FIX: Extract history to build Native Breadcrumbs ONLY (No forced extra titles)
        var breadcrumbsHtml = '';
        var breadcrumbs = (this.env.config && this.env.config.breadcrumbs) ? this.env.config.breadcrumbs : [];

        // Fallback just in case the environment has no breadcrumbs at all
        if (breadcrumbs.length === 0) {
            breadcrumbs = [{ name: this.props.action.name || "Financial Report" }];
        }

        breadcrumbsHtml += '<div class="ks_breadcrumbs d-flex align-items-center" style="padding: 15px 15px 0 15px; background: #fff; font-size: 18px;">';

        breadcrumbs.forEach(function(crumb, index) {
            var isLast = index === breadcrumbs.length - 1;

            if (isLast) {
                // The current page: Render as normal bold text (No link)
                breadcrumbsHtml += `<span class="text-dark text-truncate" style="font-weight: 500;">${crumb.name}</span>`;
            } else {
                // Previous pages: Render as clickable links
                breadcrumbsHtml += `<a href="#" class="ks_breadcrumb_link text-decoration-none" data-index="${index}" style="color: #017e84; font-weight: 500;">${crumb.name}</a>`;
                breadcrumbsHtml += `<span class="mx-2 text-muted" style="font-size: 15px;">/</span>`;
            }
        });

        breadcrumbsHtml += '</div>';

        // Construct the Header Layout with only the Breadcrumbs injected
        var $headerLayout = $(`
            <div class="ks_report_header_wrapper" style="background: #fff; border-bottom: 1px solid #dee2e6;">
                ${breadcrumbsHtml}
                <div class="d-flex justify-content-between align-items-center" style="padding: 10px 15px 15px 15px;">
                    <div class="ks_action_buttons d-flex gap-2"></div>
                    <div class="ks_filter_buttons d-flex align-items-center flex-wrap" style="gap: 15px;"></div>
                </div>
            </div>
        `);

        // Left Side: Action Buttons (Print, Export, Email)
        $headerLayout.find('.ks_action_buttons').append(this.$ks_buttons);

       // ---> NEW HIERARCHY BUTTON LOGIC <---
        // 1. Safely determine the name of the active report from the breadcrumbs or action
        var currentReportName = breadcrumbs.length > 0 ? breadcrumbs[breadcrumbs.length - 1].name : (this.props.action && this.props.action.name ? this.props.action.name : "");

        // 2. Only inject the button if the user is looking at the Trial Balance
        if (currentReportName.includes("Trial Balance")) {
            var hierarchyActive = this.ks_df_report_opt && this.ks_df_report_opt.ks_hierarchy_view;
            var btnClass = hierarchyActive ? 'btn-primary' : 'btn-secondary';
            var $hierarchyToggle = $(`<button type="button" class="btn ${btnClass} ks_hierarchy_toggle">Group by Hierarchy</button>`);
            $headerLayout.find('.ks_action_buttons').append($hierarchyToggle);
        }
        // -----------------------------------

        // Right Side: Search and Filter Dropdowns
        $headerLayout.find('.ks_filter_buttons').append(this.$ks_searchview_buttons);

        // Bind Breadcrumb Click to restore previous actions seamlessly
        var self = this;
        $headerLayout.find('.ks_breadcrumb_link').click(function(e) {
            e.preventDefault();
            var index = $(this).data('index');
            var crumb = breadcrumbs[index];
            if (crumb && self.actionService.restore) {
                self.actionService.restore(crumb.jsId);
            }
        });

        // Append to the control panel
        $controlPanel.append($headerLayout);
    }

        /** Dispatch to the correct report-body renderer. */
    ksRenderMainTemplate() {
        this.ksRenderBody();
    }

    /**
     * Format currency figures then call the report-specific HTML renderer.
     */
    ksRenderBody() {
        var self = this;
        var xmlId = self.props.action.xml_id;

        var ksFormatConfigurations = {
            currency_id: self.ks_currency,
            noSymbol:    true,
        };
        self.initial_balance = self.ksFormatCurrencySign(self.ks_initial_balance, ksFormatConfigurations, self.ks_initial_balance < 0 ? '-' : '');
        self.current_balance = self.ksFormatCurrencySign(self.ks_current_balance, ksFormatConfigurations, self.ks_current_balance < 0 ? '-' : '');
        self.ending_balance  = self.ksFormatCurrencySign(self.ks_ending_balance,  ksFormatConfigurations, self.ks_ending_balance  < 0 ? '-' : '');

        // Apply currency formatting to report lines depending on report type
        if (xmlId !== 'ks_dynamic_financial_report.ks_df_tax_report_action' &&
            xmlId !== 'ks_dynamic_financial_report.ks_df_es_action') {
            self.ksSetReportCurrencyConfig();
        } else if (xmlId === 'ks_dynamic_financial_report.ks_df_tax_report_action') {
            self.ksSetTaxReportCurrencyConfig();
        } else if (xmlId === 'ks_dynamic_financial_report.ks_df_es_action') {
            self.ksSetExecutiveReportCurrencyConfig();
        }

        // Dispatch to the report-specific renderer
        if      (xmlId === 'ks_dynamic_financial_report.ks_df_gl_action')          { self.ksRenderGeneralLedger(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_tb_action')          { self.ksRenderTrialBalance(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_pl_action')          { self.ksRenderPartnerLedger(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_cj_action')          { self.ksRenderConsolidateJournal(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_rec_action')         { self.ksRenderAgeReceivable(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_pay_action')         { self.ksRenderAgePayable(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_tax_report_action')  { self.ksRenderTaxReport(); }
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_es_action')          { self.ksRenderExecutiveSummary(); }
        else                                                                       { self.ksRenderGenericReport(); }
    }

    // ── Report-specific renderers ────────────────────────────────────────────

    /** Render the General Ledger body. */
    ksRenderGeneralLedger() {
        var self = this;
        $(self.contentRef.el).html(renderToString('ks_df_gl', {
            ks_report_lines:         self.ks_report_lines,
            ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
        }));
    }

    /** Render the Trial Balance body. */
ksRenderTrialBalance() {
    var self = this;

    // Format every numeric column in each account row
    const _fmtRow = function (k) {
        var cfg = { currency_id: k.company_currency_id || self.ks_currency, noSymbol: true };
        if (typeof k.initial_debit  === 'number') k.initial_debit  = self.ksFormatCurrencySign(k.initial_debit,  cfg, '');
        if (typeof k.initial_credit === 'number') k.initial_credit = self.ksFormatCurrencySign(k.initial_credit, cfg, '');
        if (typeof k.debit          === 'number') k.debit          = self.ksFormatCurrencySign(k.debit,          cfg, '');
        if (typeof k.credit         === 'number') k.credit         = self.ksFormatCurrencySign(k.credit,         cfg, '');
        if (typeof k.ending_debit   === 'number') k.ending_debit   = self.ksFormatCurrencySign(k.ending_debit,   cfg, '');
        if (typeof k.ending_credit  === 'number') k.ending_credit  = self.ksFormatCurrencySign(k.ending_credit,  cfg, '');
        if (typeof k.balance        === 'number') k.balance        = self.ksFormatCurrencySign(k.balance,        cfg, k.balance < 0 ? '-' : '');
        if (typeof k.ending_balance === 'number') k.ending_balance = self.ksFormatCurrencySign(k.ending_balance, cfg, k.ending_balance < 0 ? '-' : '');
    };

    // Fix: Convert lines, subtotal, and retained to arrays if they are objects
    Object.values(self.ks_report_lines || {}).forEach(_fmtRow);
    Object.values(self.ks_subtotal || {}).forEach(_fmtRow);
    Object.values(self.ks_retained || {}).forEach(_fmtRow);

    var fmt       = "yyyy-MM-dd";
    var startDate = self.ks_df_report_opt['date']['ks_start_date']
        ? DateTime.fromISO(self.ks_df_report_opt['date']['ks_start_date']).toFormat(fmt) : '';
    var endDate   = self.ks_df_report_opt['date']['ks_end_date']
        ? DateTime.fromISO(self.ks_df_report_opt['date']['ks_end_date']).toFormat(fmt)   : '';

    $(self.contentRef.el).html(renderToString('ks_df_trial_balance', {
        account_data:                self.ks_report_lines,
        retained:                    self.ks_retained,
        ks_df_new_start_report_opt:  startDate,
        ks_df_new_end_report_opt:    endDate,
        subtotal:                    self.ks_subtotal,
    }));
}

    /** Render the Partner Ledger body. */
    ksRenderPartnerLedger() {
        var self = this;
        $(self.contentRef.el).html(renderToString('ks_df_pl0', {
            ks_report_lines:         self.ks_report_lines,
            ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
        }));
    }

    /** Render the Consolidate Journals body. */
ksRenderConsolidateJournal() {
    var self = this;

    // Fix: Convert ks_month_lines to an array if it's an object
    Object.values(self.ks_month_lines || {}).forEach(k => {
        var cfg = { currency_id: k.company_currency_id, noSymbol: true };
        k.debit   = self.ksFormatCurrencySign(k.debit,   cfg, k.debit   < 0 ? '-' : '');
        k.credit  = self.ksFormatCurrencySign(k.credit,  cfg, k.credit  < 0 ? '-' : '');
        k.balance = self.ksFormatCurrencySign(k.balance, cfg, k.balance < 0 ? '-' : '');
    });

    $(self.contentRef.el).html(renderToString('ks_df_cj0', {
        ks_report_lines: self.ks_report_lines,
        ks_month_lines:  self.ks_month_lines,
    }));
}
    /** Render the Age Receivable body. */
ksRenderAgeReceivable() {
    var self = this;

    // Fix: Convert ks_partner_dict to an array if it's an object
    Object.values(self.ks_partner_dict || {}).forEach(k => {
        var cfg = { currency_id: k.company_currency_id, noSymbol: true };
        for (var z = 0; z < self.ks_period_list.length; z++) {
            var col = self.ks_period_list[z];
            k[col] = self.ksFormatCurrencySign(k[col], cfg, k[col] < 0 ? '-' : '');
        }
        k.total = self.ksFormatCurrencySign(k.total, cfg, k.total < 0 ? '-' : '');
    });

    $(self.contentRef.el).html(renderToString('ks_df_rec0', {
        ks_period_list:  self.ks_period_list,
        ks_period_dict:  self.ks_period_dict,
        ks_partner_dict: self.ks_partner_dict,
    }));
}
    /** Render the Age Payable body (shares the same template as Receivable). */
ksRenderAgePayable() {
    var self = this;

    // Fix: Convert ks_partner_dict to an array if it's an object
    Object.values(self.ks_partner_dict || {}).forEach(k => {
        var cfg = { currency_id: k.company_currency_id, noSymbol: true };
        for (var z = 0; z < self.ks_period_list.length; z++) {
            var col = self.ks_period_list[z];
            k[col] = self.ksFormatCurrencySign(k[col], cfg, k[col] < 0 ? '-' : '');
        }
        k.total = self.ksFormatCurrencySign(k.total, cfg, k.total < 0 ? '-' : '');
    });

    $(self.contentRef.el).html(renderToString('ks_df_rec0', {
        ks_period_list:  self.ks_period_list,
        ks_period_dict:  self.ks_period_dict,
        ks_partner_dict: self.ks_partner_dict,
    }));
}
    /** Render the Tax Report body. */
    ksRenderTaxReport() {
        var self = this;
        $(self.contentRef.el).html(renderToString('ks_tax_report_lines', {
            ks_report_lines:   self.ks_report_lines,
            ks_df_report_opt:  self.ks_df_report_opt,
        }));
    }

    /** Render the Executive Summary body. */
    ksRenderExecutiveSummary() {
        var self = this;
        $(self.contentRef.el).html(renderToString('ks_executive_summary_lines', {
            ks_report_lines:  self.ks_report_lines,
            ks_df_report_opt: self.ks_df_report_opt,
        }));
        if (parseFloat(self.ks_initial_balance) > 0 ||
            parseFloat(self.ks_current_balance)  > 0 ||
            parseFloat(self.ks_ending_balance)   > 0) {
            $(self.contentRef.el).append(renderToString('ks_account_report_summary_section', {
                ks_initial_balance: self.ks_initial_balance,
                ks_current_balance: self.ks_current_balance,
                ks_ending_balance:  self.ks_ending_balance,
            }));
        }
    }

/** * Render the generic financial report body (BS / P&L, etc.).
     */
    ksRenderGenericReport() {
        var self = this;

        // 1. Create a bulletproof dictionary with EVERY variable the XML might ever ask for.
        // This ensures no template (body or summary) ever receives 'undefined'.
        var render_context = {
            ...self, // Pass all component properties just in case
            ks_report_lines:  self.ks_report_lines || [],
            ks_df_report_opt: self.ks_df_report_opt || {},
            ks_diff_filter:   self.ks_diff_filter || false,
            ks_month_lines:   self.ks_month_lines || [],
            ks_sub_lines:     self.ks_sub_lines || [],
            ks_retained:      self.ks_retained || [],
            ks_subtotal:      self.ks_subtotal || [],
            ks_initial_balance: self.ks_initial_balance || 0,
            ks_current_balance: self.ks_current_balance || 0,
            ks_ending_balance:  self.ks_ending_balance || 0,
        };

        // 2. Render the main lines using the safe context
        $(self.contentRef.el).html(renderToString('ks_account_report_lines', render_context));

        // 3. Render the summary section using the EXACT SAME safe context
        if (parseFloat(self.ks_initial_balance) > 0 ||
            parseFloat(self.ks_current_balance) > 0 ||
            parseFloat(self.ks_ending_balance)  > 0) {
            $(self.contentRef.el).append(renderToString('ks_account_report_summary_section', render_context));
        }
    }

    // ── Currency formatting ──────────────────────────────────────────────────

    /**
     * Format a numeric amount using the given currency configuration.
     *
     * @param {number}  amount
     * @param {Object}  ksFormatConfigurations  – { currency_id, noSymbol }
     * @param {string}  sign                    – '-' or ''
     * @returns {string}
     */
    ksFormatCurrencySign(amount, ksFormatConfigurations, sign) {
        var currency_id  = ksFormatConfigurations.currency_id;
        var currencyObj  = this._ksGetCurrency(currency_id);
        var amount_value = amount || 0.0;

        var without_sign = Math.abs(amount_value).toLocaleString('en-IN', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });

        if (currencyObj && !ksFormatConfigurations.noSymbol) {
            if (currencyObj.position === 'after') {
                return sign + without_sign + ' ' + currencyObj.symbol;
            } else {
                return currencyObj.symbol + ' ' + sign + without_sign;
            }
        }
        return sign + without_sign;
    }

    // ── Currency config appliers ─────────────────────────────────────────────

    /**
     * Apply currency formatting to all standard report lines (BS, P&L, GL, etc.).
     */
ksSetReportCurrencyConfig() {
    var self = this;
    var xmlId = self.props.action.xml_id;

    // Odoo 18 Fix: ks_report_lines can be an Array (P&L, BS) or an Object (GL).
    // Object.values() ensures we always have an iterable array for the loop.
    var reportLines = Array.isArray(self.ks_report_lines)
        ? self.ks_report_lines
        : (self.ks_report_lines && typeof self.ks_report_lines === 'object'
            ? Object.values(self.ks_report_lines)
            : []);

    reportLines.forEach(k => {
        var cfgSym   = { currency_id: k.company_currency_id || self.ks_currency, noSymbol: false };
        var cfgNoSym = { currency_id: k.company_currency_id || self.ks_currency, noSymbol: true };

        if (typeof k.debit === 'number') {
            k.debit = self.ksFormatCurrencySign(k.debit, cfgNoSym, '');
        }
        if (typeof k.credit === 'number') {
            k.credit = self.ksFormatCurrencySign(k.credit, cfgNoSym, '');
        }

        if (xmlId !== 'ks_dynamic_financial_report.ks_df_tb_action') {
            if (typeof k.initial_balance === 'number') {
                var init_suffix = k.initial_balance < 0 ? ' Cr' : ' Dr';
                k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfgSym, '') + init_suffix;
            } else if (k.initial_balance !== undefined && k.initial_balance !== null) {
                k.initial_balance = String(k.initial_balance);
            }
        }

        if (!k.percentage) {
            if (k.is_spacer) {
                k.balance = '';
            } else if (typeof k.balance === 'number') {
                if (k.is_net_section) {
                    k.balance = self.ksFormatCurrencySign(k.balance, cfgSym, k.balance < 0 ? '-' : '');
                } else {
                    var bal_suffix = k.balance < 0 ? ' Cr' : ' Dr';
                    k.balance = self.ksFormatCurrencySign(k.balance, cfgSym, '') + bal_suffix;
                }
            } else if (k.balance !== undefined && k.balance !== null) {
                k.balance = String(k.balance);
            }
        } else if (typeof k.balance === 'number') {
            k.balance = String(Math.round(k.balance)) + '%';
        }

        if (k.balance_cmp && typeof k.balance_cmp === 'object' && !Array.isArray(k.balance_cmp)) {
            for (const prop in k.balance_cmp) {
                if (Object.prototype.hasOwnProperty.call(k.balance_cmp, prop) && typeof k.balance_cmp[prop] === 'number') {
                    var cmp_val = k.balance_cmp[prop];
                    var cmp_suffix = cmp_val < 0 ? ' Dr' : ' Cr';
                    k.balance_cmp[prop] = self.ksFormatCurrencySign(cmp_val, cfgSym, '') + cmp_suffix;
                }
            }
        }
    });
}
    /** Apply currency formatting to Tax Report lines. */
ksSetTaxReportCurrencyConfig() {
    var self = this;

    // Odoo 18 Fix: Ensure we have an Array.
    // Uses Object.values() if the backend returns a dictionary.
    var reportLines = Array.isArray(self.ks_report_lines)
        ? self.ks_report_lines
        : Object.values(self.ks_report_lines || {});

    reportLines.forEach(k => {
        // Fallback to self.ks_currency if line-specific currency is missing
        var cfg = { currency_id: k.company_currency_id || self.ks_currency, noSymbol: true };

        k.ks_net_amount = self.ksFormatCurrencySign(k.ks_net_amount, cfg, k.ks_net_amount < 0 ? '-' : '');
        k.tax           = self.ksFormatCurrencySign(k.tax,           cfg, k.tax           < 0 ? '-' : '');

        // Safety check for comparison period objects
        if (k.balance_cmp && typeof k.balance_cmp === 'object') {
            for (const prop in k.balance_cmp) {
                var cmpData = k.balance_cmp[prop];
                if (cmpData && cmpData.length >= 2) {
                    // Format Comparison Net Amount
                    cmpData[0]['ks_com_net'] = self.ksFormatCurrencySign(
                        cmpData[0]['ks_com_net'], cfg,
                        cmpData[0]['ks_com_net'] < 0 ? '-' : '');

                    // Format Comparison Tax Amount
                    cmpData[1]['ks_com_tax'] = self.ksFormatCurrencySign(
                        cmpData[1]['ks_com_tax'], cfg,
                        cmpData[1]['ks_com_tax'] < 0 ? '-' : '');
                }
            }
        }
    });
}
    /** Apply currency formatting to Executive Summary lines. */
ksSetExecutiveReportCurrencyConfig() {
    var self = this;

    // Fix: Convert ks_report_lines to an array if it's an object
    Object.values(self.ks_report_lines || {}).forEach(k => {
        var cfg = { currency_id: k.company_currency_id, noSymbol: true };

        for (const prop in k.debit)   { k.debit[prop]   = self.ksFormatCurrencySign(k.debit[prop],   cfg, k.debit[prop]   < 0 ? '-' : ''); }
        for (const prop in k.credit)  { k.credit[prop]  = self.ksFormatCurrencySign(k.credit[prop],  cfg, k.credit[prop]  < 0 ? '-' : ''); }

        if (!k['percentage']) {
            for (const prop in k.balance) {
                k.balance[prop] = self.ksFormatCurrencySign(k.balance[prop], cfg, k.balance[prop] < 0 ? '-' : '');
            }
        } else {
            for (const prop in k.balance) {
                k.balance[prop] = String(Number(k.balance[prop]).toFixed(2)) + '%';
            }
        }

        for (const prop in k.balance_cmp) {
            k.balance_cmp[prop] = self.ksFormatCurrencySign(
                k.balance_cmp[prop], cfg,
                k.balance_cmp[prop] < 0 ? '-' : '');
        }
    });
}
    // ── Sub-line / detail loaders ────────────────────────────────────────────

    /**
     * Fetch a page of General Ledger detailed move lines.
     * @param {number} offset      – page number (0-based)
     * @param {number} account_id
     */
    ksGetGlLineByPage(offset, account_id) {
        return this.orm.call(
            this.ks_dyn_fin_model,
            'ks_build_detailed_gen_move_lines',
            [this.ks_report_id, offset, account_id, this.ks_df_report_opt]
        );
    }

/**
     * Fetch detailed move lines for a specific partner (Partner Ledger).
     * @param {number} offset
     * @param {number} partner_id
     */
    ksGetPlLinesByPage(offset, partner_id) {
        return this.orm.call(
            this.ks_dyn_fin_model,
            'ks_build_detailed_move_lines',
            [this.ks_report_id, offset, partner_id, this.ks_df_report_opt]
        );
    }

/**
     * Handle Pagination Clicks (Page 1, 2, 3...)
     */
/**
     * Handle Pagination Clicks (Page 1, 2, 3...)
     */
    ksLoadMoreLines(event) {
        event.preventDefault();
        event.stopPropagation();
        var self = this;
        var $target = $(event.currentTarget);
        var xmlId = this.props.action.xml_id;

        // SAFETY LOCK: Prevent clicks on disabled Prev/Next buttons
        if ($target.hasClass('ks-prev-next-disabled')) {
            return;
        }

        var account_id = $target.data('bsAccountId');
        var partner_id = $target.data('bsPartnerId');
        var page_number = parseInt($target.data('bsPageNumber')) || 1;

        var limit = 100;
        var offset = page_number - 1;

        var $td = $target.closest('td');

        // UX UPGRADE: Fade out the table to indicate loading
        $td.find('.ks_py-mline-table-div').css('opacity', '0.5');

        // GENERAL LEDGER PAGINATION
        if (xmlId === 'ks_dynamic_financial_report.ks_df_gl_action') {
            self.ksGetGlLineByPage(offset, account_id).then(function (datas) {
                (datas[2] || []).forEach(function (k) {
                    var curr_id = k.company_currency_id || self.env.company.currency_id[0] || false;
                    var cfg = { currency_id: curr_id, noSymbol: true };
                    k.debit  = self.ksFormatCurrencySign(k.debit || 0,  cfg, (k.debit || 0)  < 0 ? '-' : '');
                    k.credit = self.ksFormatCurrencySign(k.credit || 0, cfg, (k.credit || 0) < 0 ? '-' : '');
                    if (k.balance) {
                        var bal_sfx  = k.balance < 0 ? ' Cr' : ' Dr';
                        k.balance    = self.ksFormatCurrencySign(k.balance, cfg, '') + bal_sfx;
                    } else {
                        k.balance    = self.ksFormatCurrencySign(k.balance || 0, cfg, '');
                    }
                    if (k.initial_balance) {
                        var init_sfx     = k.initial_balance < 0 ? ' Cr' : ' Dr';
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfg, '') + init_sfx;
                    } else {
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance || 0, cfg, '');
                    }
                    if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
                });

                // CLEANUP: Destroy old table and old pagination
                $td.find('.ks_py-mline-table-div, .ks-pagination-wrapper, .ks_py-mline-page').remove();

                // INJECT: Append fresh table
                $td.append(
                    renderToString('ks_df_gl_subsection', {
                        count:                   datas[0],
                        offset:                  datas[1],
                        account_data:            datas[2],
                        ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
                    })
                );

              // Pure HTML String Builder guarantees the buttons are drawn!
                self._ksUpdatePageHighlight($td, page_number, Math.ceil(datas[0] / limit), `data-bs-account-id="${account_id}"`);

                // Remember which page of this account is currently active.
                self.ks_gl_expanded_state[account_id] = page_number;
                self.ksSaveGlExpandState(account_id);

                // Scroll smoothly back to top of the table
                $td[0].scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }
// 2. PARTNER LEDGER PAGINATION
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_pl_action') {
            var actual_partner_id = partner_id || account_id;
            var $container = $td.find('div.collapse'); // Target the collapsible inner container

            self.ksGetPlLinesByPage(offset, actual_partner_id).then(function (datas) {
                (datas[2] || []).forEach(function (k) {
                    // --- ODOO 18 / OWL 2 DICT SANITIZATION ---
                    ['account_name', 'lname', 'move_name', 'partner_name'].forEach(key => {
                        if (typeof k[key] === 'object' && k[key] !== null) {
                            k[key] = k[key].en_US || Object.values(k[key])[0] || '';
                        }
                    });
                    // ------------------------------------------

                    var cfg = { currency_id: k.company_currency_id, noSymbol: true };
                    k.debit          = self.ksFormatCurrencySign(k.debit,          cfg, k.debit          < 0 ? '-' : '');
                    k.credit         = self.ksFormatCurrencySign(k.credit,         cfg, k.credit         < 0 ? '-' : '');
                    k.balance        = self.ksFormatCurrencySign(k.balance,        cfg, k.balance        < 0 ? '-' : '');
                    k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfg, k.initial_balance < 0 ? '-' : '');
                    if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
                });

                // Clear out the old elements cleanly from the container
                $container.find('.ks_py-mline-table-div, .ks-pagination-wrapper, .ks_py-mline-page').remove();

                // Append the next page of transactions inside the container
                $container.append(
                    renderToString('ks_df_sub_pl0', {
                        count:                   datas[0],
                        offset:                  datas[1],
                        account_data:            datas[2],
                        ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
                    })
                );

                // Draw the updated pagination bars inside the container
                self._ksUpdatePageHighlight($container, page_number, Math.ceil(datas[0] / limit), `data-bs-partner-id="${actual_partner_id}"`);
                $td[0].scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }



    // 3. AGED RECEIVABLE / PAYABLE PAGINATION
        else if (xmlId === 'ks_dynamic_financial_report.ks_df_rec_action' || xmlId === 'ks_dynamic_financial_report.ks_df_pay_action') {
            self.ksGetAgedReportDetailedInfo(offset, partner_id).then(function (datas) {
                var count        = datas[0];
                var data_offset  = datas[1];
                var account_data = datas[2];
                var period_list  = datas[3];

                (account_data || []).forEach(function (k) {
                    var cfg = { currency_id: k.company_currency_id, noSymbol: true };
                    ['range_0','range_1','range_2','range_3','range_4','range_5','range_6'].forEach(function (r) {
                        k[r] = self.ksFormatCurrencySign(k[r], cfg, k[r] < 0 ? '-' : '');
                    });
                    if (k.date_maturity) { k.date_maturity = formatDate(parseDate(k.date_maturity)); }
                });

                $containerTd.find('.ks_py-mline-table-div').remove();
                $containerTd.find('ul').after(
                    renderToString('ks_df_sub_receivable0', {
                        count:        count,
                        offset:       data_offset,
                        account_data: account_data,
                        period_list:  period_list,
                    })
                );
                self._ksUpdatePageHighlight($td, page_number, Math.ceil(datas[0] / limit), `data-bs-account-id="${account_id}"`);

                // Scroll smoothly back to top of the table
                $td[0].scrollIntoView({ behavior: 'smooth', block: 'start' });
            });
        }
    }

    /**
     * JS HTML Builder: Generates the Rigid Cage and Pagination Buttons from scratch
     * to prevent DOM detachment bugs.
     */
/**
     * JS HTML Builder: Generates the Rigid Cage and Pagination Buttons from scratch
     * to prevent DOM detachment bugs.
     */
    _ksUpdatePageHighlight($container, currentPage, totalPages, dataAttrHtml) {
        // 1. Completely destroy the old pagination container
        $container.find('.ks-pagination-wrapper, .ks_py-mline-page').remove();

        if (totalPages <= 1) return;

        // 2. Start building the fresh HTML String
        var html = '<div class="ks-pagination-wrapper d-flex justify-content-center align-items-center mt-3 mb-3" style="width: 100%; gap: 15px;">';

        // Prev Button
        var prevDisabled = currentPage === 1 ? 'ks-prev-next-disabled' : '';
        var disabledStyle = 'opacity: 0.5; cursor: not-allowed;';
        html += `
            <a class="ks_py-mline-page ks-prev-next ${prevDisabled}"
               data-bs-page-number="${currentPage - 1}"
               ${dataAttrHtml}
               style="background-color: #f8f9fa; color: #2d5b8c; border: 1px solid #dee2e6; padding: 4px 0; min-width: 90px; text-align: center; border-radius: 4px; display: inline-block; font-weight: bold; margin: 0; ${currentPage === 1 ? disabledStyle : 'cursor: pointer;'}">
               &laquo; Prev
            </a>
        `;

        // The Rigid Cage
        html += '<div class="ks-pagination-numbers d-flex justify-content-center align-items-center" style="width: 380px; gap: 4px;">';

        // Sliding Window Array Math
        var pagesToShow = new Set([1, totalPages, currentPage, currentPage - 1, currentPage + 1, currentPage - 2, currentPage + 2]);
        var prevShown = 0;

        for (var i = 1; i <= totalPages; i++) {
            if (totalPages <= 7 || pagesToShow.has(i)) {
                if (prevShown > 0 && i - prevShown > 1) {
                    html += '<span class="ks-page-ellipsis" style="padding: 4px 8px; color: #666; font-weight: bold; min-width: 24px; text-align: center;">...</span>';
                }
                var isActive = (i === currentPage);
                html += `
                    <a class="ks_py-mline-page"
                       data-bs-page-number="${i}"
                       ${dataAttrHtml}
                       style="background-color: ${isActive ? '#2d5b8c' : '#ffffff'}; color: ${isActive ? '#ffffff' : '#2d5b8c'}; border: 1px solid ${isActive ? '#2d5b8c' : '#dee2e6'}; padding: 4px 0; min-width: 36px; text-align: center; border-radius: 4px; cursor: pointer; font-weight: ${isActive ? 'bold' : '500'}; text-decoration: none; display: inline-block; margin: 0;">
                       ${i}
                    </a>
                `;
                prevShown = i;
            }
        }

        html += '</div>'; // End Rigid Cage

        // Next Button
        var nextDisabled = currentPage === totalPages ? 'ks-prev-next-disabled' : '';
        html += `
            <a class="ks_py-mline-page ks-prev-next ${nextDisabled}"
               data-bs-page-number="${currentPage + 1}"
               ${dataAttrHtml}
               style="background-color: #f8f9fa; color: #2d5b8c; border: 1px solid #dee2e6; padding: 4px 0; min-width: 90px; text-align: center; border-radius: 4px; display: inline-block; font-weight: bold; margin: 0; ${currentPage === totalPages ? disabledStyle : 'cursor: pointer;'}">
               Next &raquo;
            </a>
        `;

        html += '</div>'; // End Wrapper

        // 3. Inject the fresh, perfect HTML back into the DOM
        $container.prepend(html);
        $container.append(html);
    }

    /**
     * Expand a GL account row to show its detailed move lines.
     */
/**
     * Expand a GL account row to show its detailed move lines (INITIAL LOAD).
     */
    ksGetMoveLines(event) {
        event.preventDefault();
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block');

        var self       = this;
        var account_id = $(event.currentTarget).data('bsAccountId');
        var offset     = 0;
        var $td        = $(event.currentTarget).next('tr').find('td');

        if ($td.length === 1) {
            self.ksGetGlLineByPage(offset, account_id).then(function (datas) {
                (datas[2] || []).forEach(function (k) {
                    var curr_id = k.company_currency_id || self.env.company.currency_id[0] || false;
                    var cfg = { currency_id: curr_id, noSymbol: true };
                    k.debit  = self.ksFormatCurrencySign(k.debit || 0,  cfg, (k.debit || 0)  < 0 ? '-' : '');
                    k.credit = self.ksFormatCurrencySign(k.credit || 0, cfg, (k.credit || 0) < 0 ? '-' : '');
                    if (k.balance) {
                        var bal_sfx  = k.balance < 0 ? ' Cr' : ' Dr';
                        k.balance    = self.ksFormatCurrencySign(k.balance, cfg, '') + bal_sfx;
                    } else {
                        k.balance    = self.ksFormatCurrencySign(k.balance || 0, cfg, '');
                    }
                    if (k.initial_balance) {
                        var init_sfx     = k.initial_balance < 0 ? ' Cr' : ' Dr';
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfg, '') + init_sfx;
                    } else {
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance || 0, cfg, '');
                    }
                    if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
                });

                // 1. CLEANUP: Eradicate old tables and XML pagination completely
                $td.find('.ks_py-mline-table-div, .ks-pagination-wrapper, .ks_py-mline-page').remove();

                // 2. INJECT: Forcefully append the fresh table
                $td.append(
                    renderToString('ks_df_gl_subsection', {
                        count:                   datas[0],
                        offset:                  datas[1],
                        account_data:            datas[2],
                        ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
                    })
                );

                // 3. INJECT: Forcefully append the Rigid UI Pagination
              self._ksUpdatePageHighlight($td, 1, Math.ceil(datas[0] / 100), `data-bs-account-id="${account_id}"`);

                self.ks_gl_expanded_state[account_id] = 1;
                self.ksSaveGlExpandState(account_id);
            });
        }
    }

    /**
     * Re-expand any GL accounts (and jump to their saved page) that were
     * open before the user navigated away (e.g. clicked "Move Line" and
     * returned via the breadcrumb). Called once after the base account
     * list has been rendered on mount.
     */
ksRestoreGlExpandState() {
        var self = this;
        if (this.props.action.xml_id !== 'ks_dynamic_financial_report.ks_df_gl_action') { return; }

        var state = this.ks_gl_expanded_state || {};
        var accountIds = Object.keys(state);
        if (!accountIds.length) { return; }

        // Object.keys() sorts integer-like keys numerically, NOT by insertion
        // order — so we can't rely on array order to know which account the
        // user was on most recently. Use the explicit tracked pointer instead,
        // falling back to the last entry in the (still-numerically-sorted) list
        // only if the pointer is missing/stale.
        var scrollTargetId = (
            self.ks_gl_last_active_account !== null &&
            self.ks_gl_last_active_account !== undefined &&
            Object.prototype.hasOwnProperty.call(state, self.ks_gl_last_active_account)
        ) ? String(self.ks_gl_last_active_account) : accountIds[accountIds.length - 1];

        accountIds.forEach(function (accountIdStr) {
            var accountId  = parseInt(accountIdStr, 10);
            var pageNumber = state[accountIdStr] || 1;

            var $headerRow   = $(self.contentRef.el).find('tr[data-bs-account-id="' + accountId + '"]');
            var $collapseRow = $headerRow.next('tr');
            var $td          = $collapseRow.find('td');
            if (!$td.length) { return; }

            $collapseRow.addClass('show');

            self.ksGetGlLineByPage(pageNumber - 1, accountId).then(function (datas) {
                (datas[2] || []).forEach(function (k) {
                    var curr_id = k.company_currency_id || self.env.company.currency_id[0] || false;
                    var cfg = { currency_id: curr_id, noSymbol: true };
                    k.debit  = self.ksFormatCurrencySign(k.debit || 0,  cfg, (k.debit || 0)  < 0 ? '-' : '');
                    k.credit = self.ksFormatCurrencySign(k.credit || 0, cfg, (k.credit || 0) < 0 ? '-' : '');
                    if (k.balance) {
                        var bal_sfx = k.balance < 0 ? ' Cr' : ' Dr';
                        k.balance = self.ksFormatCurrencySign(k.balance, cfg, '') + bal_sfx;
                    } else {
                        k.balance = self.ksFormatCurrencySign(k.balance || 0, cfg, '');
                    }
                    if (k.initial_balance) {
                        var init_sfx = k.initial_balance < 0 ? ' Cr' : ' Dr';
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfg, '') + init_sfx;
                    } else {
                        k.initial_balance = self.ksFormatCurrencySign(k.initial_balance || 0, cfg, '');
                    }
                    if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
                });

                $td.find('.ks_py-mline-table-div, .ks-pagination-wrapper, .ks_py-mline-page').remove();
                $td.append(
                    renderToString('ks_df_gl_subsection', {
                        count:                   datas[0],
                        offset:                  datas[1],
                        account_data:            datas[2],
                        ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
                    })
                );
                self._ksUpdatePageHighlight($td, pageNumber, Math.ceil(datas[0] / 100), `data-bs-account-id="${accountId}"`);

                // Only scroll to the account the user was actually last on —
                // not every restored account.
                if (accountIdStr === scrollTargetId) {
                    $td[0].scrollIntoView({ behavior: 'auto', block: 'start' });
                }
            });
        });
    }    /**
     * Expand a Partner Ledger row.
     */
/**
 * Expand a Partner Ledger row.
 */

/**
 * Expand a Partner Ledger row and pull all transactions directly without pagination.
 */
ksGetPlMoveLines(event) {
    event.preventDefault();
    $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block');

    var self = this;
    var partner_id = $(event.currentTarget).data('bsAccountId');
    var $tr_next = $(event.currentTarget).next('tr');
    var $container = $tr_next.find('.ks_partner_lines_container');

    if (partner_id) {
        // Clear old contents to handle re-clicks cleanly
        $container.empty();

        // Pass this.ks_report_id as the first element in the args array to avoid IndexError
        this.orm.call(
            this.ks_dyn_fin_model,
            'ks_build_detailed_move_lines',
            [this.ks_report_id],
            {
                offset: 0,
                partner: partner_id,
                ks_df_informations: this.ks_df_report_opt,
                fetch_range: 1000000 // Large number tells python to skip paging limits
            }
        ).then(function (datas) {
            (datas[2] || []).forEach(function (k) {
                // Odoo 18 JSONB Translation Dictionary Filter
                ['account_name', 'lname', 'move_name', 'partner_name'].forEach(key => {
                    if (typeof k[key] === 'object' && k[key] !== null) {
                        k[key] = k[key].en_US || Object.values(k[key])[0] || '';
                    }
                });

                var cfg = { currency_id: k.company_currency_id, noSymbol: true };
                k.debit          = self.ksFormatCurrencySign(k.debit,          cfg, k.debit          < 0 ? '-' : '');
                k.credit         = self.ksFormatCurrencySign(k.credit,         cfg, k.credit         < 0 ? '-' : '');
                k.balance        = self.ksFormatCurrencySign(k.balance,        cfg, k.balance        < 0 ? '-' : '');
                k.initial_balance = self.ksFormatCurrencySign(k.initial_balance, cfg, k.initial_balance < 0 ? '-' : '');
                if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
            });

            // Inject the sub-table template layout cleanly
            $container.append(
                renderToString('ks_df_sub_pl0', {
                    count:                   datas[0],
                    offset:                  datas[1],
                    account_data:            datas[2],
                    ks_enable_ledger_in_bal: self.ks_enable_ledger_in_bal,
                })
            );
        });
    }
}

    /**
     * Expand an Aged (Receivable/Payable) partner row.
     */
    ksGetAgedLinesInfo(event) {
        event.preventDefault();
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block');

        var self       = this;
        var partner_id = $(event.currentTarget).data('bsPartnerId');
        var offset     = 0;
        var td         = $(event.currentTarget).next('tr').find('td');

        if (td.length === 1) {
            self.ksGetAgedReportDetailedInfo(offset, partner_id).then(function (datas) {
                var count        = datas[0];
                var data_offset  = datas[1];
                var account_data = datas[2];
                var period_list  = datas[3];

                (account_data || []).forEach(function (k) {
                    var cfg = { currency_id: k.company_currency_id, noSymbol: true };
                    ['range_0','range_1','range_2','range_3','range_4','range_5','range_6'].forEach(function (r) {
                        k[r] = self.ksFormatCurrencySign(k[r], cfg, k[r] < 0 ? '-' : '');
                    });
                    if (k.date_maturity) { k.date_maturity = formatDate(parseDate(k.date_maturity)); }
                });

                $(event.currentTarget).next('tr').find('td .ks_py-mline-table-div').remove();
                $(event.currentTarget).next('tr').find('td ul').after(
                    renderToString('ks_df_sub_receivable0', {
                        count:        count,
                        offset:       data_offset,
                        account_data: account_data,
                        period_list:  period_list,
                    })
                );
                $(event.currentTarget).next('tr').find('td ul li:first a').css({
                    'background-color': '#00ede8',
                    'font-weight':      'bold',
                });

                // Pure JS DOM Builder
                self._ksUpdatePageHighlight($(event.currentTarget).next('tr').find('td'), 1, Math.ceil(count / 100), `data-bs-partner-id="${partner_id}"`);
            });
        }
    }
    /**
     * Fetch detailed aging lines for one partner.
     * @param {number} offset
     * @param {number} partner_id
     */
    ksGetAgedReportDetailedInfo(offset, partner_id) {
        return this.orm.call(
            this.ks_dyn_fin_model,
            'ks_process_aging_data',
            [this.ks_report_id, this.ks_df_report_opt, offset, partner_id]
        );
    }

    /**
     * Expand an Aged (Receivable/Payable) partner row.
     * Triggered by clicking .ks_pr-py-mline.
     */
    ksGetAgedLinesInfo(event) {
        event.preventDefault();
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block');

        var self       = this;
        var partner_id = $(event.currentTarget).data('bsPartnerId');
        var offset     = 0;
        var td         = $(event.currentTarget).next('tr').find('td');

        if (td.length === 1) {
            self.ksGetAgedReportDetailedInfo(offset, partner_id).then(function (datas) {
                var count        = datas[0];
                var data_offset  = datas[1];
                var account_data = datas[2];
                var period_list  = datas[3];

                (account_data || []).forEach(function (k) {
                    var cfg = { currency_id: k.company_currency_id, noSymbol: true };
                    ['range_0','range_1','range_2','range_3','range_4','range_5','range_6'].forEach(function (r) {
                        k[r] = self.ksFormatCurrencySign(k[r], cfg, k[r] < 0 ? '-' : '');
                    });
                    if (k.date_maturity) { k.date_maturity = formatDate(parseDate(k.date_maturity)); }
                });

                $(event.currentTarget).next('tr').find('td .ks_py-mline-table-div').remove();
                $(event.currentTarget).next('tr').find('td ul').after(
                    renderToString('ks_df_sub_receivable0', {
                        count:        count,
                        offset:       data_offset,
                        account_data: account_data,
                        period_list:  period_list,
                    })
                );
                $(event.currentTarget).next('tr').find('td ul li:first a').css({
                    'background-color': '#00ede8',
                    'font-weight':      'bold',
                });
            });
        }
    }

    /**
     * Fetch detailed lines for one journal in Consolidate Journals report.
     * @param {number} offset
     * @param {number} ks_journal_id
     */
    ksGetConsolidateLinesByPage(offset, ks_journal_id) {
        return this.orm.call(
            this.ks_dyn_fin_model,
            'ks_consolidate_journals_details',
            [this.ks_report_id, offset, ks_journal_id, this.ks_df_report_opt]
        );
    }

    /**
     * Expand a Consolidate Journals row.
     * Triggered by clicking .ks_cj-py-mline.
     */
    ksGetConsolidateInfo(event) {
        event.preventDefault();
        $(this.rootRef.el).find('.o_filter_menu').removeClass('ks_d_block');

        var self          = this;
        var ks_journal_id = $(event.currentTarget).data('bsJournalId');
        var offset        = 0;
        var td            = $(event.currentTarget).next('tr').find('td');

        if (td.length === 1) {
            self.ksGetConsolidateLinesByPage(offset, ks_journal_id).then(function (datas) {
                var data_offset  = datas[0];
                var account_data = datas[1];
                (account_data || []).forEach(function (k) {
                    var cfg  = { currency_id: k.company_currency_id, noSymbol: true };
                    k.debit  = self.ksFormatCurrencySign(k.debit,  cfg, k.debit  < 0 ? '-' : '');
                    k.credit = self.ksFormatCurrencySign(k.credit, cfg, k.credit < 0 ? '-' : '');
                    k.balance= self.ksFormatCurrencySign(k.balance, cfg, k.balance< 0 ? '-' : '');
                    if (k.ldate) { k.ldate = formatDate(parseDate(k.ldate)); }
                });
                $(event.currentTarget).next('tr').find('td .ks_py-mline-table-div').remove();
                $(event.currentTarget).next('tr').find('td ul').after(
                    renderToString('ks_df_cj_subsection', {
                        offset:       data_offset,
                        account_data: account_data,
                    })
                );
                $(event.currentTarget).next('tr').find('td ul li:first a').css({
                    'background-color': '#00ede8',
                    'font-weight':      'bold',
                });
            });
        }
    }

    // ── Print / export / email ───────────────────────────────────────────────

    /**
     * Print the report as PDF.
     * Triggers .ks_report_pdf click.
     */
    ksReportPrintPdf(/* e */) {
        var self = this;
        this.orm.call(
            this.ks_dyn_fin_model,
            'ks_get_dynamic_fin_info',
            [this.ks_report_id, this.ks_df_report_opt],
            { context: this.ks_df_context }
        ).then(function (data) {
            var report_name = self.ksGetReportName();
            var action      = self.ksGetReportAction(report_name, data);
            return self.actionService.doAction(action);
        });
    }

    /**
     * Return the QWeb report XML ID for the current action.
     */
    ksGetReportName() {
        var xml_id = this.props.action.xml_id;
        var map = {
            'ks_dynamic_financial_report.ks_df_tb_action':          'ks_dynamic_financial_report.ks_account_report_trial_balance',
            'ks_dynamic_financial_report.ks_df_gl_action':          'ks_dynamic_financial_report.ks_dynamic_financial_general_ledger',
            'ks_dynamic_financial_report.ks_df_pl_action':          'ks_dynamic_financial_report.ks_dynamic_financial_partner_ledger',
            'ks_dynamic_financial_report.ks_df_rec_action':         'ks_dynamic_financial_report.ks_dynamic_financial_age_receivable',
            'ks_dynamic_financial_report.ks_df_pay_action':         'ks_dynamic_financial_report.ks_dynamic_financial_age_payable',
            'ks_dynamic_financial_report.ks_df_cj_action':          'ks_dynamic_financial_report.ks_dynamic_financial_consolidate_journal',
            'ks_dynamic_financial_report.ks_df_tax_report_action':  'ks_dynamic_financial_report.ks_dynamic_financial_tax_report',
            'ks_dynamic_financial_report.ks_df_es_action':          'ks_dynamic_financial_report.ks_df_executive_summary',
        };
        return map[xml_id] || 'ks_dynamic_financial_report.ks_account_report_lines';
    }

    /**
     * Build the ir.actions.report action descriptor for PDF printing.
     * @param {string} report_name
     * @param {Object} data         – raw server response from ks_get_dynamic_fin_info
     */
    ksGetReportAction(report_name, data) {
        var fmt = "yyyy-MM-dd";
        if (data.ks_df_informations.date.ks_end_date) {
            data.ks_df_informations.date.ks_end_date =
                DateTime.fromISO(data.ks_df_informations.date.ks_end_date).toFormat(fmt);
        }
        if (data.ks_df_informations.date.ks_start_date) {
            data.ks_df_informations.date.ks_start_date =
                DateTime.fromISO(data.ks_df_informations.date.ks_start_date).toFormat(fmt);
        }
        if (data['ks_df_informations']['ks_differ']['ks_intervals'].length !== 0) {
            data['ks_df_informations']['ks_differ']['ks_end_date'] =
                DateTime.fromISO(data['ks_df_informations']['ks_differ']['ks_end_date']).toFormat(fmt);
            data['ks_df_informations']['ks_differ']['ks_start_date'] =
                DateTime.fromISO(data['ks_df_informations']['ks_differ']['ks_start_date']).toFormat(fmt);
        }
        return {
            type:         'ir.actions.report',
            report_type:  'qweb-pdf',
            report_name:  report_name,
            report_file:  report_name,
            data:         { js_data: data },
            context: {
                active_model: this.ks_dyn_fin_model,
                landscape:    1,
                from_js:      true,
            },
            display_name: this.props.action.name,
        };
    }

    /**
     * Return the server action XML ID used when sending the report by email.
     */
    ksGetReportActionName() {
        var xml_id = this.props.action.xml_id;
        var map = {
            'ks_dynamic_financial_report.ks_df_tb_action':          'ks_dynamic_financial_report.ks_dynamic_financial_trial_bal_action',
            'ks_dynamic_financial_report.ks_df_gl_action':          'ks_dynamic_financial_report.ks_dynamic_financial_gel_bal_action',
            'ks_dynamic_financial_report.ks_df_pl_action':          'ks_dynamic_financial_report.ks_dynamic_financial_partner_led_action',
            'ks_dynamic_financial_report.ks_df_rec_action':         'ks_dynamic_financial_report.ks_dynamic_financial_age_rec_action',
            'ks_dynamic_financial_report.ks_df_pay_action':         'ks_dynamic_financial_report.ks_dynamic_financial_age_pay_action',
            'ks_dynamic_financial_report.ks_df_cj_action':          'ks_dynamic_financial_report.ks_dynamic_financial_cons_journal_action',
            'ks_dynamic_financial_report.ks_df_tax_report_action':  'ks_dynamic_financial_report.ks_dynamic_financial_tax_action',
            'ks_dynamic_financial_report.ks_df_es_action':          'ks_dynamic_financial_report.ks_dynamic_financial_executive_action',
        };
        return map[xml_id] || 'ks_dynamic_financial_report.ks_dynamic_financial_report_action';
    }

    /**
     * Export the report as XLSX.
     * Triggers .ks_report_xlsx click.
     */
    ksPrintReportXlsx(/* e */) {
        var self = this;
        this.orm.call(
            this.ks_dyn_fin_model,
            'ks_print_xlsx',
            [this.ks_report_id, this.ks_df_report_opt],
            { context: this.ks_df_context }
        ).then(function (action) {
            return self.actionService.doAction(action);
        });
    }

    /**
     * Send the report by email.
     * Triggers .ks_send_email click.
     */
    ksReportSendEmail(e) {
        e.preventDefault();
        var self = this;
        this.orm.call(
            this.ks_dyn_fin_model,
            'ks_get_dynamic_fin_info',
            [this.ks_report_id, this.ks_df_report_opt],
            { context: this.ks_df_context }
        ).then(function (data) {
            var ks_report_action = self.ksGetReportActionName();
            self.orm.call(
                self.ks_dyn_fin_model,
                'ks_action_send_email',
                [self.ks_report_id, data, ks_report_action],
                { context: data['context'] }
            );
        });
    }

    /**
     * Handle [action] anchor clicks (journal items, move-line drill-down, etc.).
     * Triggers generic [action] click delegated from rootRef.
     */
/**
     * Handle [action] anchor clicks (journal items, move-line drill-down, etc.).
     * Triggers generic [action] click delegated from rootRef.
     */
    ksGetAction(e) {
        e.preventDefault(); // <--- FIX: Stops the browser from resetting the action stack
        e.stopPropagation();

        var self      = this;
        var action    = $(e.target).attr('action');
        var moveId    = $(e.target).parents('td').data('bsMoveId');
        var accountId = $(e.target).closest('a').attr('data-bs-account-id');
        if (!accountId) {
            accountId = $(e.target).parents('td').data('bsAccountId');
        }
        var params    = $(e.target).data();
        params.accountId = parseInt(accountId) || 0;
        if (moveId) { params.bsMoveId = moveId; }

        var context = Object.assign({}, this.ks_df_context, params.actionContext || {}, {
            active_id: accountId || moveId,
        });

        // Strip actionContext from params before sending to server
        const { actionContext, ...restParams } = params;
        params = restParams;

        if (action) {
            return this.orm.call(
                this.ks_dyn_fin_model,
                action,
                [this.ks_report_id, this.ks_df_report_opt, params],
                { context: context }
            ).then(function (result) {
                return self.actionService.doAction(result);
            });
        }
    }

    // ── Onchange / partner filter ────────────────────────────────────────────

    /**
     * Handle Many2Many partner / analytic tag changes.
     * Mirrors legacy ksPerformOnchange().
     */
    ksPerformOnchange(ev) {
        var self = this;
        self.ks_df_report_opt.ks_partner_ids  = ev.data.ks_partner_ids;
        self.ks_df_report_opt.analytic_tags   = ev.data.ks_analytic_tag_ids;
        return self.ksReloadReport().then(function () {
            self.$ks_searchview_buttons.find('.ks_df_partner_filter').trigger('click');
            self.$ks_searchview_buttons.find('.ks_df_analytic_filter').trigger('click');
        });
    }

    // ── Search-view / filter panel ───────────────────────────────────────────

    /**
     * Render and wire up all the dynamic filter buttons injected by the server
     * into $ks_searchview_buttons.
     * Preserves every filter behaviour from the Odoo 16 version.
     */
    ksRenderSearchViewButtons() {
        var self = this;

        // ── Date picker initialisation ────────────────────────────────────
//        var $datetimepickers = this.$ks_searchview_buttons.find('.js_account_reports_datetimepicker');
//        if ($.fn.datetimepicker) {
//            var dtOptions = {
//                locale: luxon.Settings.defaultLocale,
//                format: 'L',
//                icons: { date: 'fa fa-calendar' },
//            };
//            $datetimepickers.each(function () {
//                var defaultValue = $(this).data('bsDefaultValue');
//                $(this).datetimepicker(dtOptions);
//                if (defaultValue) {
//                    $(this).find('input').val(DateTime.fromISO(defaultValue).toFormat('L'));
//                }
//            });
//        }

        // Format any raw ISO dates displayed in the filter panel
this.$ks_searchview_buttons.find('.js_format_date').each(function () {
    // 1. Use .text().trim() to safely remove any accidental XML spaces/newlines
    var date_value = $(this).text().trim();

    if (date_value) {
        // 2. Parse using Luxon
        var dt = luxon.DateTime.fromISO(date_value);

        // 3. If valid, format it nicely. If invalid, leave it alone!
        if (dt.isValid) {
            $(this).text(dt.toLocaleString(luxon.DateTime.DATE_MED));
        }
    }
});


        // Foldable filter groups

        this.$ks_searchview_buttons.find('.js_foldable_trigger').click(function (event) {
    // 1. Add these two lines to stop the dropdown from closing
    event.preventDefault();
    event.stopPropagation();

    $(this).toggleClass('o_closed_menu o_open_menu');
    self.$ks_searchview_buttons
        .find('.o_foldable_menu[data-bs-filter="' + $(this).data('bsFilter') + '"]')
        .toggleClass('o_closed_menu');
});

// 2. Add this block right below it to protect the calendar inputs
this.$ks_searchview_buttons.find('.o_foldable_menu').click(function (event) {
    event.stopPropagation(); // Keeps menu open when interacting with the date fields
});

//        this.$ks_searchview_buttons.find('.js_foldable_trigger').click(function (event) {
//            $(this).toggleClass('o_closed_menu o_open_menu');
//            self.$ks_searchview_buttons
//                .find('.o_foldable_menu[data-bs-filter="' + $(this).data('bsFilter') + '"]')
//                .toggleClass('o_closed_menu');
//        });

        // Pre-select filters matching the current report options
        Object.values(self.ks_df_report_opt).forEach(k => {
            if (k !== null && k.ks_filter !== undefined) {
                self.$ks_searchview_buttons.find('[data-bs-filter="' + k.ks_filter + '"]').addClass('selected');
            } else if (k !== null && k.ks_differentiate_filter !== undefined) {
                self.$ks_searchview_buttons.find('[data-bs-filter="' + k.ks_differentiate_filter + '"]').addClass('selected');
            }
        });

        // Boolean filters (posted entries, reconciled, etc.)
        this.$ks_searchview_buttons.find('.js_account_report_bool_filter').each(function () {
            $(this).toggleClass('selected', !!self.ks_df_report_opt[$(this).data('bsFilter')]);
        });

        // Choice filters (journals, accounts, account types)
        this.$ks_searchview_buttons.find('.js_account_report_choice_filter').each(function () {
            var filterVal = $(this).data('bsFilter');
            var idVal     = $(this).data('bsId');
            var selected  = (self.ks_df_report_opt[filterVal] || [])
                .filter(el => '' + el.id === '' + idVal && el.selected === true).length > 0;
            $(this).toggleClass('selected', selected);
        });

        // Group choice filters
        $('.js_account_report_group_choice_filter', this.$ks_searchview_buttons).each(function (i, el) {
            var $el = $(el);
            var ids = $el.data('bsMemberIds');
            var everySelected = (self.ks_df_report_opt[$el.data('bsFilter')] || []).every(member => {
                if (typeof member.id === 'number') {
                    return member.selected === (ids.indexOf(member.id) > -1);
                }
                return true;
            });
            $el.toggleClass('selected', everySelected);
        });

        // One-choice filters (single radio-style selection)
        this.$ks_searchview_buttons.find('.js_account_reports_one_choice_filter').each(function () {
            $(this).toggleClass('selected', '' + self.ks_df_report_opt[$(this).data('bsFilter')] === '' + $(this).data('bsId'));
        });

        // ── Date filter click ─────────────────────────────────────────────
this.$ks_searchview_buttons.find('.js_account_report_date_filter').click(function (event) {
    self.ks_df_context.ks_option_enable       = false;
    self.ks_df_context.ks_journal_enable      = false;
    self.ks_df_context.ks_account_enable      = false;
    self.ks_df_context.ks_account_both_enable = false;
    self.ks_df_report_opt.date.ks_filter = $(this).data('bsFilter');

    var error = false;
    if ($(this).data('bsFilter') === 'custom') {
        var $start = self.$ks_searchview_buttons.find('input[name="ks_start_date"]');
        var $end   = self.$ks_searchview_buttons.find('input[name="ks_end_date"]');

        if ($start.length > 0) {
            error = ($start.val() === '' || $end.val() === '');
            self.ks_df_report_opt.date.ks_start_date = $start.val() || false;
            self.ks_df_report_opt.date.ks_end_date   = $end.val() || false;
        } else {
            error = ($end.val() === '');
            self.ks_df_report_opt.date.ks_end_date = $end.val() || false;
        }
    }

    if (error) {
        self.dialogService.add(AlertDialog, { title: _t('Odoo Warning'), body: _t('Date cannot be empty.') });
    } else {
        self.ksReloadReport();
    }
});


        // ── Partner-report date filter click ──────────────────────────────
        this.$ks_searchview_buttons.find('.ks_dynamic_report_base_partner_filter').click(function (event) {
            self.ks_df_report_opt.date.ks_filter = $(this).data('bsFilter');
            var error = false;
            if ($(this).data('bsFilter') === 'custom') {
                var $start = self.$ks_searchview_buttons.find('input[name="ks_start_date"]');
var $end   = self.$ks_searchview_buttons.find('input[name="ks_end_date"]');
                if ($start.length > 0) {
                    error = ($start.val() === '' || $end.val() === '');
                    self.ks_df_report_opt.date.ks_start_date = $start.val();
                    self.ks_df_report_opt.date.ks_end_date   = $end.val();
                } else {
                    error = ($end.val() === '');
                    self.ks_df_report_opt.date.ks_end_date = $end.val();
                }
            }
            if (error) {
                self.dialogService.add(AlertDialog, { title: _t('Odoo Warning'), body: _t('Date cannot be empty.') });
            } else {
                self.ksReloadReport();
            }
        });

        // ── Boolean filter click ──────────────────────────────────────────
        this.$ks_searchview_buttons.find('.js_account_report_bool_filter').click(function (event) {
        event.preventDefault(); // <--- ADD THIS LINE TO STOP JUMPING
            var option_value = $(this).data('bsFilter');
            self.ks_df_context.ks_option_enable       = false;
            self.ks_df_context.ks_journal_enable      = false;
            self.ks_df_context.ks_account_enable      = false;
            self.ks_df_context.ks_account_both_enable = false;

            var ks_options_enable = !$(event.currentTarget).hasClass('selected');
            var ks_temp_arr       = [];
            var ks_options        = $(event.currentTarget).parent().find('a');
            for (var i = 0; i < ks_options.length; i++) {
                if (ks_options[i].dataset.filter !== option_value) {
                    ks_temp_arr.push($(ks_options[i]).hasClass('selected'));
                }
            }
            self.ks_df_context.ks_option_enable =
                (ks_temp_arr.indexOf(true) !== -1 || ks_options_enable);

            if (option_value === 'ks_comparison_range') {
                var change = { ks_comparison_range: !self.ks_df_report_opt[option_value] };
                return self.orm.call(
                    self.ks_dyn_fin_model,
                    'write',
                    [self.ks_report_id, change]
                ).then(function () {
                    return self.orm.call(self.ks_dyn_fin_model, 'ks_reload_page', []);
                }).then(function (action) {
                    self.actionService.doAction(action);
                });
            } else {
                self.ks_df_report_opt[option_value] = !self.ks_df_report_opt[option_value];
                self.ksReloadReport();
            }
        });

        // ── Group-choice filter click ─────────────────────────────────────
        $('.js_account_report_group_choice_filter', this.$ks_searchview_buttons).click(function () {
            var option_value      = $(this).data('bsFilter');
            var option_member_ids = $(this).data('bsMemberIds') || [];
            var is_selected       = $(this).hasClass('selected');
            (self.ks_df_report_opt[option_value] || []).forEach(el => {
                el.selected = !is_selected && (option_member_ids.indexOf(Number(el.id)) > -1);
            });
            self.ksReloadReport();
        });

        // ── Choice filter click (journals, accounts, account_type) ────────
        this.$ks_searchview_buttons.find('.js_account_report_choice_filter').click(function (event) {
        event.preventDefault(); // <--- ADD THIS LINE TO STOP JUMPING
            self.ks_df_context.ks_journal_enable      = false;
            self.ks_df_context.ks_account_enable      = false;
            self.ks_df_context.ks_account_both_enable = false;
            self.ks_df_context.ks_option_enable       = false;

            var option_value     = $(this).data('bsFilter');
            var option_id        = $(this).data('bsId');
            var ks_options_enable = !$(event.currentTarget).hasClass('selected');
            var ks_temp_arr      = [];
            var ks_options       = $(event.currentTarget).parent().find('a');

            for (var i = 0; i < ks_options.length; i++) {
                if (parseInt(ks_options[i].dataset.bsId) !== option_id) {
                    ks_temp_arr.push($(ks_options[i]).hasClass('selected'));
                }
            }

            if (option_value === 'account') {
                if (ks_temp_arr.indexOf(true) !== -1 || ks_options_enable) {
                    self.ks_df_context.ks_account_enable = true;
                }
            }
            if (option_value === 'journals') {
                if (ks_temp_arr.indexOf(true) !== -1 || ks_options_enable) {
                    self.ks_df_context.ks_journal_enable = true;
                }
            }
            if (option_value === 'account_type') {
                if (ks_temp_arr.indexOf(true) !== -1 || ks_options_enable) {
                    self.ks_df_context.ks_account_both_enable = true;
                }
            }

            (self.ks_df_report_opt[option_value] || [])
                .filter(el => '' + el.id === '' + option_id)
                .forEach(el => {
                    if (el.selected === undefined || el.selected === null) { el.selected = false; }
                    el.selected = !el.selected;
                });

            if (self.ks_df_report_opt['ir_filters']) {
                self.ks_df_report_opt['ir_filters'].forEach(el => { el.selected = false; });
            }
            self.ksReloadReport();
        });

        // ── Currency rate handler ─────────────────────────────────────────
        var rate_handler = function (event) {
            var option_value = $(this).data('bsFilter');
            if (option_value === 'current_currency') {
                delete self.ks_df_report_opt.currency_rates;
            } else if (option_value === 'custom_currency') {
                $('input.js_account_report_custom_currency_input').each(function () {
                    self.ks_df_report_opt.currency_rates[this.name].rate = this.value;
                });
            }
            self.ksReloadReport();
        };
        $(document).off('click.ks_custom_currency').on('click.ks_custom_currency', '.js_account_report_custom_currency', rate_handler);
        this.$ks_searchview_buttons.find('.js_account_report_custom_currency').click(rate_handler);

        // ── One-choice filter click ───────────────────────────────────────
        this.$ks_searchview_buttons.find('.js_account_reports_one_choice_filter').click(function (event) {
            self.ks_df_report_opt[$(this).data('bsFilter')] = $(this).data('bsId');
            self.ksReloadReport();
        });

        // ── Comparison / differentiation filter click ─────────────────────
this.$ks_searchview_buttons.find('.js_account_report_date_cmp_filter').click(function (event) {
    self.ks_df_context.ks_option_enable       = false;
    self.ks_df_context.ks_journal_enable      = false;
    self.ks_df_context.ks_account_enable      = false;
    self.ks_df_context.ks_account_both_enable = false;

    self.ks_df_report_opt.ks_differ.ks_differentiate_filter = $(this).data('bsFilter');
    if (self.ks_df_report_opt.ks_differ.ks_differentiate_filter === 'no_differentiation') {
        self.ks_df_report_opt.ks_diff_filter.ks_diff_filter_enablity      = false;
        self.ks_df_report_opt.ks_diff_filter.ks_debit_credit_visibility   = true;
    } else {
        self.ks_df_report_opt.ks_diff_filter.ks_diff_filter_enablity      = true;
        self.ks_df_report_opt.ks_diff_filter.ks_debit_credit_visibility   = false;
    }

    var error          = false;
    var number_period  = $(this).parent().find('input[name="periods_number"]');
    self.ks_df_report_opt.ks_differ.ks_no_of_interval =
        (number_period.length > 0) ? parseInt(number_period.val()) : 1;

    if ($(this).data('bsFilter') === 'custom') {
        // FIX: Using comparison input names instead of the main report dates
        var $start = self.$ks_searchview_buttons.find('input[name="date_from_cmp"]');
        var $end   = self.$ks_searchview_buttons.find('input[name="date_to_cmp"]');

        if ($start.length > 0) {
            error = ($start.val() === '' || $end.val() === '');
            self.ks_df_report_opt.ks_differ.ks_start_date = $start.val() || false;
            self.ks_df_report_opt.ks_differ.ks_end_date   = $end.val() || false;
        } else {
            error = ($end.val() === '');
            self.ks_df_report_opt.ks_differ.ks_end_date = $end.val() || false;
        }
    }

    if (error) {
        self.dialogService.add(AlertDialog, { title: _t('Odoo Warning'), body: _t('Date cannot be empty.') });
    } else {
        self.ksReloadReport();
    }
});

        // ── Many2Many partner filter ──────────────────────────────────────
        if (this.ks_df_report_opt.ks_partner) {
            if (!this.ksMany2Many) {
                var fields = {};
                if ('ks_partner_ids' in this.ks_df_report_opt) {
                    fields['ks_partner_ids'] = {
                        label:     _t('Partners'),
                        modelName: 'res.partner',
                        value:     this.ks_df_report_opt.ks_partner_ids.map(Number),
                    };
                }
                if (Object.keys(fields).length > 0) {
                    this.ksMany2Many = new ksMany2ManyWidget(this, fields);
                    this.ksMany2Many.start().then(() => {
                        this.ksMany2Many.appendTo(
                            this.$ks_searchview_buttons.find('.js_account_partner_m2m')
                        );
                    });
                }
            } else {
                this.$ks_searchview_buttons.find('.js_account_partner_m2m')
                    .append(this.ksMany2Many.$el);
            }
        }

        // ── Account filter panel ──────────────────────────────────────────
        this._initAccountFilter();

        // ── FIX: Convert backend 'ks_d_block' to Bootstrap 5 native 'show' class ──
        // This ensures Bootstrap knows the dropdown is already open so the toggler closes it immediately.
// ── FIX: Convert backend 'ks_d_block' to Bootstrap 5 native 'show' class ──
        this.$ks_searchview_buttons.find('.ks_d_block').each(function () {
            $(this).removeClass('ks_d_block').addClass('show');
            $(this).siblings('.dropdown-toggle').addClass('show').attr('aria-expanded', 'true');

            // FORCE the menu to drop downwards (bypassing Popper.js upward flip)
            $(this).css({
                'position': 'absolute',
                'top': '100%',
                'bottom': 'auto',
                'left': '0',
                'transform': 'translateY(5px)'
            });
        });
    }

    // ── Account filter helpers ───────────────────────────────────────────────

    /**
     * Wire up the custom account-search dropdown filter.
     * Preserves the exact select / de-select / apply UX from Odoo 16.
     */
    _initAccountFilter() {
        var self = this;

        this.$ks_searchview_buttons
            .off('click.ks_account_filter', '.ks-account-item')
            .on('click.ks_account_filter',  '.ks-account-item', function (e) {
                e.preventDefault();
                e.stopPropagation();
                var $item     = $(this);
                var accountId = parseInt($item.data('account-id'));
                var isSelected= $item.hasClass('ks-selected');
                var account   = (self.ks_df_report_opt['account'] || []).find(acc => acc.id === accountId);
                if (account) {
                    account.selected = !isSelected;
                    self._updateAccountItemUI($item, account.selected);
                }
                return false;
            });

        this.$ks_searchview_buttons
            .off('click.ks_apply_filter', '.ks-apply-account-filter')
            .on('click.ks_apply_filter',  '.ks-apply-account-filter', function (e) {
                e.preventDefault();
                e.stopPropagation();
                $(this).closest('.dropdown-menu').removeClass('show');
                self.ksReloadReport();
                return false;
            });

        this.$ks_searchview_buttons.on('click', '.ks-account-filter', function (e) {
            e.stopPropagation();
        });

        this._updateSelectedAccountsCount();
    }

    /**
     * Move an account item between the "selected" and "available" lists and
     * update the checkmark icon.
     */
    _updateAccountItemUI($item, isSelected) {
        var $container    = $item.closest('.ks-account-filter');
        var $selectedList = $container.find('.selected-accounts-list');
        var $availList    = $container.find('.available-accounts-list');
        var $selHeader    = $container.find('.selected-accounts-header');
        var $selDivider   = $container.find('.selected-accounts-divider');

        if (isSelected) {
            $item.addClass('ks-selected');
            if ($item.find('.fa-check').length === 0) {
                $item.prepend('<span class="fa fa-check text-success me-2"></span>');
            }
            $selectedList.append($item);
        } else {
            $item.removeClass('ks-selected');
            $item.find('.fa-check').remove();
            $availList.append($item);
        }

        this._updateSelectedAccountsCount();

        var selectedCount = $selectedList.children().length;
        if (selectedCount > 0) {
            $selHeader.removeClass('d-none');
            $selDivider.removeClass('d-none');
        } else {
            $selHeader.addClass('d-none');
            $selDivider.addClass('d-none');
        }
    }

    /** Update the badge showing how many accounts are currently selected. */
    _updateSelectedAccountsCount() {
        var selectedCount = (this.ks_df_report_opt['account'] || [])
            .filter(acc => acc.selected === true).length;
        var $badge = this.$ks_searchview_buttons.find('.selected-accounts-badge');
        if (selectedCount > 0) {
            $badge.removeClass('d-none').text(selectedCount);
        } else {
            $badge.addClass('d-none');
        }
    }

    // ── Opposite Accounts (Corresponding Accounts) observer ─────────────────

    /**
     * Start a MutationObserver that watches for GL rows whose "corresponding
     * accounts" cell is still showing "Loading…" and fetches the real data.
     * Mirrors the legacy $(document).ready() + ksObserver pattern.
     */
    _ksStartOppositeAccountsObserver() {
        var self = this;
        if (this._ksObserver) { return; }       // already running

        this._ksObserver = new MutationObserver(function (mutations) {
            for (var i = 0; i < mutations.length; i++) {
                if (mutations[i].addedNodes.length) {
                    var $pending = $(self.rootRef.el || document.body)
                        .find('.all-accounts-cell:contains("Loading...")');
                    if ($pending.length > 0) {
                        self._ksFetchOppositeAccounts($pending);
                        break;
                    }
                }
            }
        });

        var observeRoot = this.rootRef.el || document.body;
        this._ksObserver.observe(observeRoot, { childList: true, subtree: true });
    }

    /**
     * Fetch corresponding (opposite-side) accounts for GL move lines whose
     * cell is still in a "Loading…" state, then populate those cells.
     *
     * Uses the Odoo 18 rpc() helper (from @web/core/network/rpc) which POSTs
     * to /web/dataset/call_kw exactly like the legacy rpc() call did.
     *
     * @param {jQuery} $targetCells  – jQuery selection of .all-accounts-cell elements
     */
    async _ksFetchOppositeAccounts($targetCells) {
        if (!$targetCells || $targetCells.length === 0) { return; }
        $targetCells.text('…');

        var moveIds = [];
        var rowMap  = [];

        $targetCells.each(function () {
            var $row      = $(this).closest('tr');
            var moveId    = $row.data('move-id');
            var accountId = $row.data('account-id');
            if (moveId) {
                moveIds.push(moveId);
                rowMap.push({ $cell: $(this), moveId: moveId, accountId: accountId });
            }
        });

        if (moveIds.length === 0) { return; }

        try {
            // Odoo 18: rpc() from @web/core/network/rpc replaces the old JSON-RPC helper
            var lines = await rpc('/web/dataset/call_kw', {
                model:  'account.move.line',
                method: 'search_read',
                args:   [[['move_id', 'in', moveIds]], ['move_id', 'account_id', 'debit', 'credit']],
                kwargs: {},
            });

            var moveData = {};
            (lines || []).forEach(function (l) {
                if (!l.account_id) { return; }
                var mid      = l.move_id[0];
                var rawName  = l.account_id[1];
                var cleanName = rawName.replace(/^\d+\s*-?\s*/, '').trim();
                var amountInfo = cleanName;
                if (l.debit  > 0) { amountInfo += ' (Dr: ' + l.debit.toLocaleString('en-IN',  { minimumFractionDigits: 2 }) + ')'; }
                else if (l.credit > 0) { amountInfo += ' (Cr: ' + l.credit.toLocaleString('en-IN', { minimumFractionDigits: 2 }) + ')'; }
                if (!moveData[mid]) { moveData[mid] = []; }
                moveData[mid].push({ id: l.account_id[0], name: cleanName, display: amountInfo });
            });

            rowMap.forEach(function (item) {
                var opposites = moveData[item.moveId] || [];
                var filtered  = opposites.filter(a => a.id !== item.accountId);
                var seen = {}, unique = [];
                filtered.forEach(function (a) {
                    if (!seen[a.name]) { seen[a.name] = true; unique.push(a); }
                });
                var html = unique.map(a => a.display).join('<br/>');
                item.$cell.html(html || '-');
            });
        } catch (_e) {
            $targetCells.text('-');
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  OWL template binding & registry registration
// ─────────────────────────────────────────────────────────────────────────────

/** Link to the QWeb template defined in the module's XML files. */
ksDynamicReportsWidget.template = "ks_dynamic_financial_report.main_template";

/**
 * Register the component as a client action.
 * The tag 'ks_dynamic_report' must match the tag attribute on the
 * ir.actions.client record in the module's data XML.
 */
 ksDynamicReportsWidget.props = ["*"];
registry.category("actions").add("ks_dynamic_report", ksDynamicReportsWidget);

