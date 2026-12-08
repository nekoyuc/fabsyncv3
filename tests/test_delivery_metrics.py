"""Delivery measures distinguish saved evidence from elapsed wall time."""
import unittest

from fab_sync.web.delivery_metrics import project_delivery_metrics, timestamp


def at(hour):
    return f'2026-01-02T{hour:02}:00:00+00:00'


def workflow(hour, status):
    return {'at': at(hour), 'activities': [{'key': 'setup', 'status': status}]}


class DeliveryMetricsTests(unittest.TestCase):
    def test_measures_verified_results_and_counts_overlapping_recorded_waits_once(self):
        drivers = [{'outcome_key': key, 'activity': 'setup'} for key in ('frame', 'capture')]
        state = {
            'jobs': [{'channel': 'orchestrator', 'started_at': at(8)},
                     {'channel': 'owner', 'started_at': at(9), 'completion_handoff': {'status': 'reviewed'}}],
            'result_packages': {'draft': {'id': 'draft', 'at': at(10)},
                                'proof': {'id': 'proof', 'at': at(13), 'delivery_milestone': 'First photo'}},
            'decisions': [
                {'headline': 'Does the lens fit?', 'outcome_key': 'frame', 'request_kind': 'observation'},
                {'headline': 'Does the lens fit?', 'outcome_key': 'frame', 'request_kind': 'observation'},
                {'headline': 'Choose the view', 'request_kind': 'decision', 'answered_at': at(9)},
            ],
            'coordination_plan': {'at': at(9), 'delivery': {'date_drivers': drivers}},
            'outcomes': {
                'frame': {'workflow_history': [workflow(8, 'blocked')], 'workflow': workflow(11, 'ready')},
                'capture': {'workflow_history': [workflow(10, 'blocked')], 'workflow': workflow(12, 'ready')},
            },
            'workshop_replies': {
                'a1': {'request_id': 'a', 'package_version': 1, 'package_acceptance': 'operator_accepted'},
                'b1': {'request_id': 'b', 'package_version': 1, 'package_acceptance': 'rejected'},
                'b2': {'request_id': 'b', 'package_version': 2, 'package_acceptance': 'operator_accepted'},
                'c1': {'request_id': 'c', 'package_version': 1, 'package_acceptance': 'unrecorded'},
            },
        }
        result = project_delivery_metrics(state, now=timestamp(at(14)))
        self.assertEqual(result['first_verified_result']['id'], 'proof')
        self.assertEqual(result['first_verified_result']['elapsed_seconds'], 5 * 3600)
        self.assertEqual(result['recorded_driver_wait_seconds'], 3 * 3600)
        self.assertEqual(result['repeated_question_titles'], 1)
        self.assertEqual(result['client_decisions_answered'], 1)
        self.assertEqual(result['orchestrator_jobs_started'], 1)
        self.assertEqual(result['technical_reviews_recorded'], 1)
        self.assertEqual(result['print_packages_assessed'], 2)
        self.assertEqual(result['print_packages_accepted_first_version'], 1)

    def test_unknown_milestone_and_wait_remain_unknown(self):
        result = project_delivery_metrics({}, now=timestamp(at(14)))
        self.assertIsNone(result['first_verified_result'])
        self.assertIsNone(result['recorded_driver_wait_seconds'])
