"""Project records of exchanges with outside parties, linked to immutable evidence."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
import hashlib
import json
import re

from . import supply
from .workspace import event, identifier, now, safe_file, text

KINDS = ('purchase', 'payment', 'file_transfer', 'delivery', 'refund', 'other')
RECORD_KINDS = (*KINDS, 'supply')
DIRECTIONS = ('incoming', 'outgoing')
PAYMENTS = ('unknown', 'unpaid', 'partial', 'paid', 'not_applicable')
FULFILLMENT = ('unknown', 'ordered', 'dispatched', 'received', 'returned', 'not_applicable')
FIELDS = ('key', 'title', 'kind', 'direction', 'counterparty', 'external_reference', 'occurred_on',
          'summary', 'status', 'amount', 'paid_amount', 'currency', 'payment_status', 'payment_basis',
          'fulfillment_status', 'related_record_id', 'evidence', 'items', 'cost_breakdown', 'supply')
COST_FIELDS = ('shipping', 'tax', 'other_fees', 'discount')
DEFAULTS = dict(key='', title='', kind='other', direction='incoming', counterparty='', external_reference='',
                occurred_on='', summary='', status='needs_review', amount=None, paid_amount=None, currency='',
                payment_status='unknown', payment_basis='', fulfillment_status='unknown', related_record_id='',
                evidence=[], items=[], cost_breakdown={k: None for k in COST_FIELDS}, supply=None)
FIELD_LABELS = dict(key='Record key', title='Title', kind='Exchange type', direction='Direction',
                    counterparty='Outside party', external_reference='Order / transfer reference',
                    occurred_on='Exchange date', summary='Summary', status='Record state',
                    amount='Documented total', paid_amount='Separate paid amount', currency='Currency',
                    payment_status='Payment', payment_basis='Payment confirmation',
                    fulfillment_status='Delivery / transfer', related_record_id='Related exchange',
                    evidence='Evidence', items='Items', cost_breakdown='Purchase cost breakdown', supply='Supply tracking')


def record_change_summary(before, after):
    """Describe an actual revision without repeating unrelated payment facts."""
    if before is None:
        return 'Record created'
    priority = ('fulfillment_status', 'payment_status', 'status', 'amount', 'paid_amount', 'currency')
    fields = [*priority, *(field for field in FIELDS if field not in priority)]
    labels = {'unknown':'Unconfirmed', 'not_applicable':'Not applicable', 'needs_review':'Needs details',
              'partial':'Partially paid', 'void':'Voided'}
    def display(field, value, snapshot):
        if field == 'paid_amount' and value is None:
            return 'Not separately recorded'
        if value in (None, ''):
            return 'Unknown'
        if field in {'amount', 'paid_amount'}:
            return f'{snapshot.get("currency") or "Currency unconfirmed"} {value}'
        if field in {'fulfillment_status', 'payment_status', 'status', 'kind', 'direction'}:
            return labels.get(value, str(value).replace('_', ' ').capitalize())
        return str(value)[:160]
    changes = []
    for field in fields:
        if before.get(field, DEFAULTS[field]) == after.get(field, DEFAULTS[field]):
            continue
        label = FIELD_LABELS[field]
        if field in {'evidence', 'items', 'summary', 'payment_basis', 'cost_breakdown', 'supply'}:
            changes.append(f'{label} updated')
        else:
            changes.append(f'{label}: {display(field, before.get(field), before)} → {display(field, after.get(field), after)}')
    return '; '.join(changes) or 'No field changes'


def money(value):
    if value in ('', None):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Use a valid monetary amount') from None
    if not number.is_finite() or number < 0 or number > 1_000_000_000_000 or number.as_tuple().exponent < -4:
        raise ValueError('Use a nonnegative amount with at most four decimal places')
    return format(number.normalize(), 'f')


def purchase_costs(row):
    """Allocate a documented invoice total; never infer unknown charge categories or payments."""
    items = row.get('items', [])
    breakdown = {k: (row.get('cost_breakdown') or {}).get(k) for k in COST_FIELDS}
    known = all(i.get('unit_price') is not None for i in items) and bool(items)
    lines = [(Decimal(str(i['quantity'])) * Decimal(i['unit_price'])).quantize(Decimal('.0001'), rounding=ROUND_HALF_UP)
             for i in items] if known else []
    subtotal = sum(lines, Decimal(0)) if known else None
    total = Decimal(row['amount']) if row.get('amount') is not None else None
    extras = sum((Decimal(v) * (-1 if k == 'discount' else 1)
                  for k, v in breakdown.items() if v is not None), Decimal(0))
    difference = total - subtotal - extras if total is not None and subtotal is not None else None
    complete = all(v is not None for v in breakdown.values()) and difference == 0
    result = {'item_subtotal': str(subtotal) if subtotal is not None else None,
              'breakdown': breakdown, 'unallocated': str(difference) if difference is not None else None,
              'invoice_total': row.get('amount'), 'breakdown_complete': complete, 'items': [],
              'allocation_basis': 'item_value'}
    if not known or total is None:
        return result
    # Preserve currency precision and all recorded invoice decimals. Largest remainders make
    # the displayed line totals add up exactly, including discount-only and zero-value orders.
    digits = 3 if row.get('currency') in {'BHD', 'JOD', 'KWD', 'OMR', 'TND'} else 2
    digits = min(4, max(digits, *[-v.normalize().as_tuple().exponent for v in [total, *lines, extras, difference]]))
    quantum = Decimal(1).scaleb(-digits)
    weights = lines if subtotal else [Decimal(str(i['quantity'])) for i in items]
    denominator = sum(weights)
    def split(value):
        sign = -1 if value < 0 else 1
        raw = [abs(value) * w / denominator for w in weights]
        shares = [v.quantize(quantum, rounding=ROUND_DOWN) for v in raw]
        remaining = int(((abs(value) - sum(shares)) / quantum).to_integral_value(rounding=ROUND_HALF_UP))
        for index in sorted(range(len(raw)), key=lambda n: (-(raw[n] - shares[n]), n))[:remaining]:
            shares[index] += quantum
        return [v * sign for v in shares]
    allocated = {k: split(Decimal(v)) if v is not None else [None] * len(items) for k, v in breakdown.items()}
    allocated['unallocated'] = split(difference)
    line_totals = split(total)
    result['allocation_basis'] = 'item_value' if subtotal else 'quantity'
    for index, item in enumerate(items):
        charges = {k: values[index] for k, values in allocated.items()}
        before_rounding = lines[index] + sum((v * (-1 if k == 'discount' else 1)
                                             for k, v in charges.items() if v is not None), Decimal(0))
        line_total = line_totals[index]
        result['items'].append({'part_id': item.get('part_id'), 'name': item['name'], 'quantity': item['quantity'],
            'unit_price': item['unit_price'], 'item_subtotal': str(lines[index]),
            **{k: str(v) if v is not None else None for k, v in charges.items()},
            'rounding': str(line_total - before_rounding),
            'total': str(line_total),
            'unit_cost': str((line_total / Decimal(str(item['quantity']))).quantize(Decimal('.0001'), rounding=ROUND_HALF_UP))})
    return result


def enrich_costs(state, *, include_supply=True):
    """Rebuild current cost views from canonical records; usable on snapshots without a write."""
    prices = {}
    for part in state['parts']:
        part['purchase_costs'] = []
    parts = {p['id']: p for p in state['parts']}
    records = sorted(state.get('external_records', {}).values(), key=lambda r: (r.get('updated_at', ''), r['id']))
    for row in records:
        if row['kind'] != 'purchase':
            continue
        costs = row['cost_summary'] = purchase_costs(row)
        if row['status'] == 'void' or row['direction'] != 'outgoing':
            continue
        for item in row['items']:
            if item.get('part_id') in parts and item.get('unit_price') is not None and row.get('currency'):
                prices[item['part_id']] = (row, item)
        for item in costs['items']:
            if item.get('part_id') in parts:
                parts[item['part_id']]['purchase_costs'].append({**item, 'record_id': row['id'],
                    'title': row['title'], 'currency': row['currency'], 'payment_status': row['payment_status'],
                    'allocation_basis': costs['allocation_basis'], 'breakdown_complete': costs['breakdown_complete']})
    for part in state['parts']:
        managed = part.get('price_source_record_id')
        if part.get('unit_price') is not None and not managed:
            continue  # A known manually recorded sourcing price is not an invoice price.
        source = prices.get(part['id'])
        if source:
            row, item = source
            part.setdefault('price_before_external', {'unit_price': part.get('unit_price'), 'currency': part.get('currency')})
            part.update(unit_price=float(item['unit_price']), currency=row['currency'] or part.get('currency'),
                        price_source_record_id=row['id'])
        elif managed:
            part.update(part.pop('price_before_external', {'unit_price': None}))
            part.pop('price_source_record_id', None)
    if include_supply:
        state['supply_view'] = supply.build_view(state)


def _contradicts_confirmation(field, before, after):
    """Later invoices may fill gaps without replacing facts the human actually confirmed."""
    if field == 'cost_breakdown':
        return any(value is not None and (after or {}).get(key) != value
                   for key, value in (before or {}).items())
    if field == 'items':
        if len(before) != len(after):
            return True
        current = {i.get('part_id'): i for i in after}
        for item in before:
            next_item = current.get(item.get('part_id'))
            if next_item is None or any(value not in (None, '') and next_item.get(key) != value
                                        for key, value in item.items()):
                return True
        return False
    return before != after


def _evidence(state, rows, root):
    from .documents import resolve
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError('Link 1–50 evidence records')
    refs, fingerprints = [], set()
    for row in rows:
        if not isinstance(row, dict) or row.get('kind') not in {'document', 'artifact'}:
            raise ValueError('External evidence must be a saved externally added doc version or project file')
        target = text(row.get('target'), 'Evidence target', 2000)
        if row['kind'] == 'document':
            if '@' not in target:
                raise ValueError('Pin external evidence to an exact externally added doc version')
            doc, version = resolve(state, target)
            path, expected = version['path'], version['sha256']
        else:
            path, expected = target, None
        from .documents import file_sha256
        fingerprint = file_sha256(safe_file(root, path))
        if expected and fingerprint != expected:
            raise ValueError('External evidence changed outside the app; save a new externally added doc version first')
        ref = {'kind': row['kind'], 'target': target, 'label': text(row.get('label') or target, 'Evidence label', 500)}
        if not any(r['kind'] == ref['kind'] and r['target'] == target for r in refs):
            refs.append(ref)
        fingerprints.add(fingerprint)
    return refs, sorted(fingerprints)


def _validate(state, row, root):
    for field, choices in (('kind', RECORD_KINDS), ('direction', DIRECTIONS), ('payment_status', PAYMENTS),
                           ('fulfillment_status', FULFILLMENT), ('status', ('needs_review', 'recorded', 'void'))):
        if row[field] not in choices:
            raise ValueError(f'Invalid external record {field}')
    for field in ('key', 'title', 'counterparty', 'external_reference', 'occurred_on', 'summary', 'currency',
                  'payment_basis', 'related_record_id'):
        if not isinstance(row[field], str) or len(row[field]) > (4000 if field in {'summary', 'payment_basis'} else 500):
            raise ValueError(f'Invalid external record {field}')
        row[field] = row[field].strip()
    text(row['title'], 'External record title', 500)
    text(row['key'], 'Stable external record key', 500)
    if row['occurred_on']:
        date.fromisoformat(row['occurred_on'])
    row['currency'] = row['currency'].upper()
    if row['currency'] and not re.fullmatch('[A-Z]{3}', row['currency']):
        raise ValueError('Use a three-letter currency code')
    row['amount'], row['paid_amount'] = money(row['amount']), money(row['paid_amount'])
    financial = row['kind'] in {'purchase', 'payment', 'refund'}
    if not financial and row['payment_status'] not in {'unknown', 'not_applicable'}:
        raise ValueError('Payment facts belong on a purchase, payment or refund record')
    if row['payment_status'] in {'paid', 'partial'}:
        if not row['currency'] or not row['payment_basis'] or (row['paid_amount'] is None and row['amount'] is None):
            raise ValueError('Confirmed payment needs an amount, currency, evidence and payment basis')
        if row['payment_status'] == 'partial' and row['paid_amount'] is None:
            raise ValueError('Record the amount actually paid for a partial payment')
        if row['amount'] is not None and row['paid_amount'] is not None:
            if Decimal(row['paid_amount']) > Decimal(row['amount']):
                raise ValueError('Amount paid exceeds the recorded total; correct the amounts first')
            if row['payment_status'] == 'paid' and Decimal(row['paid_amount']) != Decimal(row['amount']):
                raise ValueError('Use partial payment when the paid amount differs from the total')
    elif row['paid_amount'] not in (None, '0', '0.00'):
        raise ValueError('A paid amount needs a confirmed paid or partial status')
    if row['kind'] == 'refund' and row['direction'] != 'incoming':
        raise ValueError('A project refund must be incoming; use payment for an outgoing repayment')
    if row['related_record_id'] and row['related_record_id'] not in state.get('external_records', {}):
        raise ValueError('Related external record does not exist')
    row['evidence'], row['evidence_fingerprints'] = _evidence(state, row['evidence'], root)
    if not isinstance(row['items'], list) or len(row['items']) > 100:
        raise ValueError('Keep each external record to at most 100 linked items')
    supply.validate_metadata(state, row)
    if row['items'] and row['kind'] not in {'purchase', 'supply'}:
        raise ValueError('Link parts on a purchase or supply record')
    for item in row['items']:
        if not isinstance(item, dict):
            raise ValueError('Invalid purchased item')
        text(item.get('name'), 'Purchased item name', 500)
        if item.get('part_id') and not any(p['id'] == item['part_id'] for p in state['parts']):
            raise ValueError('Purchased item refers to a missing part')
        try:
            quantity = Decimal(str(item.get('quantity')))
        except InvalidOperation:
            raise ValueError('Use a positive purchased quantity') from None
        zero_allowed = row['supply'] and row['supply']['stage'] in {'stock_count', 'allocated'}
        if not quantity.is_finite() or quantity > 1_000_000 or quantity < 0 or (quantity == 0 and not zero_allowed):
            raise ValueError('Use a positive purchased quantity')
        item['quantity'] = float(quantity)
        item['unit_price'] = money(item.get('unit_price'))
        if not row['supply']:
            item.pop('unit', None)
        for field in ('specification', 'url'):
            if not isinstance(item.get(field, ''), str) or len(item.get(field, '')) > 4000:
                raise ValueError('Invalid purchased item description or URL')
    supply.validate_items(state, row)
    breakdown = row.get('cost_breakdown')
    if not isinstance(breakdown, dict) or set(breakdown) - set(COST_FIELDS):
        raise ValueError('Use shipping, tax, other_fees and discount for the purchase cost breakdown')
    row['cost_breakdown'] = {k: money(breakdown.get(k)) for k in COST_FIELDS}
    has_price = row['kind'] == 'purchase' or ((row['supply'] or {}).get('stage') in supply.PRICE_STAGES)
    if any(v is not None for v in row['cost_breakdown'].values()) and not has_price:
        raise ValueError('A cost breakdown belongs on a purchase, listing, quote or basket approval')
    # Legacy invoices remain valid with an explicitly unexplained remainder. A newly complete
    # breakdown must reconcile; otherwise the editor must leave missing categories unknown.
    if row['status'] != 'void' and (row['kind'] == 'purchase' or (row['supply'] or {}).get('landed_total_confirmed')):
        costs = purchase_costs(row)
        if (all(v is not None for v in row['cost_breakdown'].values())
                and costs['unallocated'] is not None and Decimal(costs['unallocated']) != 0):
            raise ValueError('Item prices plus shipping, tax and other fees, less discount, must match the documented total')


def recompute(state):
    """Derive paid spending once per record; never add an overlapping manual total."""
    totals, quantities, count, unresolved = {}, {}, 0, 0
    records = state.get('external_records', {}).values()
    for row in records:
        if row['status'] == 'void':
            continue
        unresolved += row['status'] == 'needs_review'
        paid = row['payment_status'] in {'paid', 'partial'}
        cost = row['kind'] in {'purchase', 'payment'} and row['direction'] == 'outgoing'
        refund = row['kind'] == 'refund' and row['direction'] == 'incoming'
        if paid and (cost or refund):
            amount = Decimal(row['paid_amount'] if row['paid_amount'] is not None else row['amount'])
            totals[row['currency']] = totals.get(row['currency'], Decimal(0)) + (-amount if refund else amount)
            count += 1
        if row['kind'] == 'purchase' and row['payment_status'] == 'paid':
            for item in row['items']:
                if item.get('part_id'):
                    quantities[item['part_id']] = quantities.get(item['part_id'], 0) + item['quantity']
    state['spending'] = {'by_currency': {c: float(v) for c, v in totals.items()}, 'payment_count': count,
                         'needs_review': unresolved, 'coverage': 'Recorded payments only; other project costs may be missing.'}
    metrics = state['metrics']
    if count or metrics.get('actual_source') == 'external_records':
        if metrics.get('actual_source') != 'external_records' and metrics.get('actual') is not None:
            metrics['reported_actual'] = metrics['actual']
        metrics.update(actual=state['spending']['by_currency'].get(metrics['currency'], 0),
                       actual_source='external_records', updated_at=now())
    for part in state['parts']:
        quantity = quantities.get(part['id'], 0)
        if not quantity and 'purchased_quantity' not in part:
            continue
        part['purchased_quantity'] = quantity
        if quantity > 0 and quantity >= part['quantity']:
            part.setdefault('sourcing_status_before_external', part['status'])
            part.update(status='purchased', purchase_status_source='external_records')
        elif part.get('purchase_status_source') == 'external_records':
            part['status'] = part.get('sourcing_status_before_external', 'to_source')
    enrich_costs(state, include_supply=False)


def apply_record(state, data, root, *, actor='Human', job_id=None, intake=False):
    """Validated upsert; caller owns the database transaction."""
    records = state.setdefault('external_records', {})
    old = records.get(data.get('id'))
    if data.get('id') and old is None:
        raise ValueError('External record no longer exists')
    if not old and data.get('key'):
        old = next((r for r in records.values() if r['key'] == data['key']), None)
    proposed = {**deepcopy(DEFAULTS), **deepcopy(old or {}),
                **{k: deepcopy(v) for k, v in data.items() if k in FIELDS}}
    if not proposed['key']:
        proposed['key'] = 'record:' + identifier()
    _validate(state, proposed, root)
    # A receipt re-upload or invoice/payment pair is one exchange, not another expense.
    candidates = []
    for other in records.values():
        if other is old or other['status'] == 'void':
            continue
        same_reference = (proposed['kind'] in {'purchase', 'payment'} and other['kind'] in {'purchase', 'payment'}
                          and proposed['counterparty'] and proposed['external_reference']
                          and proposed['counterparty'].casefold() == other['counterparty'].casefold()
                          and proposed['external_reference'].casefold() == other['external_reference'].casefold())
        financial_pair = proposed['kind'] in {'purchase', 'payment'} and other['kind'] in {'purchase', 'payment'}
        same_evidence = (bool(set(proposed['evidence_fingerprints']) & set(other.get('evidence_fingerprints', [])))
                         and (financial_pair or proposed['kind']==other['kind']=='refund'
                              or (intake and (proposed['kind'] == other['kind'] or other['kind'] in {'purchase','payment'}))))
        if other['key']==proposed['key'] or same_reference or same_evidence:
            candidates.append(other)
    if candidates:
        if old or len(candidates) != 1:
            raise ValueError('This evidence or transaction is already linked to another record; update that record instead')
        old = candidates[0]
        # Re-upload intake only appends evidence. It must not erase reconciled payment facts.
        if intake:
            proposed = {**deepcopy(DEFAULTS), **deepcopy(old)}
        else:
            proposed = {**deepcopy(DEFAULTS), **deepcopy(old),
                        **{k: deepcopy(v) for k, v in data.items() if k in FIELDS}, 'key': old['key']}
    if old:
        if not intake and data.get('expected_revision') != old['revision']:
            # A repeat of exactly the same normalized facts is harmless.
            if any(proposed[k] != old.get(k, DEFAULTS[k]) for k in FIELDS if k != 'evidence'):
                raise ValueError('External record changed. Reopen it before saving; do not overwrite newer facts.')
        if actor != 'Human' and not intake:
            if any(_contradicts_confirmation(k, old[k], proposed[k]) for k in old.get('human_fields', [])):
                raise ValueError('Newer human-confirmed external facts take precedence; report the discrepancy for review')
        # Preserve prior evidence when a later document/payment is added.
        proposed['evidence'] = list({(r['kind'], r['target']): r for r in old['evidence'] + data.get('evidence', [])}.values())
    _validate(state, proposed, root)
    supply.validate_links(state, proposed, old)
    if old and all(proposed[k] == old.get(k, DEFAULTS[k]) for k in FIELDS):
        return old
    at = now()
    proposed.update(id=old['id'] if old else identifier(), revision=(old['revision'] if old else 0) + 1,
                    created_at=old['created_at'] if old else at, updated_at=at)
    proposed['human_fields'] = list(old.get('human_fields', [])) if old else []
    if actor == 'Human' and not intake:
        proposed['human_fields'] = sorted(set(proposed['human_fields']) | {
            k for k in data if k in FIELDS and k not in {'evidence', 'key'}
            and proposed[k] not in ('', None, [], 'unknown', 'not_applicable')})
    for index, item in enumerate(proposed['items']):
        if not item.get('part_id'):
            earlier = (old or {}).get('items', [])
            part_id = earlier[index].get('part_id') if index < len(earlier) and earlier[index]['name'] == item['name'] else None
            item['part_id'] = part_id or identifier()
            if not part_id:
                state['parts'].append({'id': item['part_id'], 'name': item['name'], 'specification': item.get('specification', ''),
                    'url': item.get('url', ''), 'quantity': item['quantity'],
                    'unit_price': None,
                    'currency': proposed['currency'] or state['metrics']['currency'], 'status': 'to_source',
                    **({'unit': item['unit']} if proposed['supply'] else {})})
        part=next(p for p in state['parts'] if p['id']==item['part_id'])
        for ref in proposed['evidence']:
            if ref['kind']=='artifact' and not any(r['target']==ref['target'] for r in part.get('attachments',[])):
                part.setdefault('attachments',[]).append({**ref,'added_at':at,'added_by':actor})
        for ref in proposed['evidence']:
            if ref['kind'] == 'document':
                doc = state['documents'][ref['target'].split('@')[0]]
                if item['part_id'] not in doc['part_ids']:
                    doc['part_ids'].append(item['part_id'])
                    doc['revision'] += 1
                    doc['history'].append({'at':at, 'actor':actor, 'operation':'attach', 'version':doc['version'],
                                           'part_ids':list(doc['part_ids']), 'job_id':job_id})
    proposed['history'] = deepcopy((old or {}).get('history', [])) + [
        {'at':at, 'actor':actor, 'job_id':job_id, 'revision':proposed['revision'],
         'fields':{k:deepcopy(proposed[k]) for k in FIELDS}}]
    records[proposed['id']] = proposed
    recompute(state)
    changed = {field for field in FIELDS if old and old.get(field, DEFAULTS[field]) != proposed.get(field)}
    title = ('Delivery / transfer updated' if 'fulfillment_status' in changed
             and changed <= {'fulfillment_status', 'evidence'} else
             'External record updated' if old else 'External evidence recorded')
    event(state, 'procuring', title,
          f'{proposed["title"]} · {proposed["id"]} · revision {proposed["revision"]} · {record_change_summary(old, proposed)}')
    state['activity'][-1].update(external_record_id=proposed['id'], external_revision=proposed['revision'])
    return proposed


def register_document(state, document, root):
    """Intake is synchronous, including when agent work is paused or unavailable."""
    from .documents import reference
    if document.get('evidence_source') != 'external':
        return None
    existing = next((r for r in state.get('external_records', {}).values()
                     if any(e['kind'] == 'document' and e['target'].split('@')[0] == document['id'] for e in r['evidence'])), None)
    kind=document.get('external_kind', 'file_transfer')
    payload = {'key': 'document:' + document['id'], 'title': document['title'],
               'kind':kind, 'direction': 'outgoing' if kind in {'purchase','payment'} else 'incoming',
               'summary': document['summary'], 'evidence':[reference(document)],
               'fulfillment_status':'received' if kind=='file_transfer' else 'unknown'}
    if existing:
        payload = {'id':existing['id'], 'evidence':[reference(document)]}
    return apply_record(state, payload, root, actor='File intake', intake=True)


def save(workspace, slug, data):
    request_id = text(data.get('request_id'), 'Submission identifier', 100)
    signature = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    def update(state):
        requests = state.setdefault('external_requests', {})
        if request_id in requests:
            old = requests[request_id]
            if old['signature'] != signature:
                raise ValueError('Submission identifier belongs to different external changes')
            return state['external_records'][old['id']]
        row = apply_record(state, data, workspace.location(slug))
        requests[request_id] = {'signature':signature, 'id':row['id']}
        return row
    return workspace.mutate(slug, update)
