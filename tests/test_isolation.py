import json
from pathlib import Path
import sys
import threading
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests_v1'))
from test_web import WebFixture
import test_web as legacy
from unittest.mock import patch
from fab_sync.app_server import AppServerError
from fab_sync.web.agents import CodexProvider,CoordinationClient
from fab_sync.web.isolation import (integration_inventory,isolation_overrides,catalog_diagnostic,
                                   installed_plugin_ids,effective_integration_inventory)
from capability_fixture import catalog as approved_catalog

class IsolationTests(WebFixture):
 def setUp(self):
  super().setUp();(self.repo/'state/v3.json').write_text('{}')
 def client(self,catalog,inventory):
  client=legacy.AgentAccessTests.fake_client(self);original=client.request
  def request(method,params,**kwargs):
   if method=='config/read':
    client.calls.append((method,params));return {'config':inventory}
   if method=='plugin/list':
    client.calls.append((method,params));client.inventory_loaded=True
    return {'marketplaces':[{'plugins':[{'id':'late-remote@remote','installed':True,'enabled':True}]}]}
   if method=='mcpServerStatus/list':
    assert client.inventory_loaded, 'Catalog must be checked after effective plugin discovery'
    client.calls.append((method,params))
    return catalog if params.get('threadId') else {'data':[{'name':'bundled-server','tools':{}}]}
   if method=='thread/resume':
    client.calls.append((method,params));return {'thread':{'id':'same-fixture-thread'}}
   return original(method,params,**kwargs)
  client.request=request;return client
 def run_case(self,resume,catalog):
  config={'mcp_servers':{'fixture':{'enabled':True,'env':{'TOKEN':'SECRET'}}},
          'plugins':{'fixture@catalog':{'enabled':True}},'apps':{'fixture_app':{'enabled':True}}}
  c=self.client(catalog if catalog.get('data') or catalog.get('nextCursor') else approved_catalog('fabsync_web','fabsync_knowledge','fabsync_resources','workshop',project_wait=True),config);events=[]
  job={'id':'isolation-test','channel':'orchestrator','role':'orchestrator','prompt':'Fixture only',
       'v3':True,'writable_directory':str(self.project)}
  if resume:job['session_id']='same-fixture-thread'
  try:CodexProvider(self.repo)._turn(c,self.workspace.snapshot('lamp'),job,lambda k,d:events.append((k,d)),threading.Event())
  except AppServerError:
   if not(any(v.get('tools') for v in catalog.get('data',[])) or catalog.get('nextCursor')):raise
  return c,events
 def test_full_denial_on_start_and_same_thread_resume(self):
  for resume in (False,True):
   with self.subTest(resume=resume):
    c,_=self.run_case(resume,{'data':[]});calls=dict(c.calls)
    p=calls['thread/resume' if resume else 'thread/start']
    for key in ['mcp_servers.fixture.enabled','plugins.fixture@catalog.enabled','plugins.late-remote@remote.enabled','plugins.late-remote@remote.mcp_servers.bundled-server.enabled','apps.fixture_app.enabled','apps._default.enabled']:
     self.assertIs(p['config'][key],False)
    self.assertIs(p['config']['mcp_servers.fabsync_web.enabled'],True)
    self.assertIs(p['config']['features.plugins'],False)
    self.assertIs(p['config']['features.apps'],False)
    self.assertEqual(p['config']['mcp_servers.fabsync_web.enabled_tools'],['open_url','assignment_status','project_wait_review'])
    self.assertIs(calls['turn/start']['sandboxPolicy']['networkAccess'],False)
    if resume:self.assertEqual(p['threadId'],'same-fixture-thread');self.assertNotIn('thread/start',calls)
 def test_tools_and_cursor_still_block_both_paths_before_turn(self):
  for resume in (False,True):
   for catalog in [{'data':[{'name':'unexpected','tools':{'read':{'description':'SECRET','inputSchema':{'TOKEN':'SECRET'}}}}]}, {'data':[],'nextCursor':'SECRET_CURSOR'}]:
    with self.subTest(resume=resume,catalog=catalog):
     c,events=self.run_case(resume,catalog)
     self.assertNotIn('turn/start',dict(c.calls))
     diagnostic=next(d['tool_isolation_diagnostic'] for k,d in events if 'tool_isolation_diagnostic' in d)
     text=json.dumps(diagnostic);self.assertNotIn('SECRET',text);self.assertNotIn('inputSchema',text)
 def test_sanitizer_drops_arbitrary_values(self):
  d=catalog_diagnostic({'data':[{'name':'https://host/?token=SECRET','tools':{'read':{'token':'SECRET'},'bad\nSECRET':{}}}], 'nextCursor':'SECRET'})
  self.assertNotIn('SECRET',json.dumps(d));self.assertTrue(d['has_next_cursor']);self.assertEqual(d['servers'][0]['tool_count'],2)
 def test_missing_rollout_rebuilds_session_and_checks_catalog_before_turn(self):
  for valid in (False,True):
   with self.subTest(valid=valid):
    catalog=approved_catalog('fabsync_web','fabsync_knowledge','fabsync_resources','workshop',project_wait=True) if valid else {'data':[{'name':'unexpected','tools':{'read':{}}}]}
    c=self.client(catalog,{});original=c.request;events=[]
    def request(method,params,**kwargs):
     if method=='thread/resume':
      c.calls.append((method,params))
      raise AppServerError('thread/resume failed: no rollout found for thread id empty-session')
     return original(method,params,**kwargs)
    c.request=request
    job={'id':'rebuild','channel':'orchestrator','role':'orchestrator','prompt':'Continue',
         'v3':True,'session_id':'empty-session','writable_directory':str(self.project)}
    try:CodexProvider(self.repo)._turn(c,self.workspace.snapshot('lamp'),job,lambda k,d:events.append((k,d)),threading.Event())
    except AppServerError:
     if valid:raise
    calls=dict(c.calls)
    self.assertIn('thread/start',calls)
    self.assertEqual('turn/start' in calls,valid)
    sessions=[d['session_id'] for _,d in events if 'session_id' in d]
    self.assertEqual(len(sessions),int(valid))
 def test_process_and_thread_share_complete_denial_set(self):
  inv={'mcp_servers':['fixture'],'plugins':['fixture@catalog'],'apps':['fixture_app'],
       'plugin_mcp_servers':['bundled-server']}
  client=CoordinationClient(project_root=self.repo,run_root=self.project);client.disabled_integrations=inv
  command=client.command();overrides=isolation_overrides(inv)
  for key,value in overrides.items():self.assertIn(key+'='+json.dumps(value),command)
  self.assertEqual(integration_inventory({},inv)['apps'],['_default','fixture_app'])
 def test_effective_inventory_unions_installed_disabled_duplicates_and_configured(self):
  response={'marketplaces':[{'plugins':[
      {'id':'remote@catalog','installed':True,'enabled':True},
      {'id':'disabled@catalog','installed':True,'enabled':False},
      {'id':'public-not-installed@catalog','installed':False,'enabled':True},
      {'id':'remote@catalog','installed':True,'enabled':True}]}]}
  ids=installed_plugin_ids(response)
  self.assertEqual(ids,['disabled@catalog','remote@catalog'])
  inv=integration_inventory({'plugins':{'configured-uninstalled@local':{}}},
                            {'plugins':['prior@local']},ids)
  self.assertEqual(inv['plugins'],['configured-uninstalled@local','disabled@catalog','prior@local','remote@catalog'])
 def test_incomplete_inventory_fails_without_sensitive_error_values(self):
  for response in ({}, {'marketplaces':None}, {'marketplaces':[{}]},
       {'marketplaces':[],'marketplaceLoadErrors':[{'message':'SECRET'}]},
       {'marketplaces':[{'plugins':[{'id':'bad\nSECRET','installed':True}]}]},
       {'marketplaces':[{'plugins':[{'id':'x','installed':'true'}]}]}):
   with self.subTest(response=response):
    with self.assertRaises(AppServerError) as cm:installed_plugin_ids(response)
    self.assertNotIn('SECRET',str(cm.exception))
 def test_inventory_failure_prevents_thread_and_turn(self):
  c=self.client({'data':[]},{})
  original=c.request
  def request(method,params,**kw):
   if method=='plugin/list':return {'marketplaces':[],'marketplaceLoadErrors':[{'message':'SECRET'}]}
   return original(method,params,**kw)
  c.request=request
  job={'id':'inventory-failure','channel':'orchestrator','role':'orchestrator','prompt':'Fixture',
       'v3':True,'writable_directory':str(self.project)}
  with self.assertRaises(AppServerError):
   CodexProvider(self.repo)._turn(c,self.workspace.snapshot('lamp'),job,lambda *args:None,threading.Event())
  for method in ('thread/start','thread/resume','turn/start'):self.assertNotIn(method,dict(c.calls))
 def test_provider_refreshes_each_invocation_with_no_shared_inventory_cache(self):
  inventories=[];instances=[]
  class Discovery:
   def __init__(self,**kw):self.kw=kw
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def initialize(self):pass
   def request(self,method,params,**kw):
    if method=='config/read':return {'config':{'plugins':{'configured@local':{}}}}
    if method=='plugin/list':
     inventories.append(params)
     return {'marketplaces':[{'plugins':[{'id':f'remote{len(inventories)}@catalog','installed':True}]}]}
    if method=='mcpServerStatus/list':return {'data':[{'name':'bundled-server','tools':{}}]}
    raise AssertionError(method)
  class Worker(Discovery):
   def __init__(self,**kw):super().__init__(**kw);instances.append(self)
  provider=CodexProvider(self.repo)
  with patch('fab_sync.web.agents.GuideClient',Discovery), patch('fab_sync.web.agents.CoordinationClient',Worker), patch.object(provider,'_turn',return_value={'fixture':True}):
   for i in range(2):provider(self.workspace.snapshot('lamp'),{'channel':'orchestrator','writable_directory':str(self.project)},lambda *args:None,threading.Event())
  self.assertEqual(len(inventories),2)
  self.assertIn('remote1@catalog',instances[0].disabled_integrations['plugins'])
  self.assertIn('remote2@catalog',instances[1].disabled_integrations['plugins'])
  self.assertNotIn('remote1@catalog',instances[1].disabled_integrations['plugins'])
  self.assertFalse(hasattr(provider,'disabled_integrations'))
 def test_guide_loaded_remote_tool_still_blocks_before_turn(self):
  from fab_sync.web.guide import guide_turn
  c=self.client({'data':[{'name':'late-remote','tools':{'unexpected':{}}}]},{})
  job={'id':'guide','channel':'guide','prompt':'Fixture'}
  with self.assertRaisesRegex(AppServerError,'approved MCP capability inventory'):
   guide_turn(CodexProvider(self.repo),c,self.workspace.snapshot('lamp'),job,lambda *args:None,threading.Event())
  calls=dict(c.calls);self.assertNotIn('turn/start',calls)
  self.assertIs(calls['thread/start']['config']['plugins.late-remote@remote.enabled'],False)
  self.assertIs(calls['thread/start']['config']['plugins.late-remote@remote.mcp_servers.bundled-server.enabled'],False)

 def test_bundled_servers_include_empty_tools_all_pages_and_prior_names(self):
  calls=[]
  class Client:
   def request(self,method,params,**kw):
    calls.append((method,params))
    if method=='plugin/list':
     return {'marketplaces':[{'plugins':[{'id':'workspace@remote','installed':True,'enabled':True}]}]}
    if not params.get('cursor'):
     return {'data':[{'name':'creative_production_mcp','tools':{'creative_production_board':{'description':'SECRET'}}}], 'nextCursor':'SECRET_CURSOR'}
    return {'data':[{'name':'unreal-mcp','tools':{}}]}
  inv=effective_integration_inventory(Client(),{'plugins':{'local@market':{'mcp_servers':{'configured-server':{}}}}},
      [self.repo],{'plugin_mcp_servers':['previous-server']})
  self.assertEqual(inv['plugin_mcp_servers'],['configured-server','creative_production_mcp','previous-server','unreal-mcp'])
  self.assertNotIn('SECRET',json.dumps(inv))
  self.assertEqual(calls[-1][1]['cursor'],'SECRET_CURSOR')
  deny=isolation_overrides(inv)
  for plugin in ('workspace@remote','local@market'):
   for server in inv['plugin_mcp_servers']:
    self.assertIs(deny[f'plugins.{plugin}.mcp_servers.{server}.enabled'],False)
  self.assertNotIn('mcp_servers.creative_production_mcp.enabled',deny,
      'Do not create invalid top-level server configurations without a transport')

 def test_incomplete_server_inventory_prevents_thread_and_turn(self):
  for catalog in ({}, {'data':None}, {'data':[{'name':'https://host/SECRET'}]},
                  {'data':[],'nextCursor':{'SECRET':True}}, {'data':[],'nextCursor':'repeated'}):
   with self.subTest(catalog=catalog):
    c=self.client({'data':[]},{})
    original=c.request
    def request(method,params,**kw):
     if method=='mcpServerStatus/list':return catalog
     return original(method,params,**kw)
    c.request=request
    job={'id':'bad-server-inventory','channel':'orchestrator','role':'orchestrator',
         'prompt':'Fixture','v3':True,'writable_directory':str(self.project)}
    with self.assertRaisesRegex(AppServerError,'Effective MCP server inventory is incomplete') as cm:
     CodexProvider(self.repo)._turn(c,self.workspace.snapshot('lamp'),job,lambda *args:None,threading.Event())
    self.assertNotIn('SECRET',str(cm.exception))
    for method in ('thread/start','thread/resume','turn/start'):self.assertNotIn(method,dict(c.calls))
if __name__=='__main__':unittest.main()
