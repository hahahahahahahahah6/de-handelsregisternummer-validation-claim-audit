import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from de_handelsregisternummer_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Handelsregisternummer', 'DE Handelsregisternummer', 'German company register number', 'German commercial register number'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate register number', 'We check company number', 'Handelsregisternummer support'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Handelsregisternummer\n```\n~~~\ncheck German company register number\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.de.handelsregisternummer\nstdnum.de.handelsregisternummer.validate(x)', 'import stdnum.de.handelsregisternummer as c\nc.is_valid(x)', 'from stdnum.de import handelsregisternummer\nhandelsregisternummer.validate(x)', 'from stdnum.de import handelsregisternummer as c\nc.validate(x)', 'from stdnum.de.handelsregisternummer import validate as v\nv(x)', 'validate_de_handelsregisternummer(x)', 'is_valid_handelsregisternummer(x)', 'check_handelsregisternummer(x)', 'verify_german_company_register_number(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.de.handelsregisternummer import validate\nvalidate = other\nvalidate(x)', 'from stdnum.de import handelsregisternummer as c\nc = other\nc.validate(x)', 'import stdnum.de.idnr\nstdnum.de.idnr.validate(x)', 'from stdnum.de.vat import validate as validate_de_handelsregisternummer\nvalidate_de_handelsregisternummer(x)', 'import stdnum.de.stnr as c\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Handelsregisternummer.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.de.handelsregisternummer import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'de_handelsregisternummer_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-de-handelsregisternummer-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Handelsregisternummer.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.de.handelsregisternummer import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-de-handelsregisternummer-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Handelsregisternummer.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'de_handelsregisternummer_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        result = subprocess.run([sys.executable, '-m', 'de_handelsregisternummer_validation_claim_audit', 'audit', str(ROOT)], env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.de import handelsregisternummer as m
        for name in ('validate', 'is_valid', 'compact', 'check_offeneregister'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('format', 'calc_check_digit', 'checksum', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(m, name))
        self.assertEqual(len(m.GERMAN_COURTS), 151)

    def test_values(self):
        from stdnum.de import handelsregisternummer as m
        cases = (('Aachen HRA 11223', None, 'Aachen HRA 11223'), ('HRA 11223 Aachen', None, 'Aachen HRA 11223'), ('Frankfurt/Oder GnR 11223', 'e.G.', 'Frankfurt/Oder GnR 11223'), ('München HRB 123456', None, 'München HRB 123456'), ('Aachen VR 999', 'e.V.', 'Aachen VR 999'), ('Aachen PR 12', 'PartG', 'Aachen PR 12'), ('Aachen HRA 11223 X', None, 'Aachen HRA 11223 X'), ('aachen hra 11223', None, 'Aachen hra 11223'), ('Munchen HRB 123', None, 'München HRB 123'), ('Berlin HRB 1', None, 'Berlin (Charlottenburg) HRB 1'))
        for value, form, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(m.validate(value, company_form=form), expected)
                self.assertTrue(m.is_valid(value))
        for value in ('aachen hra 11223', 'Nowhere HRA 123', 'Aachen, HRB 12345'):
            self.assertEqual(m.compact(value), value)
        for form in ('GmbH', 'AG', 'UG', 'KGaA'):
            self.assertEqual(m.validate('Aachen HRB 123', company_form=form), 'Aachen HRB 123')
        for form in ('OHG', 'KG', 'e.K.'):
            self.assertEqual(m.validate('Aachen HRA 123', company_form=form), 'Aachen HRA 123')
        for form in ('e.V.', 'Verein'):
            self.assertEqual(m.validate('Aachen VR 123', company_form=form), 'Aachen VR 123')

    def test_errors(self):
        from stdnum.de import handelsregisternummer as m
        from stdnum.exceptions import InvalidComponent, InvalidFormat
        for value in ('Aachen HRC 44123', 'Aachen HRA 0', 'Aachen HRA 1234567', 'Aachen HRA 0123', '', 'abc', 'Aachen HRA'):
            with self.subTest(value=value):
                with self.assertRaises(InvalidFormat):
                    m.validate(value)
                self.assertFalse(m.is_valid(value))
        for value, form in (('Nowhere HRA 123', None), ('Aachen HRA 44123', 'GmbH'), ('Aachen HRA 44123', 'unknown')):
            with self.subTest(value=value, form=form):
                with self.assertRaises(InvalidComponent):
                    m.validate(value, company_form=form)
                if form is None:
                    self.assertFalse(m.is_valid(value))
