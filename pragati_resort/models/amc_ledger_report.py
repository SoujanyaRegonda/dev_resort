from odoo import models, api, fields

class PragatiAmcLedgerReport(models.AbstractModel):
    _name = 'report.pragati_resort.report_amc_ledger_interactive'
    _description = 'Interactive AMC Member Ledger'

    @api.model
    def _get_report_values(self, docids, data=None):
        # Fetch all customers
        customers = self.env['pragati.customer'].search([('state', '=', 'submit')])
        ledger_data = []

        for customer in customers:
            contracts = self.env['pragati.property.sale'].search([
                '|', ('owner_customer_id', '=', customer.id),
                     ('partner_id', '=', customer.partner_id.id)
            ])
            if not contracts:
                continue

            customer_dict = {
                'customer': customer,
                'contracts': [],
                'total_payable': 0.0,
                'total_received': 0.0,
                'total_discount': 0.0,
                'total_balance': 0.0,
            }

            for contract in contracts:
                # Oldest first - so the running "Total Payable" balance below
                # accumulates the same way the legacy CTC passbook statement does.
                dues = self.env['pragati.amc.due'].search(
                    [('contract_id', '=', contract.id)],
                    order='due_date asc, id asc',
                )
                if not dues:
                    continue

                c_payable = sum(dues.mapped('amount_total'))
                c_received = sum(dues.mapped('amount_paid'))
                c_discount = sum(dues.mapped('amount_discount_approved'))
                c_balance = sum(dues.mapped('amount_residual'))

                customer_dict['total_payable'] += c_payable
                customer_dict['total_received'] += c_received
                customer_dict['total_discount'] += c_discount
                customer_dict['total_balance'] += c_balance

                # Every CLEARED clearance (direct payment or discount voucher)
                # that actually applied money/discount against one of this
                # contract's dues - these carry the real receipt number
                # (PAY/... or DV/...), the way the legacy CTC/DIS passbook
                # rows did. Clearances still waiting on approval/payment
                # haven't touched the dues yet, so they're left out.
                clearances = self.env['pragati.amc.clearance'].search([
                    ('due_ids', 'in', dues.ids),
                    ('state', '=', 'paid'),
                ])

                # Build one event per due (AMC generated) and one per
                # receipt, then sort everything chronologically - dues
                # first on a tied date - so the running balance below
                # accumulates the same way the reference CTC statement does.
                events = []
                for due in dues:
                    events.append((due.due_date, 0, due.id, 'due', due))
                for clearance in clearances:
                    receipt_date = clearance.payment_id.date or (
                        clearance.write_date.date() if clearance.write_date
                        else fields.Date.context_today(self)
                    )
                    events.append((receipt_date, 1, clearance.id, 'receipt', clearance))
                events.sort(key=lambda e: (e[0], e[1], e[2]))

                # Running "Total Payable" balance, passbook-style: it grows
                # by each due's billed amount and only drops when a receipt
                # actually applies a payment/discount against it - exactly
                # like the "Total Payable After Disc" column in the
                # reference CTC statement (7,500 -> 15,000 -> 22,500 ...
                # then drops once a payment/discount receipt is posted).
                transactions = []
                running_total = 0.0
                for event_date, _order, _id, event_type, record in events:
                    if event_type == 'due':
                        due = record
                        running_total += due.amount_total
                        transactions.append({
                            'type': 'due',
                            'ref': due.name,
                            'date': event_date,
                            'particulars': due.period_type,
                            'amount_payable': due.amount_total,
                            'amount_received': 0.0,
                            'discount': 0.0,
                            'running_total': running_total,
                            'due': due,
                        })
                    else:
                        clearance = record
                        running_total -= (clearance.amount_paid + clearance.discount_amount)
                        if clearance.amount_paid and clearance.discount_amount:
                            particulars = 'Payment + Discount'
                        elif clearance.discount_amount:
                            particulars = 'Discount Applied'
                        else:
                            particulars = 'Payment Received'
                        transactions.append({
                            'type': 'receipt',
                            'ref': clearance.name,
                            'date': event_date,
                            'particulars': particulars,
                            'amount_payable': 0.0,
                            'amount_received': clearance.amount_paid,
                            'discount': clearance.discount_amount,
                            'running_total': running_total,
                            'clearance': clearance,
                        })

                customer_dict['contracts'].append({
                    'contract': contract,
                    'transactions': transactions,
                    'total_payable': c_payable,
                    'total_received': c_received,
                    'total_discount': c_discount,
                    'total_balance': c_balance,
                })

            if customer_dict['contracts']:
                ledger_data.append(customer_dict)

        return {
            'docs': ledger_data,
            'company': self.env.company,
            'today': fields.Date.context_today(self),
        }





class PragatiAmcOwnerStatementReport(models.AbstractModel):
    """Data provider for the printable 'AMC Owner Statement' PDF - the
    formal, letterhead-style statement (Regd No/Date, Sector/Plot,
    Extent, running-balance ledger table...) that mirrors the legacy
    'Statement of Account [CTC]' passbook printouts, but built from the
    live pragati.amc.due records instead of the old system's flat file.

    Bound to pragati.customer so it can be printed either for a single
    owner (from the Owner form) or for every owner currently shown on
    the Master Ledger screen (docids = every customer id on that page).
    """
    _name = 'report.pragati_resort.report_amc_owner_statement'
    _description = 'AMC Owner Statement of Account (PDF)'

    @api.model
    def _get_report_values(self, docids, data=None):
        customers = self.env['pragati.customer'].browse(docids)
        # Fallback so the report also works if ever called with no ids
        # (e.g. testing from Settings > Technical > Reports).
        if not customers:
            customers = self.env['pragati.customer'].search([('state', '=', 'submit')])

        statements = []

        for customer in customers:
            contracts = self.env['pragati.property.sale'].search([
                '|', ('owner_customer_id', '=', customer.id),
                     ('partner_id', '=', customer.partner_id.id)
            ])
            if not contracts:
                continue

            contract_blocks = []
            owner_totals = {
                'total_payable': 0.0,
                'total_received': 0.0,
                'total_discount': 0.0,
                'total_balance': 0.0,
            }

            for contract in contracts:
                # Oldest first, like a passbook - so the running-total
                # column below accumulates the same way the sample
                # statement's "Total Payable" column does.
                dues = self.env['pragati.amc.due'].search(
                    [('contract_id', '=', contract.id)],
                    order='due_date asc, id asc',
                )
                if not dues:
                    continue

                # Every CLEARED clearance (direct payment or discount
                # voucher) that actually applied money/discount against one
                # of this contract's dues - these carry the real receipt
                # number (PAY/... or DV/...), same as the interactive
                # Master Ledger's "View Receipts" drill-down. Clearances
                # still waiting on approval/payment haven't touched the
                # dues yet, so they're left out.
                clearances = self.env['pragati.amc.clearance'].search([
                    ('due_ids', 'in', dues.ids),
                    ('state', '=', 'paid'),
                ])

                # Build one event per due (AMC generated) and one per
                # receipt, then sort everything chronologically - dues
                # first on a tied date - so the running balance below
                # accumulates the same way the reference CTC statement does.
                events = []
                for due in dues:
                    events.append((due.due_date, 0, due.id, 'due', due))
                for clearance in clearances:
                    receipt_date = clearance.payment_id.date or (
                        clearance.write_date.date() if clearance.write_date
                        else fields.Date.context_today(self)
                    )
                    events.append((receipt_date, 1, clearance.id, 'receipt', clearance))
                events.sort(key=lambda e: (e[0], e[1], e[2]))

                # Running "Total Payable" balance, passbook-style: it grows
                # by each due's billed amount and only drops when a receipt
                # actually applies a payment/discount against it - exactly
                # like the "Total Payable After Disc" column in the
                # reference CTC statement (7,500 -> 15,000 -> 22,500 ...
                # then drops once a payment/discount receipt is posted).
                rows = []
                running_payable = 0.0
                for sl_no, (event_date, _order, _id, event_type, record) in enumerate(events, start=1):
                    if event_type == 'due':
                        due = record
                        running_payable += due.amount_total
                        rows.append({
                            'sl_no': sl_no,
                            'type': 'due',
                            'due': due,
                            'date': event_date,
                            'running_payable': running_payable,
                        })
                    else:
                        clearance = record
                        running_payable -= (clearance.amount_paid + clearance.discount_amount)
                        if clearance.amount_paid and clearance.discount_amount:
                            particulars = 'Payment + Discount'
                        elif clearance.discount_amount:
                            particulars = 'Discount Applied'
                        else:
                            particulars = 'Payment Received'
                        rows.append({
                            'sl_no': sl_no,
                            'type': 'receipt',
                            'clearance': clearance,
                            'date': event_date,
                            'particulars': particulars,
                            'running_payable': running_payable,
                        })

                block = {
                    'contract': contract,
                    'rows': rows,
                    'total_payable': sum(dues.mapped('amount_total')),
                    'total_received': sum(dues.mapped('amount_paid')),
                    'total_discount': sum(dues.mapped('amount_discount_approved')),
                    'total_balance': sum(dues.mapped('amount_residual')),
                }
                contract_blocks.append(block)

                owner_totals['total_payable'] += block['total_payable']
                owner_totals['total_received'] += block['total_received']
                owner_totals['total_discount'] += block['total_discount']
                owner_totals['total_balance'] += block['total_balance']

            if contract_blocks:
                statements.append({
                    'customer': customer,
                    'contracts': contract_blocks,
                    'totals': owner_totals,
                })

        return {
            'doc_ids': docids,
            'doc_model': 'pragati.customer',
            'docs': statements,
            'company': self.env.company,
            'today': fields.Date.context_today(self),
        }