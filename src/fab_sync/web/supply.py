"""Evidence-backed supply views over the project parts and exchange register."""
from collections import defaultdict
from datetime import date
from decimal import Decimal


STAGES = ('need', 'listing', 'quote_requested', 'quote', 'approved', 'purchase',
          'stock_count', 'received', 'allocated', 'reused')
PRICE_STAGES = {'listing', 'quote', 'approved'}
EXACT_STAGES = set(STAGES) - {'listing', 'quote_requested', 'quote'}
ORDERED = {'ordered', 'dispatched', 'received', 'returned'}
TEXT_LIMITS = {'basket': 160, 'location': 160, 'milestone_id': 100, 'dispatch_on': 10,
               'arrival_on': 10, 'expires_on': 10}


def _variant(item):
    return ' '.join(item.get('specification', '').split())


def _item_key(item):
    return item.get('part_id'), _variant(item), item.get('unit', 'each').casefold()


def _basket_key(supply):
    return supply['milestone_id'], supply['basket'].casefold(), supply['location'].casefold()


def _milestones(state):
    milestones = {}
    for plan in [*state.get('coordination_history', []), state.get('coordination_plan') or {}]:
        delivery = plan.get('delivery') or {}
        key = delivery.get('milestone_key')
        if key:
            milestones[key] = {'id': key, 'title': delivery['milestone'],
                               'forecast_on': delivery.get('forecast_end_date') or delivery.get('forecast_date') or ''}
    milestones.update({row['id']: row for row in state.get('milestones', [])})
    return milestones


def _stage(row):
    return (row.get('supply') or {}).get('stage')


def _quantities(row):
    return {_item_key(item): Decimal(str(item['quantity'])) for item in row['items']}


def validate_metadata(state, row):
    """Normalize the opt-in portion of a record without affecting legacy purchases."""
    data = row['supply']
    if data is None and row['kind'] != 'supply':
        return
    if not isinstance(data, dict) or set(data) - {'stage', 'landed_total_confirmed', *TEXT_LIMITS}:
        raise ValueError('Use a structured supply stage and basket')
    stage = data.get('stage')
    if stage not in STAGES or row['kind'] != ('purchase' if stage == 'purchase' else 'supply'):
        raise ValueError('Use a supply record for supply evidence and a purchase record for an order')
    normalized = {'stage': stage, 'landed_total_confirmed': data.get('landed_total_confirmed', False)}
    if type(normalized['landed_total_confirmed']) is not bool:
        raise ValueError('Confirm the landed amount explicitly')
    if normalized['landed_total_confirmed'] and (stage not in PRICE_STAGES | {'purchase'}
                                                  or row['amount'] is None or not row['currency']):
        raise ValueError('A confirmed landed total needs a documented amount and currency')
    if row['amount'] is not None and stage not in PRICE_STAGES | {'purchase'}:
        raise ValueError('Use a listing, quote, basket approval or purchase record for prices')
    for key, limit in TEXT_LIMITS.items():
        value = data.get(key, '')
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f'Invalid supply {key.replace("_", " ")}')
        normalized[key] = value.strip()
        if key.endswith('_on') and normalized[key]:
            if date.fromisoformat(normalized[key]).isoformat() != normalized[key]:
                raise ValueError('Use calendar dates in YYYY-MM-DD format')
    if not normalized['location'] or (not normalized['basket'] and stage != 'stock_count'):
        raise ValueError('Name the supply location and, except for stock counts, the rolling basket')
    if normalized['milestone_id'] and normalized['milestone_id'] not in _milestones(state):
        raise ValueError('Supply record refers to an unknown milestone')
    if normalized['dispatch_on'] and normalized['arrival_on'] and normalized['dispatch_on'] > normalized['arrival_on']:
        raise ValueError('Expected arrival cannot precede dispatch')
    if stage in {'stock_count', 'received', 'allocated', 'reused'} and not row['occurred_on']:
        raise ValueError('Record the date of the stock, receipt, allocation or reuse observation')
    if stage in {'purchase', 'received'} and not row['external_reference']:
        raise ValueError('Record the exact order or receipt reference')
    if stage == 'purchase' and row['direction'] != 'outgoing':
        raise ValueError('A tracked purchase must be an outgoing order')
    row['supply'] = normalized


def validate_items(state, row):
    stage = _stage(row)
    if not stage:
        return
    if not row['items']:
        raise ValueError('Supply evidence needs at least one exact item and quantity')
    parts = {part['id']: part for part in state['parts']}
    seen = set()
    for item in row['items']:
        unit = item.get('unit') or 'each'
        if not isinstance(unit, str) or not unit.strip() or len(unit) > 50:
            raise ValueError('Use an explicit base unit such as each, ft or m')
        item['unit'] = unit.strip().casefold()
        if item['unit'] == 'each' and not item['quantity'].is_integer():
            raise ValueError('Use whole usable units for parts counted individually')
        if item['unit_price'] is not None and stage not in PRICE_STAGES | {'purchase'}:
            raise ValueError('Use a listing, quote, basket approval or purchase record for item prices')
        variant = _variant(item)
        if not variant:
            raise ValueError('Supply evidence needs the exact item specification or variant')
        part = parts.get(item.get('part_id'))
        if part is None and stage != 'need':
            raise ValueError('Link the existing project part for this supply line')
        if part and stage in EXACT_STAGES and row['status'] != 'void' and not _matches(part, variant, item['unit']):
            raise ValueError('Supply item specification and unit must match the linked project part exactly')
        key = _item_key(item) if part else (item['name'], variant, item['unit'])
        if key in seen:
            raise ValueError('Combine repeated exact items into one line per record')
        seen.add(key)


def _matches(part, variant, unit):
    return _variant(part) == variant and part.get('unit', unit) == unit


def validate_links(state, row, old):
    """Validate physical receipts against the proposed order, including partial receipts."""
    records = state.get('external_records', {})
    stage = _stage(row)
    old_id = old['id'] if old else None
    if stage == 'received' and row['status'] != 'void':
        order = records.get(row['related_record_id'])
        if not order or _stage(order) != 'purchase' or order['status'] != 'recorded' or order['fulfillment_status'] not in ORDERED:
            raise ValueError('Link the recorded order for these physically received units')
        existing = [entry for entry in records.values() if entry['id'] != old_id and _stage(entry) == 'received'
                    and entry['status'] != 'void' and entry['related_record_id'] == order['id']]
        if any(r['external_reference'].casefold() == row['external_reference'].casefold()
               or set(r.get('evidence_fingerprints', [])) & set(row.get('evidence_fingerprints', []))
               for r in existing):
            raise ValueError('This receipt is already recorded against the order')
        _validate_receipts(order, [*existing, row])
    if old_id and _stage(old) == 'purchase':
        receipts = [entry for entry in records.values() if _stage(entry) == 'received' and entry['status'] != 'void'
                    and entry['related_record_id'] == old_id]
        if receipts:
            if stage != 'purchase' or row['status'] != 'recorded' or row['fulfillment_status'] not in ORDERED:
                raise ValueError('Reconcile the linked receipt before changing this order')
            _validate_receipts(row, receipts)


def _validate_receipts(order, receipts):
    ordered = _quantities(order)
    received = defaultdict(Decimal)
    for row in receipts:
        if _basket_key(row['supply']) != _basket_key(order['supply']):
            raise ValueError('Receiving must use the linked order’s basket, milestone and location')
        for key, quantity in _quantities(row).items():
            received[key] += quantity
            if key not in ordered or received[key] > ordered[key]:
                raise ValueError('Received units must match the order variant and cannot exceed ordered units')


def _source(row):
    supply = row['supply']
    return {'record_id': row['id'], 'title': row['title'], 'stage': supply['stage'],
            'counterparty': row['counterparty'], 'reference': row['external_reference'],
            'date': row['occurred_on'], 'status': row['status'], 'summary': row['summary'],
            'amount': row['amount'], 'currency': row['currency'],
            'landed_total': row['amount'] if supply['landed_total_confirmed'] else None,
            'cost_breakdown': row['cost_breakdown'], 'dispatch_on': supply['dispatch_on'],
            'arrival_on': supply['arrival_on'], 'expires_on': supply['expires_on'],
            'payment_status': row['payment_status'], 'fulfillment_status': row['fulfillment_status']}


def _observation_order(row):
    # Revisions of earlier counts do not become newer physical observations.
    return row['occurred_on'], row['created_at'], row['id']


def build_view(state):
    """Summarize current needs and arrangements from saved evidence, without writing state."""
    parts = {part['id']: part for part in state['parts']}
    milestones = _milestones(state)
    baskets, stock = {}, {}
    allocations, reuse, basket_reuse = {}, {}, {}
    records = sorted((row for row in state.get('external_records', {}).values() if _stage(row) and row['status'] != 'void'),
                     key=_observation_order)
    receipt_quantities = defaultdict(Decimal)
    for row in records:
        if _stage(row) == 'received' and row['status'] == 'recorded':
            for key, quantity in _quantities(row).items():
                receipt_quantities[row['related_record_id'], key] += quantity
    for row in records:
        supply = row['supply']
        stage, recorded = supply['stage'], row['status'] == 'recorded'
        basket_key = _basket_key(supply)
        source = {**_source(row), 'exact_match': True}
        if stage != 'stock_count':
            milestone = milestones.get(supply['milestone_id'], {})
            basket = baskets.setdefault(basket_key, {'name': supply['basket'], 'location': supply['location'],
                'milestone_id': supply['milestone_id'], 'milestone': milestone.get('title', ''),
                'needed_on': milestone.get('date', ''), 'forecast_on': milestone.get('forecast_on', ''),
                'milestone_done': milestone.get('done', False),
                'lines': {}, 'records': []})
            basket['records'].append(source)
        for item in row['items']:
            part_id, variant, unit = _item_key(item)
            part = parts.get(part_id, {})
            matches = bool(part and _matches(part, variant, unit))
            source['exact_match'] &= matches
            stock_key = supply['location'].casefold(), part_id, variant, unit
            evidence = {**source, 'quantity': item['quantity'], 'name': item['name'], 'unit': unit,
                        'specification': item['specification'], 'exact_match': matches,
                        'unit_price': item['unit_price'], 'url': item.get('url', '')}
            if stage == 'stock_count':
                if matches and recorded:
                    stock[stock_key] = evidence
                continue
            line_variant = _variant(part) if part else variant
            line_key = part_id, line_variant, unit
            line = basket['lines'].setdefault(line_key, {'part_id': part_id, 'name': part.get('name', item['name']),
                'specification': line_variant, 'unit': unit, 'need': None, 'ordered': Decimal(0),
                'received': Decimal(0), 'in_flight': Decimal(0), 'allocated': None, 'reused': Decimal(0), 'records': []})
            line['records'].append(evidence)
            if not matches or not recorded:
                continue
            if stage == 'need':
                line['need'] = item['quantity']
            elif stage == 'allocated':
                line['allocated'] = item['quantity']
                allocations[stock_key, basket_key] = Decimal(str(item['quantity'])), _observation_order(row)
            elif stage == 'purchase' and row['fulfillment_status'] in ORDERED:
                quantity = Decimal(str(item['quantity']))
                line['ordered'] += quantity
                if row['fulfillment_status'] in {'ordered', 'dispatched'}:
                    line['in_flight'] += max(0, quantity - receipt_quantities[row['id'], _item_key(item)])
            elif stage in {'received', 'reused'}:
                line[stage] += Decimal(str(item['quantity']))
                if stage == 'reused':
                    reuse[stock_key] = _observation_order(row)
                    basket_reuse[stock_key, basket_key] = _observation_order(row)
    allocated_total = defaultdict(Decimal)
    for (stock_key, _basket), (quantity, _when) in allocations.items():
        allocated_total[stock_key] += quantity
    stock_view = {}
    for key, count in stock.items():
        original = state['external_records'][count['record_id']]
        held = allocated_total[key]
        remainder = Decimal(str(count['quantity'])) - held
        recount = key in reuse and reuse[key] > _observation_order(original)
        stock_view[key] = {'record_id': count['record_id'], 'title': count['title'], 'date': count['date'],
                           'location': original['supply']['location'], 'part_id': key[1], 'specification': key[2],
                           'name': parts[key[1]]['name'], 'unit': key[3], 'counted': count['quantity'],
                           'allocated_total': float(held), 'unallocated': None if recount else float(max(0, remainder)),
                           'allocation_shortfall': float(max(0, -remainder)), 'recount_needed': recount}
    for basket_key, basket in baskets.items():
        for (part_id, variant, unit), line in basket['lines'].items():
            line['ordered'] = float(line['ordered'])
            line['received'] = float(line['received'])
            line['in_flight'] = float(line['in_flight'])
            line['reused'] = float(line['reused'])
            key = basket['location'].casefold(), part_id, variant, unit
            line['stock'] = stock_view.get(key)
            quantity, allocated_at = allocations.get((key, basket_key), (Decimal(0), ('', '', '')))
            line['allocation_verified'] = bool(line['allocated'] is not None and line['stock']
                and allocated_at > basket_reuse.get((key, basket_key), ('', '', ''))
                and line['stock']['unallocated'] is not None and not line['stock']['allocation_shortfall'])
            line['need_remaining'] = line['beyond_unallocated_stock'] = None
            if line['need'] is not None:
                remaining = Decimal(str(line['need'])) - Decimal(str(line['reused']))
                if line['allocation_verified']:
                    remaining -= quantity
                line['need_remaining'] = float(max(0, remaining))
                free = (line['stock'] or {}).get('unallocated')
                if free is not None:
                    line['beyond_unallocated_stock'] = float(max(0, remaining - Decimal(str(free))))
        basket['lines'] = sorted(basket['lines'].values(), key=lambda line: (line['name'].casefold(), line['unit']))
    return {'milestones': [{key: row[key] for key in ('id', 'title')} for row in milestones.values()],
            'baskets': sorted(baskets.values(), key=lambda row: (row['milestone_done'], row['needed_on'] or row['forecast_on'] or '9999',
                                                                row['name'].casefold())),
            'stock': sorted(stock_view.values(), key=lambda row: (row['location'].casefold(), row['name'].casefold(), row['unit']))}
