"""The Booth 9 pilot must reach both the prompt and the exact requester catalog."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fab_sync.app_server import AppServerError
from fab_sync.project_registry import write_json
from fab_sync.web.agents import CodexProvider
from fab_sync.web.isolation import capability_overrides, validate_catalog
from fab_sync.web.v3_protocol import instructions
from fab_sync.workshop_contract import PILOT_SCHEMAS, SCHEMAS


class DiscoveryClient:
    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def initialize(self):
        pass

    def request(self, *args, **kwargs):
        return {'config': {}}


class WorkshopPilotWiringTests(unittest.TestCase):
    def test_only_enrolled_execution_jobs_receive_pilot_context(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            write_json(root / 'state/v3.json', {'workshop_pilot_projects': ['enrolled']})
            provider = CodexProvider(root)
            with (patch('fab_sync.web.agents.GuideClient', DiscoveryClient),
                  patch('fab_sync.web.agents.CoordinationClient', DiscoveryClient),
                  patch('fab_sync.web.agents.effective_integration_inventory', return_value={}),
                  patch.object(provider, '_run_instance', side_effect=lambda client, *args: client.capability_context)):
                for slug, channel, expected in [('enrolled', 'orchestrator', True), ('enrolled', 'owner', True),
                                                ('enrolled', 'guide', False), ('enrolled', 'discussion', False),
                                                ('ordinary', 'orchestrator', False)]:
                    with self.subTest(slug=slug, channel=channel):
                        job = {'id': 'fixture', 'v3': True, 'channel': channel}
                        context = provider({'slug': slug, 'path': directory}, job, None, None)
                        self.assertIs(context['workshop_pilot'], expected)
                        args = capability_overrides({'workshop': ('submit_print_request',)},
                                                    capability_context=context)['mcp_servers.workshop.args']
                        self.assertEqual('--recipient-pilot' in args, expected)
                        prompt = instructions(job, workshop_pilot=context['workshop_pilot'])
                        self.assertEqual('ask for the smallest one' in prompt, expected)
                        self.assertEqual('required_attachment_paths' in prompt, expected)

    def test_catalog_requires_the_exact_schema_for_the_selected_pilot_setting(self):
        tool = 'submit_print_request'
        allowed = {'workshop': (tool,)}
        for pilot, schemas in [(False, SCHEMAS), (True, PILOT_SCHEMAS)]:
            catalog = {'data': [{'name': 'workshop', 'tools': {tool: {'inputSchema': schemas[tool]}}}]}
            validate_catalog(catalog, allowed, workshop_pilot=pilot)
            with self.assertRaises(AppServerError):
                validate_catalog(catalog, allowed, workshop_pilot=not pilot)
