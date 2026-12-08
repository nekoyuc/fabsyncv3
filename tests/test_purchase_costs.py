"""Invoice allocations, later evidence, price provenance and unchanged paid spending."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests_v1'))
from test_web import WebFixture
from fab_sync.web.external import save, apply_record, purchase_costs, enrich_costs


class PurchaseCostTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.project / 'artifacts/invoice.txt').write_text('Invoice with later confirmed item prices and charges.')
        def parts(s):
            s['parts'] = [{'id': k, 'name': k, 'quantity': 1, 'unit_price': None,
                           'currency': 'USD', 'status': 'to_source'} for k in ['board', 'wire']]
        self.workspace.mutate('lamp', parts)

    def invoice(self, **changes):
        return {'key': 'invoice', 'title': 'Paid kit', 'kind': 'purchase', 'direction': 'outgoing',
                'amount': '30', 'currency': 'USD', 'payment_status': 'paid', 'payment_basis': 'Human confirms payment.',
                'status': 'recorded', 'evidence': [{'kind': 'artifact', 'target': 'artifacts/invoice.txt', 'label': 'Invoice'}],
                'items': [{'part_id': 'board', 'name': 'Board', 'quantity': 1, 'unit_price': '10'},
                          {'part_id': 'wire', 'name': 'Wire', 'quantity': 2, 'unit_price': '5'}],
                'cost_breakdown': {'shipping': '6', 'tax': '4', 'other_fees': '0', 'discount': '0'}, **changes}

    def write(self, data, key='save'):
        return save(self.workspace, 'lamp', {**data, 'request_id': key})

    def test_item_totals_include_every_charge_and_spending_is_counted_once(self):
        row = self.write(self.invoice())
        costs = row['cost_summary']
        self.assertTrue(costs['breakdown_complete'])
        self.assertEqual([Decimal(i['total']) for i in costs['items']], [Decimal('15'), Decimal('15')])
        self.assertEqual([Decimal(i['unit_cost']) for i in costs['items']], [Decimal('15'), Decimal('7.5')])
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['spending']['by_currency'], {'USD': 30})
        self.assertEqual(state['parts'][0]['unit_price'], 10)
        self.assertEqual(state['parts'][0]['price_source_record_id'], row['id'])
        self.assertEqual(Decimal(state['parts'][1]['purchase_costs'][0]['total']), Decimal('15'))

    def test_later_invoice_populates_existing_unknown_prices_and_keeps_history(self):
        data = self.invoice(amount=None, payment_status='unknown', payment_basis='',
                            cost_breakdown={})
        for item in data['items']:
            item['unit_price'] = None
        first = self.write(data)
        row = self.write({**self.invoice(), 'id': first['id'], 'expected_revision': first['revision']}, 'later')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(len(state['parts']), 2)
        self.assertEqual([p['unit_price'] for p in state['parts']], [10, 5])
        self.assertEqual(row['history'][0]['fields']['items'][0]['unit_price'], None)
        self.assertEqual(row['history'][-1]['fields']['cost_breakdown']['shipping'], '6')
        self.assertEqual(len(state['external_records']), 1)

    def test_correction_and_void_rebuild_only_invoice_managed_prices(self):
        self.workspace.mutate('lamp', lambda s: s['parts'][1].update(unit_price=99))
        row = self.write(self.invoice())
        corrected = self.invoice(amount='34')
        corrected['items'][0]['unit_price'] = '14'
        row = self.write({**corrected, 'id': row['id'], 'expected_revision': row['revision']}, 'correct')
        state = self.workspace.snapshot('lamp')
        self.assertEqual([p['unit_price'] for p in state['parts']], [14, 99])
        self.assertEqual(state['parts'][1]['purchase_costs'][0]['unit_price'], '5')
        self.write({'id': row['id'], 'expected_revision': row['revision'], 'status': 'void'}, 'void')
        state = self.workspace.snapshot('lamp')
        self.assertEqual([p['unit_price'] for p in state['parts']], [None, 99])
        self.assertTrue(all(not p['purchase_costs'] for p in state['parts']))
        self.assertEqual(state['spending']['by_currency'], {})

    def test_complete_inconsistent_breakdown_rejected_without_changing_saved_record(self):
        row = self.write(self.invoice())
        with self.assertRaisesRegex(ValueError, 'must match'):
            self.write({'id': row['id'], 'expected_revision': row['revision'],
                        'cost_breakdown': {'shipping': '9', 'tax': '4', 'other_fees': '0', 'discount': '0'}}, 'wrong')
        current = self.workspace.snapshot('lamp')['external_records'][row['id']]
        self.assertEqual(current['revision'], row['revision'])
        self.assertEqual(current['cost_breakdown']['shipping'], '6')

    def test_unknown_breakdown_is_not_zero_and_legacy_view_does_not_rewrite_history(self):
        row = self.write(self.invoice(cost_breakdown={}))
        state = self.workspace.snapshot('lamp')
        # Simulate a record saved before cost breakdowns and unknown-price synchronization.
        record = state['external_records'][row['id']]
        record.pop('cost_breakdown')
        for part in state['parts']:
            part.update(unit_price=None)
            part.pop('price_source_record_id', None)
        history = deepcopy(record['history'])
        enrich_costs(state)
        self.assertEqual(record['history'], history)
        self.assertIsNone(record['cost_summary']['breakdown']['tax'])
        self.assertEqual(Decimal(record['cost_summary']['unallocated']), Decimal('10'))
        self.assertFalse(record['cost_summary']['breakdown_complete'])
        self.assertEqual(sum(Decimal(i['total']) for i in record['cost_summary']['items']), Decimal('30'))
        self.assertEqual(state['parts'][0]['unit_price'], 10)

    def test_discounts_and_fractional_cent_allocation_reconcile(self):
        data = self.invoice(amount='20.01', cost_breakdown={'shipping': '1', 'tax': '1.01', 'other_fees': '1', 'discount': '3'})
        data['items'] = [{'part_id': str(n), 'name': str(n), 'quantity': 1, 'unit_price': price}
                         for n, price in enumerate(['6.67', '6.67', '6.66'])]
        costs = purchase_costs(data)
        self.assertTrue(costs['breakdown_complete'])
        self.assertEqual(sum(Decimal(i['total']) for i in costs['items']), Decimal('20.01'))
        for key in ['shipping', 'tax', 'other_fees', 'discount']:
            self.assertEqual(sum(Decimal(i[key]) for i in costs['items']), Decimal(data['cost_breakdown'][key]))

    def test_partial_payment_does_not_shrink_item_invoice_costs(self):
        row = self.write(self.invoice(payment_status='partial', paid_amount='5'))
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['spending']['by_currency'], {'USD': 5})
        self.assertEqual(sum(Decimal(i['total']) for i in row['cost_summary']['items']), Decimal('30'))

    def test_zero_value_items_allocate_shared_costs_by_quantity(self):
        data = self.invoice(amount='3', cost_breakdown={'shipping': '3', 'tax': '0', 'other_fees': '0', 'discount': '0'})
        for item in data['items']:
            item['unit_price'] = '0'
        costs = purchase_costs(data)
        self.assertEqual(costs['allocation_basis'], 'quantity')
        self.assertEqual([Decimal(i['total']) for i in costs['items']], [Decimal(1), Decimal(2)])

    def test_fully_discounted_invoice_has_no_negative_item_costs(self):
        data = self.invoice(amount='0', cost_breakdown={'shipping': '.01', 'tax': '.01', 'other_fees': '0', 'discount': '.04'})
        for item in data['items']:
            item.update(quantity=1, unit_price='.01')
        costs = purchase_costs(data)
        self.assertEqual([Decimal(i['total']) for i in costs['items']], [Decimal(0), Decimal(0)])
        self.assertEqual(sum(Decimal(i['rounding']) for i in costs['items']), Decimal(0))
        for i in costs['items']:
            self.assertEqual(Decimal(i['item_subtotal']) + Decimal(i['shipping']) + Decimal(i['tax'])
                             - Decimal(i['discount']) + Decimal(i['rounding']), Decimal(i['total']))

    def test_unknown_invoice_currency_does_not_inherit_part_currency(self):
        self.write(self.invoice(currency='', payment_status='unknown', payment_basis=''))
        part = self.workspace.snapshot('lamp')['parts'][0]
        self.assertIsNone(part['unit_price'])
        self.assertNotIn('price_source_record_id', part)

    def test_unknown_item_price_prevents_invented_full_cost(self):
        data = self.invoice(cost_breakdown={})
        data['items'][0]['unit_price'] = None
        costs = purchase_costs(data)
        self.assertIsNone(costs['item_subtotal'])
        self.assertEqual(costs['items'], [])

    def test_legacy_unchanged_save_does_not_create_revision(self):
        row = self.write(self.invoice(cost_breakdown={}))
        self.workspace.mutate('lamp', lambda s: s['external_records'][row['id']].pop('cost_breakdown'))
        repeat = self.write({'id': row['id'], 'expected_revision': row['revision']}, 'no-change')
        self.assertEqual(repeat['revision'], row['revision'])

    def test_agent_can_fill_unknown_human_item_costs_but_cannot_replace_known_prices(self):
        data = self.invoice(amount=None, payment_status='unknown', payment_basis='', cost_breakdown={})
        for item in data['items']:
            item['unit_price'] = None
        first = self.write(data)
        payload = {**self.invoice(), 'id': first['id'], 'expected_revision': first['revision']}
        row = self.workspace.mutate('lamp', lambda s: apply_record(s, payload, self.project, actor='Orchestrator'))
        self.assertEqual(self.workspace.snapshot('lamp')['parts'][0]['unit_price'], 10)
        bad = deepcopy(payload)
        bad.update(expected_revision=row['revision'], amount='31')
        bad['items'][0]['unit_price'] = '11'
        # The original human did not confirm a price, so a subsequent agent revision can correct it.
        row = self.write({'id': row['id'], 'expected_revision': row['revision'], 'items': row['items']}, 'confirm')
        bad.update(expected_revision=row['revision'])
        with self.assertRaisesRegex(ValueError, 'human-confirmed'):
            self.workspace.mutate('lamp', lambda s: apply_record(s, bad, self.project, actor='Orchestrator'))

    def test_price_revisions_in_another_currency_keep_each_purchase_separate(self):
        first = self.write(self.invoice())
        (self.project / 'artifacts/second.txt').write_text('Another invoice in EUR')
        second = self.invoice(key='eur-order', currency='EUR', amount='40',
                              evidence=[{'kind': 'artifact', 'target': 'artifacts/second.txt'}])
        second['items'][0]['unit_price'] = '20'
        row = self.write(second, 'eur')
        part = self.workspace.snapshot('lamp')['parts'][0]
        self.assertEqual(part['currency'], 'EUR')
        self.assertEqual({v['currency'] for v in part['purchase_costs']}, {'USD', 'EUR'})
        self.write({'id': row['id'], 'expected_revision': row['revision'], 'status': 'void'}, 'void-eur')
        part = self.workspace.snapshot('lamp')['parts'][0]
        self.assertEqual(part['price_source_record_id'], first['id'])
        self.assertEqual(part['currency'], 'USD')
        self.assertEqual(part['unit_price'], 10)
