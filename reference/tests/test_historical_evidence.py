"""Exercise the reference HTTP historical consumer with incomplete local evidence."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from reference import app as service
from reference.storage import Store

ROOT = Path(__file__).resolve().parents[2]
AGENT = 'agentreg:research.example:history'
QUERY = '2026-07-15T10:01:00Z'


class HistoricalEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.db = Store(':memory:')
        self.patcher = patch.object(service, 'store', self.db)
        self.patcher.start()
        self.client = TestClient(service.app)
        self.path = f'/agents/{AGENT}/historical-resolution'
        status = json.loads((ROOT / 'examples/valid/status.json').read_text())
        status.update(record_id='status-active', record_type='status', agent_id=AGENT,
                      issued_at='2026-07-15T10:00:00Z', effective_from='2026-07-15T10:00:00Z',
                      effective_until=None, registration='active')
        self.status = status

    def tearDown(self):
        self.client.close()
        self.patcher.stop()
        self.db.db.close()

    def get(self, **extra):
        return self.client.get(self.path, params={'at': QUERY, **extra})

    def assert_unverified(self, response):
        self.assertEqual(response.status_code, 200)
        body = response.json()
        historical = json.loads((ROOT / 'schemas/historical-resolution.schema.json').read_text())
        status = json.loads((ROOT / 'schemas/status.schema.json').read_text())
        registry = Registry().with_resource(status['$id'], Resource.from_contents(status))
        Draft202012Validator(historical, registry=registry, format_checker=FormatChecker()).validate(body)
        self.assertEqual(body['reconstruction_status'], 'indeterminate')
        self.assertEqual(body['evidence']['integrity_status'], 'not_available')
        self.assertIsNone(body['evidence']['lineage_mechanism'])
        self.assertEqual(body['retention']['status'], 'indeterminate')
        self.assertEqual(body['historical_effect'], 'indeterminate')
        self.assertTrue(body['warnings'])
        return body

    def test_missing_status_is_not_success(self):
        self.assertEqual(self.get().status_code, 409)

    def test_single_status_never_proves_complete_integrity(self):
        self.assertEqual(self.client.post('/records', json=self.status).status_code, 201)
        body = self.assert_unverified(self.get())
        self.assertEqual(body['state_at_requested_time']['registration'], 'active')

    def test_later_revocation_does_not_become_historical_permission(self):
        self.client.post('/records', json=self.status)
        revoked = copy.deepcopy(self.status)
        revoked.update(record_id='status-revoked', registration='revoked',
                       issued_at='2026-07-15T10:02:00Z', effective_from='2026-07-15T10:02:00Z')
        self.client.post('/records', json=revoked)
        body = self.assert_unverified(self.get())
        self.assertEqual(body['state_at_requested_time']['registration'], 'active')
        self.assertEqual(body['current_state']['registration'], 'revoked')

    def test_backdated_correction_and_conflict_are_not_affirmative(self):
        self.client.post('/records', json=self.status)
        corrected = copy.deepcopy(self.status)
        corrected.update(record_id='status-correction', registration='revoked',
                         issued_at='2026-07-15T10:03:00Z', effective_from='2026-07-15T10:00:00Z')
        self.client.post('/records', json=corrected)
        self.assert_unverified(self.get())
        # This service has no authoritative recording-cutoff or correction algorithm.
        self.assertEqual(self.get(evidence_as_of='2026-07-15T10:02:00Z').status_code, 422)
        self.assertEqual(self.get(history_complete_through='2026-07-15T10:02:00Z').status_code, 422)


if __name__ == '__main__':
    unittest.main()
