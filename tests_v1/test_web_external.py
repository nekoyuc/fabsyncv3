"""External evidence intake, financial reconciliation, provenance and agent integration."""
import base64
from copy import deepcopy
import json
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from test_web import WebFixture, response
from fab_sync.web.documents import save as save_document
from fab_sync.web.external import save, apply_record, record_change_summary
from fab_sync.web.server import WebServer


class ExternalRecordTests(WebFixture):
    def upload(self, label='Light', **changes):
        return save_document(self.workspace,'lamp',{'request_id':'upload-'+label,'operation':'upload',
            'title':label+' receipt','summary':'Final payment receipt; human confirms payment completed.',
            'filename':label+'.pdf','content_base64':base64.b64encode(('%PDF-1.4 '+label).encode()).decode(),
            'evidence_source':'external','external_kind':'purchase',**changes})

    def purchase(self, document, name='Light', amount='18.12', **changes):
        state=self.workspace.snapshot('lamp')
        intake=state['external_records'][document['external_record_id']]
        return {'id':intake['id'],'expected_revision':intake['revision'],'title':name,'kind':'purchase',
            'direction':'outgoing','counterparty':'Supplier '+name,'external_reference':'order-'+name,
            'amount':amount,'currency':'USD','payment_status':'paid','payment_basis':'Human confirms this final receipt is paid.',
            'status':'recorded','evidence':[document['reference']],
            'items':[{'name':name,'quantity':1,'unit_price':'16.68' if name=='Light' else '24.99','part_id':''}],**changes}

    def write(self, data, request='record-1'):
        return save(self.workspace,'lamp',{**data,'request_id':request})

    def test_intake_is_immediate_idempotent_and_independent_of_running_agents(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        before=self.workspace.snapshot('lamp')
        doc=self.upload()
        self.assertEqual(doc,self.upload())
        state=self.workspace.snapshot('lamp');record=state['external_records'][doc['external_record_id']]
        self.assertEqual(record['payment_status'],'unknown')
        self.assertEqual(record['evidence'][0]['target'],doc['id']+'@1')
        self.assertEqual(state['metrics'],before['metrics'])
        self.assertEqual(state['jobs'],before['jobs'])
        self.assertEqual(state['parts'],before['parts'])
        self.assertEqual(len(state['external_records']),1)
        self.assertEqual(self.workspace.artifacts('lamp')[0].get('evidence_source'),'external')
        note=save_document(self.workspace,'lamp',{'request_id':'note','operation':'note','title':'Team notes','body':'Internal draft','evidence_source':'team'})
        self.assertNotIn('external_record_id',note)

    def test_two_paid_receipts_create_parts_and_derive_spend_once_including_shipping(self):
        light=self.upload();camera=self.upload('Camera')
        light_payload=self.purchase(light)
        row=self.write(light_payload);self.write(self.purchase(camera,'Camera','34.99'),'camera')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['metrics']['actual'],53.11)
        self.assertEqual(state['spending']['by_currency'],{'USD':53.11})
        self.assertEqual(state['spending']['payment_count'],2)
        parts=[p for p in state['parts'] if p['name'] in {'Light','Camera'}]
        self.assertEqual(len(parts),2)
        self.assertTrue(all(p['status']=='purchased' and p['purchased_quantity']==1 for p in parts))
        self.assertTrue(all(r['fulfillment_status']=='unknown' for r in state['external_records'].values()))
        self.assertEqual(self.write(light_payload,request='record-1')['id'],row['id'])
        # A fresh upload of the same receipt adds a source reference, not another expense.
        duplicate=self.upload('Copy',content_base64=base64.b64encode(b'%PDF-1.4 Light').decode())
        state=self.workspace.snapshot('lamp')
        self.assertEqual(duplicate['external_record_id'],row['id'])
        self.assertEqual(len(state['external_records']),2)
        self.assertEqual(state['metrics']['actual'],53.11)
        self.assertEqual(len(state['documents'][light['id']]['part_ids']),1)

    def test_invoice_then_receipt_updates_the_same_exchange_and_keeps_both_sources(self):
        invoice=self.upload();payload=self.purchase(invoice,payment_status='unpaid',payment_basis='',items=[])
        row=self.write(payload)
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['actual'])
        receipt=self.upload('Payment',evidence_source='team')
        row=self.write({'id':row['id'],'expected_revision':row['revision'],'payment_status':'paid',
                        'payment_basis':'Paid receipt plus human confirmation','evidence':[receipt['reference']]},'paid')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(len(state['external_records']),1)
        self.assertEqual(len(row['evidence']),2)
        self.assertEqual(state['metrics']['actual'],18.12)
        self.assertEqual(len(row['history']),3)

    def test_partial_payment_refund_and_multiple_currencies_are_not_double_counted(self):
        doc=self.upload();row=self.write(self.purchase(doc,amount='10',paid_amount='3',payment_status='partial',items=[]))
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],3)
        row=self.write({'id':row['id'],'expected_revision':row['revision'],'payment_status':'paid','paid_amount':'10'},'settled')
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],10)
        refund=self.upload('Refund',evidence_source='team')
        refunded=self.write({'key':'refund-1','kind':'refund','direction':'incoming','title':'Partial refund',
                            'payment_status':'paid','amount':'2','currency':'USD','payment_basis':'Refund confirmed',
                            'related_record_id':row['id'],'evidence':[refund['reference']]},'refund')
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],8)
        foreign=self.upload('Euro');self.write(self.purchase(foreign,'Euro','20',currency='EUR',items=[]),'eur')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['spending']['by_currency'],{'USD':8,'EUR':20})
        self.assertEqual(state['metrics']['actual'],8)
        # A second refund key cannot make the same refund count twice.
        with self.assertRaises(ValueError):
            self.write({'key':'duplicate-refund','kind':'refund','direction':'incoming','title':'Duplicate refund',
                         'payment_status':'paid','amount':'2','currency':'USD','payment_basis':'Same refund',
                         'evidence':[refund['reference']]},'bad-refund')
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],8)

    def test_manual_total_is_preserved_separately_and_not_added_to_receipts(self):
        self.workspace.mutate('lamp',lambda s:s['metrics'].update(actual=100))
        self.write(self.purchase(self.upload()))
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['metrics']['actual'],18.12)
        self.assertEqual(state['metrics']['reported_actual'],100)
        self.workspace.action('lamp','metrics',{'actual':'120','currency':'USD'})
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['metrics']['actual'],18.12)
        self.assertEqual(state['metrics']['reported_actual'],120)

    def test_corrections_and_voiding_preserve_history_and_recompute_parts(self):
        row=self.write(self.purchase(self.upload()))
        corrected=self.write({'id':row['id'],'expected_revision':row['revision'],'amount':'19','payment_basis':'Corrected final total'},'correction')
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],19)
        void=self.write({'id':row['id'],'expected_revision':corrected['revision'],'status':'void'},'void')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['metrics']['actual'],0)
        self.assertEqual(len(void['history']),4)
        part=next(p for p in state['parts'] if p['id']==void['items'][0]['part_id'])
        self.assertEqual(part['status'],'to_source')
        self.assertEqual(part['purchased_quantity'],0)

    def test_delivery_change_preserves_payment_history_and_has_specific_activity(self):
        row=self.write(self.purchase(self.upload()))
        before=deepcopy(row)
        spending=deepcopy(self.workspace.snapshot('lamp')['spending'])
        payload={'id':row['id'],'expected_revision':row['revision'],'fulfillment_status':'received'}
        received=self.write(payload,'received')
        state=self.workspace.snapshot('lamp')
        self.assertEqual(received['revision'],3)
        self.assertEqual(received['history'][:-1],before['history'])
        self.assertEqual(received['history'][-2]['fields']['fulfillment_status'],'unknown')
        self.assertEqual(received['history'][-1]['fields']['fulfillment_status'],'received')
        self.assertEqual(state['spending'],spending)
        self.assertEqual(received['payment_basis'],before['payment_basis'])
        activity=state['activity'][-1]
        self.assertEqual(activity['title'],'Delivery / transfer updated')
        self.assertIn('Delivery / transfer: Unconfirmed → Received',activity['detail'])
        self.assertNotIn('paid',activity['detail'])
        self.assertEqual(activity['external_record_id'],row['id'])
        self.assertEqual(activity['external_revision'],3)
        # A retry and an unchanged save must not invent another receipt event or revision.
        self.assertEqual(self.write(payload,'received')['revision'],3)
        self.write({'id':row['id'],'expected_revision':3,'fulfillment_status':'received'},'unchanged')
        self.assertEqual(self.workspace.snapshot('lamp')['activity'],state['activity'])

    def test_generic_change_summary_covers_financial_text_and_evidence_changes(self):
        self.assertEqual(record_change_summary(None,{}),'Record created')
        self.assertEqual(record_change_summary({'title':'Same'},{'title':'Same'}),'No field changes')
        before={'amount':'18.12','currency':'USD','payment_status':'paid','summary':'Before','items':[], 'evidence':[]}
        after={**before,'amount':'19','summary':'Corrected','evidence':[{'kind':'artifact','target':'receipt.txt'}]}
        summary=record_change_summary(before,after)
        self.assertIn('Documented total: USD 18.12 → USD 19',summary)
        self.assertIn('Summary updated',summary)
        self.assertIn('Evidence updated',summary)
        self.assertNotIn('Payment:',summary)
        separate=record_change_summary({'paid_amount':None,'currency':'USD'}, {'paid_amount':'10','currency':'USD'})
        self.assertIn('Separate paid amount: Not separately recorded → USD 10',separate)

    def test_agent_can_record_confirmed_payment_and_cannot_overwrite_human_facts(self):
        doc=self.upload();payload=self.purchase(doc)
        runtime=self.runtime(lambda *args:response(decisions=[],external_updates=[payload]))
        task=runtime.submit('lamp','owner','Reconcile the confirmed paid receipt')
        state=self.wait_for(lambda s:s['jobs'][-1]['status']=='complete')
        row=state['external_records'][doc['external_record_id']]
        self.assertEqual(state['metrics']['actual'],18.12)
        self.assertEqual(row['history'][-1]['job_id'],task['id'])
        # Human correction takes precedence even when an agent knows the current revision.
        row=self.write({'id':row['id'],'expected_revision':row['revision'],'amount':'20','payment_basis':'Human correction'},'correct')
        before=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'human-confirmed'):
            self.workspace.mutate('lamp',lambda s:apply_record(s,{'id':row['id'],'expected_revision':row['revision'],'amount':'18'},self.project,actor='research manager',job_id='old'))
        self.assertEqual(self.workspace.snapshot('lamp')['metrics'],before['metrics'])

    def test_invalid_evidence_and_conflicting_revisions_do_not_commit_financial_changes(self):
        doc=self.upload();payload=self.purchase(doc)
        bad=deepcopy(payload);bad['evidence']=[{'kind':'document','target':doc['id'],'label':'Unpinned'}]
        with self.assertRaises(ValueError):self.write(bad)
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['actual'])
        row=self.write(payload)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.write({'id':row['id'],'expected_revision':1,'amount':'99'},'stale')
        bad=deepcopy(row);bad.update(id='',key='duplicate',expected_revision=0)
        self.assertEqual(self.write(bad,'duplicate')['id'],row['id'])
        self.assertEqual(self.workspace.snapshot('lamp')['metrics']['actual'],18.12)

    def test_native_file_transfer_and_physical_delivery_have_distinct_records(self):
        source=self.project/'artifacts/supplier.txt';source.write_text('Supplied drawing and packing list')
        evidence=[{'kind':'artifact','target':'artifacts/supplier.txt','label':'Supplier file'}]
        transferred=self.write({'key':'transfer','kind':'file_transfer','title':'Supplier drawing received',
                                'direction':'incoming','evidence':evidence,'payment_status':'not_applicable'},'transfer')
        delivered=self.write({'key':'delivery','kind':'delivery','title':'Package delivered','direction':'incoming',
                              'evidence':evidence,'fulfillment_status':'received','payment_status':'not_applicable',
                              'related_record_id':transferred['id']},'delivery')
        self.assertNotEqual(transferred['id'],delivered['id'])
        self.assertEqual(len(self.workspace.snapshot('lamp')['external_records']),2)
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['actual'])

    def test_external_api_requires_local_token_and_is_idempotent(self):
        doc=self.upload();payload={**self.purchase(doc),'request_id':'api-save'}
        runtime=self.runtime(lambda *args:response());server=WebServer(('127.0.0.1',0),self.workspace,runtime)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        base='http://127.0.0.1:'+str(server.server_port)
        url=base+'/api/projects/lamp/external-records'
        headers={'Content-Type':'application/json'}
        with self.assertRaises(HTTPError):urlopen(Request(url,data=json.dumps(payload).encode(),headers=headers))
        headers['X-FabSync-Token']=server.token
        with urlopen(Request(url,data=json.dumps(payload).encode(),headers=headers)) as r:row=json.load(r)
        with urlopen(Request(url,data=json.dumps(payload).encode(),headers=headers)) as r:self.assertEqual(json.load(r)['id'],row['id'])
        with urlopen(url+'/'+row['id']) as r:self.assertEqual(json.load(r)['payment_status'],'paid')

    def test_new_document_version_preserves_paid_facts_and_exact_old_evidence(self):
        doc=self.upload();row=self.write(self.purchase(doc))
        state=self.workspace.snapshot('lamp');document=state['documents'][doc['id']]
        newer=save_document(self.workspace,'lamp',{'request_id':'replace','operation':'upload',
            'title':document['title'],'summary':document['summary'],'expected_revision':document['revision'],
            'filename':'revised-receipt.pdf','content_base64':base64.b64encode(b'%PDF-1.4 updated receipt').decode()},doc['id'])
        state=self.workspace.snapshot('lamp');record=state['external_records'][row['id']]
        self.assertEqual(newer['external_record_id'],row['id'])
        self.assertEqual(record['payment_status'],'paid')
        self.assertEqual(state['metrics']['actual'],18.12)
        self.assertEqual([r['target'] for r in record['evidence']],[doc['id']+'@1',doc['id']+'@2'])
        self.assertEqual(len([p for p in state['parts'] if p['name']=='Light']),1)

    def test_changed_evidence_cannot_establish_a_new_payment(self):
        doc=self.upload();state=self.workspace.snapshot('lamp');document=state['documents'][doc['id']]
        (self.project/document['versions'][0]['path']).write_text('Changed outside the app')
        with self.assertRaisesRegex(ValueError,'changed outside'):
            self.write(self.purchase(doc))
        self.assertIsNone(self.workspace.snapshot('lamp')['metrics']['actual'])
