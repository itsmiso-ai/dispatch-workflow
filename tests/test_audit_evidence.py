import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import audit_evidence, create_audit_issue, select_audit_repos


class AuditEvidenceTests(unittest.TestCase):
    def test_completed_cli_cannot_advance_without_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'rotation.json'
            original = '{"repos":{"org/repo":{"leaseRunAt":"lease"}}}'
            state.write_text(original)
            with contextlib.redirect_stderr(io.StringIO()) as error:
                result = select_audit_repos.main(['--state-file', str(state), 'record',
                    '--repo', 'org/repo', '--status', 'completed', '--lease-run-at', 'lease'])
            self.assertEqual(result, 1)
            self.assertIn('requires --evidence', error.getvalue())
            self.assertEqual(state.read_text(), original)

    def test_preflight_only_creates_missing_labels(self):
        names = set(create_audit_issue.LABELS)
        with patch.object(create_audit_issue, 'gh_read', side_effect=[
            [{'name': name} for name in names - {'audit'}],
            [{'name': name} for name in names],
        ]), patch.object(create_audit_issue.subprocess, 'run') as run:
            self.assertEqual(set(create_audit_issue.preflight_labels('org/repo')['labels']), names)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][1:4], ['label', 'create', 'audit'])

    def test_exact_sha_and_required_outcome(self):
        sha = 'a' * 40
        evidence = {'repo': 'org/repo', 'lease': 'lease', 'sha': sha,
                    'surfaces': {name: 'reviewed file or result' for name in audit_evidence.SURFACES},
                    'checks': {'test': {'source': 'ci', 'outcome': 'passed',
                                        'reference': 'test result', 'run_id': 1, 'job': 'Tests'}},
                    'filing': 'no actionable findings'}
        job = {'name': 'Tests', 'head_sha': sha, 'status': 'completed', 'conclusion': 'success'}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'evidence.json'
            path.write_text(json.dumps(evidence))
            for actual, valid in ((sha, True), ('b' * 40, False)):
                job['head_sha'] = actual
                result = subprocess.CompletedProcess([], 0, json.dumps([{'jobs': [job]}]))
                with patch.object(audit_evidence.subprocess, 'run', return_value=result):
                    if valid:
                        self.assertEqual(audit_evidence.verify_evidence(path, 'org/repo', 'lease'), evidence)
                    else:
                        with self.assertRaisesRegex(ValueError, 'exact-commit'):
                            audit_evidence.verify_evidence(path, 'org/repo', 'lease')
            evidence['checks']['test']['outcome'] = 'blocked'
            path.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, 'did not run'):
                audit_evidence.verify_evidence(path, 'org/repo', 'lease')

    def test_missing_labels_are_not_a_verified_filing(self):
        with patch.object(create_audit_issue, 'gh_read', return_value={
            'number': 7, 'url': 'https://github.com/org/repo/issues/7',
            'labels': [{'name': 'priority/p2'}],
        }):
            with self.assertRaisesRegex(create_audit_issue.IssueCreateError, 'missing labels audit, status/backlog'):
                create_audit_issue.verify_filing('org/repo', 7, ['audit', 'status/backlog', 'priority/p2'])
