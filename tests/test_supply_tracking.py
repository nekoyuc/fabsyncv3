"""Booth 9 supply cases exercised through the existing external-record write path."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests_v1'))
from test_web import WebFixture
from fab_sync.web.external import save
from fab_sync.web.v3_protocol import normalize, schema


class SupplyTrackingTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.part = {'id': 'screw', 'name': 'Short socket screw', 'specification': 'M5 × 16 mm socket screw',
                     'quantity': 42, 'unit': 'each', 'unit_price': None, 'currency': 'USD', 'status': 'to_source'}
        def prepare(state):
            state['parts'] = [self.part]
            state['milestones'] = [{'id': 'bench', 'title': 'Bench fit', 'date': '2026-12-08', 'done': False}]
            state['coordination_history'] = [{'delivery': {'milestone_key': 'first-side', 'milestone': 'First side capture',
                                                          'forecast_date': '2026-12-06'}}]
            state['coordination_plan'] = {'workstreams': [], 'prerequisites': [],
                                          'delivery': {'milestone_key': 'usable-booth', 'milestone': 'Usable booth',
                                                       'forecast_date': '2026-12-10'}}
        self.workspace.mutate('lamp', prepare)

    def line(self, quantity, **changes):
        return {'part_id': self.part['id'], 'name': self.part['name'], 'specification': self.part['specification'],
                'quantity': quantity, 'unit': 'each', 'unit_price': None, **changes}

    def data(self, key, stage, quantity, *, basket='Booth hardware', milestone='first-side', location='Workshop',
             metadata=None, item=None, **changes):
        target = f'artifacts/{key}.txt'
        (self.project / target).write_text(f'Fixture evidence for {key}')
        return {'request_id': key, 'key': key, 'title': key, 'kind': 'purchase' if stage == 'purchase' else 'supply',
                'direction': 'outgoing' if stage == 'purchase' else 'incoming', 'status': 'recorded',
                'occurred_on': '2026-12-01', 'evidence': [{'kind': 'artifact', 'target': target}],
                'items': [self.line(quantity) if item is None else item],
                'supply': {'stage': stage, 'basket': basket, 'milestone_id': milestone, 'location': location,
                           **(metadata or {})}, **changes}

    def write(self, key, stage, quantity, **changes):
        return save(self.workspace, 'lamp', self.data(key, stage, quantity, **changes))

    def view(self):
        return self.workspace.snapshot('lamp')['supply_view']

    def test_quote_comparison_keeps_variant_and_dispatch_distinct_from_landed_arrival(self):
        self.write('need', 'need', 42)
        self.write('quote-request', 'quote_requested', 50, summary='Request pack price and freight.')
        self.write('unknown-freight', 'quote', 50, counterparty='Supplier A', currency='USD', amount='37.13',
                   metadata={'dispatch_on': '2026-12-06'}, cost_breakdown={'shipping': None})
        self.write('wrong-size', 'quote', 50, item=self.line(50, specification='M5 × 25 mm socket screw'),
                   counterparty='Supplier B', currency='USD', amount='8.89',
                   metadata={'landed_total_confirmed': True, 'arrival_on': '2026-12-05'})
        basket, = self.view()['baskets']
        self.assertEqual((basket['milestone'], basket['needed_on'], basket['forecast_on']),
                         ('First side capture', '', '2026-12-06'))
        line, = basket['lines']
        self.assertEqual((line['need'], line['ordered'], line['received'], line['stock']), (42, 0, 0, None))
        evidence = {entry['title']: entry for entry in line['records']}
        self.assertIsNone(evidence['unknown-freight']['landed_total'])
        self.assertEqual((evidence['unknown-freight']['dispatch_on'], evidence['unknown-freight']['arrival_on']),
                         ('2026-12-06', ''))
        self.assertFalse(evidence['wrong-size']['exact_match'])
        self.assertEqual(evidence['wrong-size']['landed_total'], '8.89')
        with self.assertRaisesRegex(ValueError, 'match the linked project part'):
            self.write('wrong-order', 'purchase', 50, external_reference='PO-wrong',
                       item=self.line(50, specification='M5 × 25 mm socket screw'))
        self.assertEqual(self.workspace.snapshot('lamp')['spending']['by_currency'], {})

    def test_order_receipt_reuse_and_available_stock_require_separate_evidence(self):
        self.write('need', 'need', 42)
        order = self.write('order', 'purchase', 50, external_reference='50-pack', fulfillment_status='ordered',
                           counterparty='Distributor', amount='8.89', currency='USD', payment_status='paid',
                           payment_basis='Settled card transaction in fixture')
        basket, = self.view()['baskets']
        line, = basket['lines']
        self.assertEqual((line['ordered'], line['received'], line['stock']), (50, 0, None))
        self.write('first-receipt', 'received', 40, occurred_on='2026-12-03',
                   related_record_id=order['id'], external_reference='box-1')
        line = self.view()['baskets'][0]['lines'][0]
        self.assertEqual((line['received'], line['in_flight'], line['need_remaining']), (40, 10, 42))
        with self.assertRaisesRegex(ValueError, 'already recorded'):
            self.write('duplicate-receipt', 'received', 40, occurred_on='2026-12-03',
                       related_record_id=order['id'], external_reference='box-1')
        with self.assertRaisesRegex(ValueError, 'cannot exceed'):
            self.write('excess-receipt', 'received', 11, occurred_on='2026-12-03',
                       related_record_id=order['id'], external_reference='box-2')
        self.write('second-receipt', 'received', 10, occurred_on='2026-12-04',
                   related_record_id=order['id'], external_reference='box-2')
        self.assertIsNone(self.view()['baskets'][0]['lines'][0]['stock'])
        self.write('count', 'stock_count', 50, basket='', milestone='', occurred_on='2026-12-04')
        self.write('upright', 'allocated', 12, basket='Upright', milestone='bench', occurred_on='2026-12-04')
        view = self.view()
        stock, = view['stock']
        self.assertEqual((stock['counted'], stock['allocated_total'], stock['unallocated']), (50, 12, 38))
        line = next(b for b in view['baskets'] if b['name'] == 'Booth hardware')['lines'][0]
        self.assertEqual((line['need'], line['received'], line['stock']['unallocated'], line['beyond_unallocated_stock']),
                         (42, 50, 38, 4))
        self.write('reused', 'reused', 12, basket='Upright', milestone='bench', occurred_on='2026-12-05')
        stock, = self.view()['stock']
        self.assertTrue(stock['recount_needed'])
        self.assertIsNone(stock['unallocated'])
        line = next(b for b in self.view()['baskets'] if b['name'] == 'Booth hardware')['lines'][0]
        self.assertIsNone(line['beyond_unallocated_stock'])
        self.write('released', 'allocated', 0, basket='Upright', milestone='bench', occurred_on='2026-12-05')
        self.write('new-count', 'stock_count', 38, basket='', milestone='', occurred_on='2026-12-06')
        self.assertEqual(self.view()['stock'][0]['unallocated'], 38)
        self.assertEqual(self.workspace.snapshot('lamp')['spending']['by_currency'], {'USD': 8.89})

    def test_new_need_creates_exact_part_and_legacy_invoice_does_not_imply_supply_stock(self):
        need = self.data('new-part', 'need', 3, milestone='usable-booth', item=self.line(
            3, part_id='', name='Continuous roll', specification='7500R Midnight 118 in wide', unit='yd'))
        first = save(self.workspace, 'lamp', need)
        self.assertEqual(save(self.workspace, 'lamp', need)['id'], first['id'])
        row, = self.view()['baskets']
        self.assertEqual((row['milestone'], row['forecast_on']), ('Usable booth', '2026-12-10'))
        self.assertEqual(row['lines'][0]['unit'], 'yd')
        legacy = self.data('legacy-invoice', 'purchase', 50, fulfillment_status='received')
        legacy.pop('supply')
        save(self.workspace, 'lamp', legacy)
        self.assertEqual(len(self.view()['baskets']), 1)
        self.assertEqual(self.view()['stock'], [])
        self.assertNotIn('supply_view', self.workspace.state_snapshot('lamp'))

    def test_owner_record_exchange_uses_existing_native_action(self):
        contract = schema('owner')['properties']['actions']['items']['anyOf']
        value_schema = next(row['properties']['value'] for row in contract
                            if row['properties']['kind']['enum'] == ['record_exchange'])['properties']
        self.assertIn('supply', value_schema['kind']['enum'])
        self.assertIn('supply', value_schema)
        payload = self.data('record-action', 'stock_count', 0, basket='', milestone='')
        payload.pop('request_id')
        payload['evidence'][0]['label'] = 'Observed empty stock'
        report = normalize({'status': 'active', 'headline': 'Stock verified', 'summary': 'Empty bin counted',
                            'actions': [{'kind': 'record_exchange', 'value': payload}]}, {'channel': 'owner'})
        self.assertEqual(report['external_updates'][0]['supply']['stage'], 'stock_count')
