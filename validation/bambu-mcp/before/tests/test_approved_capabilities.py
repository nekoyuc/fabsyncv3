from copy import deepcopy
from pathlib import Path
import json
import unittest

from fab_sync.app_server import AppServerError
from fab_sync.web.isolation import (approved_tools,capability_overrides,isolation_overrides,validate_catalog)
from fab_sync.mcp_protocol import serve,ToolResult
from fab_sync.capability_mcp import web_tool
from capability_fixture import catalog


class ApprovedCapabilityTests(unittest.TestCase):
    def test_modeling_is_only_available_to_outcome_owners(self):
        for job in ({'channel':'guide'},{'channel':'orchestrator'}, {'channel':'owner'}):
            self.assertEqual(approved_tools(job),{'fabsync_web':('open_url','assignment_status')})
        self.assertEqual(approved_tools({'channel':'owner','outcome_key':'model'}),
            {'fabsync_web':('open_url','assignment_status'),'fabsync_blender':('create_model','create_scene','render_scene','encode_video')})

    def test_application_owned_launchers_clear_environment_and_pin_toolsets(self):
        allowed=approved_tools({'channel':'owner','outcome_key':'model'})
        config=isolation_overrides({'mcp_servers':['unrelated'],'plugins':['creative@remote'],
            'plugin_mcp_servers':['fabsync_web','creative_production_mcp']},allowed,'/tmp/owner')
        self.assertIs(config['mcp_servers.unrelated.enabled'],False)
        self.assertIs(config['plugins.creative@remote.mcp_servers.fabsync_web.enabled'],False)
        for server,names in allowed.items():
            prefix='mcp_servers.'+server+'.'
            self.assertTrue(config[prefix+'enabled']);self.assertTrue(config[prefix+'required'])
            self.assertEqual(config[prefix+'enabled_tools'],list(names))
            self.assertEqual(config[prefix+'command'],'/usr/bin/env')
            self.assertEqual(config[prefix+'args'][:5],['-i','PATH=/usr/bin:/bin','HOME=/nonexistent','/usr/bin/python3','-I'])
            self.assertIn('/tmp/owner',config[prefix+'args'])

    def test_missing_extra_spoofed_or_changed_tools_block_inference(self):
        allowed=approved_tools({'channel':'owner','outcome_key':'model'})
        good=catalog('fabsync_web','fabsync_blender');validate_catalog(good,allowed)
        cases=[{'data':[]},catalog('fabsync_web'),{**good,'nextCursor':'hidden'}]
        extra=deepcopy(good);extra['data'].append({'name':'unexpected','tools':{}});cases.append(extra)
        extra=deepcopy(good);extra['data'][0]['tools']['execute_script']={};cases.append(extra)
        changed=deepcopy(good);changed['data'][0]['tools']['open_url']['inputSchema']['properties']['code']={'type':'string'};cases.append(changed)
        duplicate=deepcopy(good);duplicate['data'].append(duplicate['data'][0]);cases.append(duplicate)
        missing=deepcopy(good);del missing['data'][1]['tools']['render_scene'];cases.append(missing)
        changed=deepcopy(good);changed['data'][1]['tools']['create_scene']['inputSchema']['additionalProperties']=True;cases.append(changed)
        for case in cases:
            with self.subTest(case=case),self.assertRaises(AppServerError):validate_catalog(case,allowed)

    def test_unknown_capability_or_modeling_without_output_is_rejected(self):
        with self.assertRaises(ValueError):capability_overrides({'unknown':('run',)},'/tmp')
        with self.assertRaises(ValueError):capability_overrides({'fabsync_web':('execute',)},'/tmp')
        with self.assertRaises(ValueError):capability_overrides(approved_tools({'channel':'owner','outcome_key':'model'}))

    def test_only_known_disabled_metadata_rows_can_have_zero_tools(self):
        allowed=approved_tools({'channel':'orchestrator'})
        value=catalog('fabsync_web');value['data'].append({'name':'codex_apps','tools':{}})
        with self.assertRaises(AppServerError):validate_catalog(value,allowed)
        validate_catalog(value,allowed,{'codex_apps'})
        value['data'][-1]['tools']={'unexpected':{}}
        with self.assertRaises(AppServerError):validate_catalog(value,allowed,{'codex_apps'})

    def test_screenshot_is_image_content_and_text_stays_structured(self):
        import io
        from unittest.mock import patch
        request={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'open_url','arguments':{'url':'https://example.org/'}}}
        output=io.StringIO()
        with patch('fab_sync.url_reader.open_url',return_value={'text':'Untrusted source','screenshot_base64':'aW1hZ2U='}):
            serve([web_tool()],server_name='fixture',version='1',input_stream=io.StringIO(json.dumps(request)+'\n'),output_stream=output)
        result=json.loads(output.getvalue())['result']
        self.assertEqual(result['structuredContent'],{'text':'Untrusted source'})
        self.assertEqual(result['content'][1],{'type':'image','mimeType':'image/png','data':'aW1hZ2U='})
