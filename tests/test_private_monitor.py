"""Synthetic offline checks for the public health and daily private-surface gate."""
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


class HealthRevisionTests(unittest.TestCase):
    def health(self, *, personal, render="true", revision=SHA):
        with patch.dict(os.environ, {"GOLDEN_PERSONAL_MODE": personal,
                 "APP_PASSWORD": "synthetic-test-password", "RENDER": render,
                 "RENDER_GIT_COMMIT": revision}, clear=True):
            app = runpy.run_path(str(ROOT / "run.py"))["app"]
            env = {}; setup_testing_defaults(env)
            env.update(PATH_INFO="/api/health",REQUEST_METHOD="GET", **{"wsgi.input": io.BytesIO()})
            response = {}
            def start(status, headers, exc_info=None):
                response.update(status=status, headers=dict(headers))
            data = json.loads(b"".join(app(env,start)))
        return response,data

    def test_personal_health_identifies_exact_public_repo_revision(self):
        response,data=self.health(personal="1")
        self.assertEqual(response["status"],"200 OK")
        self.assertEqual(response["headers"]["Cache-Control"],"private, no-store")
        self.assertEqual(data,{"status":"ok","version":"16.3","mode":"personal","revision":SHA})

    def test_invalid_or_non_render_revision_is_omitted(self):
        for rev in ("", "not-a-sha", "https://secret.invalid", "a"*41):
            with self.subTest(rev=rev):
                _,data=self.health(personal="1",revision=rev)
                self.assertNotIn("revision",data)
        _,data=self.health(personal="0",render="false")
        self.assertEqual(data,{"status":"ok","version":"16.3","mode":"public-archive"})


@unittest.skipUnless(shutil.which("bash"), "Workflow shell requires bash")
class PrivateSurfaceWorkflowTests(unittest.TestCase):
    def script(self):
        workflow=(ROOT/".github/workflows/jornada-daily.yml").read_text()
        block=workflow.split("- name: Verify anonymous private surface",1)[1]
        self.assertIn("if: github.event_name != 'push'",block)
        return textwrap.dedent(block.split("run: |\n",1)[1])

    def execute(self, scenario):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)
            fake=directory/"curl"
            fake.write_text(textwrap.dedent('''\
                #!/usr/bin/env python3
                import os, pathlib, sys
                args=sys.argv[1:]
                assert args[0]=='--disable'
                assert args[args.index('--proto')+1]=='=https'
                assert args[args.index('--max-redirs')+1]=='0'
                assert not any(x in args for x in ('--location','--user','--header','--data','--request'))
                assert args[-1].startswith('https://golden-tips-analytics-v8.onrender.com/')
                scenario=os.environ['PRIVATE_TEST_SCENARIO']
                if scenario=='network': sys.exit(28)
                if args[-1]=='https://golden-tips-analytics-v8.onrender.com/':
                    output=pathlib.Path(args[args.index('--output')+1])
                    assert output.name=='golden-welcome.html'
                    output.write_text('Iniciar sesión' if scenario!='bad_welcome' else 'Authentication required.')
                    sys.exit(0)
                assert args[args.index('--output')+1]=='/dev/null'
                status={'redirect':302,'wrong_status':200}.get(scenario,401)
                headers=['HTTP/1.1 200 Connection established','','HTTP/2 '+str(status),
                         'WWW-Authenticate: Basic realm="Golden Personal", charset="UTF-8"',
                         'Cache-Control: private, no-store','Vary: Accept-Encoding, Authorization','']
                if scenario=='wrong_challenge': headers[3]='WWW-Authenticate: Basic realm="Other"'
                if scenario=='cache_public': headers[4]='Cache-Control: public, max-age=3600'
                if scenario=='no_vary': headers[5]='Vary: Accept-Encoding'
                pathlib.Path(args[args.index('--dump-header')+1]).write_bytes(('\\r\\n'.join(headers)+'\\r\\n').encode())
                print(status,end='')
                '''))
            fake.chmod(0o700)
            env=dict(os.environ, PATH=temp+os.pathsep+os.environ.get("PATH",""), RUNNER_TEMP=temp,
                     PRIVATE_TEST_SCENARIO=scenario)
            result=subprocess.run(["bash","-c",self.script()],env=env,text=True,
                                  capture_output=True,timeout=30)
            self.assertFalse((directory/"golden-private-response.headers").exists())
            self.assertFalse((directory/"golden-welcome.html").exists())
            return result

    def test_all_anonymous_routes_require_owner_challenge_and_no_store(self):
        result=self.execute("private")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.count("Private surface OK:"),19)
        for route in ("/signals/home/","/signals/home.js","/signals/trends/","/jornada/","/datos/","/archivo/golden-data/references",
                      "/signals/training/nba-market-audit","/signals/trends/board"):
            self.assertIn("Private surface OK: "+route,result.stdout)

    def test_exposure_redirect_bad_cache_wrong_challenge_and_network_fail_closed(self):
        for scenario in ("wrong_status","redirect","wrong_challenge","cache_public","no_vary","network","bad_welcome"):
            with self.subTest(scenario=scenario):
                result=self.execute(scenario)
                self.assertNotEqual(result.returncode,0)
                self.assertNotIn("Private surface OK:",result.stdout)
                self.assertNotIn("WWW-Authenticate:",result.stderr)


if __name__ == "__main__":
    unittest.main()
