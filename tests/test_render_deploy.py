"""Render Free Tier blueprint, combined backend mode, and runtime script contracts; stdlib only."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def find_sh() -> str:
    for candidate in (
        shutil.which("sh"),
        r"D:\Software\Git\bin\sh.exe",
        r"C:\Program Files\Git\bin\sh.exe",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    raise unittest.SkipTest("POSIX sh not available")


def to_posix_path(path: Path) -> str:
    text = str(path.resolve())
    if len(text) >= 2 and text[1] == ":":
        drive = text[0].lower()
        rest = text[2:].replace("\\", "/")
        return f"/{drive}{rest}"
    return text.replace("\\", "/")


def parse_render_yaml(text: str) -> dict[str, dict]:
    """Minimal strict parser for this repo's render.yaml services schema."""
    services: dict[str, dict] = {}
    current: dict | None = None
    in_services = False
    in_env = False
    current_env: dict | None = None

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if indent == 0:
            in_services = stripped == "services:"
            in_env = False
            current = None
            current_env = None
            continue
        if not in_services:
            raise AssertionError(f"Unexpected top-level section while parsing: {raw_line}")
        if indent == 2 and stripped.startswith("- "):
            current = {"envVars": {}}
            in_env = False
            current_env = None
            k, v = stripped[2:].split(":", 1)
            current[k.strip()] = v.strip().strip('"')
            services["__pending__"] = current
            continue
        if current is None:
            raise AssertionError(f"Orphan line in render.yaml: {raw_line}")
        if indent == 4:
            in_env = False
            current_env = None
            if stripped == "envVars:":
                in_env = True
            else:
                k, v = stripped.split(":", 1)
                val = v.strip().strip('"')
                current[k.strip()] = val
                if k.strip() == "name":
                    services.pop("__pending__", None)
                    services[val] = current
            continue
        if in_env and indent == 6 and stripped.startswith("- "):
            current_env = {}
            k, v = stripped[2:].split(":", 1)
            val = v.strip().strip('"')
            current_env[k.strip()] = val
            if k.strip() == "key":
                current["envVars"][val] = current_env
            continue
        if in_env and indent == 8 and current_env is not None:
            k, v = stripped.split(":", 1)
            current_env[k.strip()] = v.strip().strip('"')
            continue
        raise AssertionError(f"Unhandled line in render.yaml: {raw_line}")

    return services


class RenderBackendRuntime(unittest.TestCase):
    def _setup_sandbox(self, tmp: Path, nginx_text: str | None = None) -> tuple[Path, Path, Path, Path]:
        app_dir = tmp / "php-backend"
        (app_dir / "docker").mkdir(parents=True)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        data_dir = tmp / "data"
        log_file = tmp / "calls.log"
        nginx_out = tmp / "rendered-nginx.conf"

        if nginx_text is None:
            nginx_text = (ROOT / "php-backend/docker/nginx.conf").read_text(encoding="utf-8")
        (app_dir / "docker/nginx.conf").write_bytes(nginx_text.encode("utf-8"))

        for tool in ("php", "supervisord"):
            stub = bin_dir / tool
            stub.write_text(
                f"#!/bin/sh\necho \"{tool} $*\" >> \"{to_posix_path(log_file)}\"\n",
                encoding="utf-8",
                newline="\n",
            )
            stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

        return app_dir, bin_dir, data_dir, log_file

    def _run_entrypoint(self, mode: str, app_dir: Path, bin_dir: Path, data_dir: Path, nginx_out: Path, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        sh = find_sh()
        env = os.environ.copy()
        env.pop("PORT", None)
        env.pop("HA_MODE", None)
        env.pop("RUN_MIGRATIONS", None)
        env.pop("DB_CONNECTION", None)
        env["PATH"] = f"{to_posix_path(bin_dir)}:/usr/bin:/bin"
        env["APP_ROOT"] = to_posix_path(app_dir)
        env["NGINX_RENDERED_CONF"] = to_posix_path(nginx_out)
        env["BACKEND_DATA_DIR"] = to_posix_path(data_dir)
        if extra_env:
            env.update(extra_env)
        entrypoint = to_posix_path(ROOT / "php-backend/docker/entrypoint.sh")
        return subprocess.run(
            [sh, entrypoint, mode],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_render_files_use_lf_line_endings(self):
        for rel in (
            "php-backend/docker/entrypoint.sh",
            "php-backend/docker/supervisord-fatal-exit.sh",
            "php-backend/docker/php-fpm.render.conf",
            "php-backend/docker/supervisord.all.conf",
            "render.yaml",
            "tests/test_render_deploy.py",
        ):
            raw = (ROOT / rel).read_bytes()
            self.assertNotIn(b"\r\n", raw, f"{rel} must use LF line endings")

    def test_low_ram_php_fpm_and_supervisord_contracts(self):
        fpm = (ROOT / "php-backend/docker/php-fpm.render.conf").read_text(encoding="utf-8")
        for expected in (
            "listen = 127.0.0.1:9000",
            "pm = dynamic",
            "pm.max_children = 1",
            "pm.start_servers = 1",
            "pm.min_spare_servers = 1",
            "pm.max_spare_servers = 1",
            "clear_env = no",
            "php_admin_value[memory_limit] = 64M",
        ):
            self.assertIn(expected, fpm)

        sup = (ROOT / "php-backend/docker/supervisord.all.conf").read_text(encoding="utf-8")
        for expected in (
            "[eventlistener:fatal-exit]",
            "events=PROCESS_STATE_FATAL",
            "/bin/sh /app/php-backend/docker/supervisord-fatal-exit.sh",
            "[program:php-fpm]",
            "opcache.memory_consumption=24",
            "php-fpm.render.conf",
            "[program:nginx]",
            "/tmp/nginx.conf",
            "[program:audit-worker]",
            "php -d memory_limit=64M -d opcache.enable_cli=0 /app/php-backend/artisan audit:work",
            "stopasgroup=true",
            "killasgroup=true",
        ):
            self.assertIn(expected, sup)
        # Eventlistener stdout is reserved for Supervisor protocol.
        listener_section = sup.split("[eventlistener:fatal-exit]", 1)[1].split("\n[", 1)[0]
        self.assertNotIn("stdout_logfile=", listener_section)

    def test_dockerfile_and_jobstore_readiness_guards(self):
        dockerfile = (ROOT / "php-backend/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("/data/artifacts", dockerfile)
        jobstore = (ROOT / "php-backend/app/Services/JobStore.php").read_text(encoding="utf-8")
        self.assertLess(
            jobstore.index("PRAGMA busy_timeout=5000;"),
            jobstore.index("PRAGMA journal_mode=WAL;"),
            "busy_timeout must be configured before journal_mode=WAL",
        )

    def test_entrypoint_all_defaults_creates_artifacts_and_runs_supervisord(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            app_dir, bin_dir, data_dir, log_file = self._setup_sandbox(tmp)
            nginx_out = tmp / "rendered-nginx.conf"

            res = self._run_entrypoint("all", app_dir, bin_dir, data_dir, nginx_out)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertTrue((data_dir / "artifacts").is_dir())
            rendered = nginx_out.read_bytes()
            self.assertNotIn(b"\r", rendered)
            rendered_text = rendered.decode("utf-8")
            self.assertIn("listen 8787;", rendered_text)
            self.assertIn("worker_processes 1;", rendered_text)
            calls = log_file.read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                calls,
                [
                    "php artisan migrate --force",
                    f"supervisord -c {to_posix_path(app_dir)}/docker/supervisord.all.conf",
                ],
            )

    def test_entrypoint_all_dynamic_port_normalizes_crlf_and_skips_migrations(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            crlf_nginx = (ROOT / "php-backend/docker/nginx.conf").read_text(encoding="utf-8").replace("\n", "\r\n")
            app_dir, bin_dir, data_dir, log_file = self._setup_sandbox(tmp, crlf_nginx)
            nginx_out = tmp / "rendered-nginx.conf"

            res = self._run_entrypoint(
                "all",
                app_dir,
                bin_dir,
                data_dir,
                nginx_out,
                {"PORT": "10000", "RUN_MIGRATIONS": "0"},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            rendered = nginx_out.read_bytes()
            self.assertNotIn(b"\r", rendered)
            self.assertIn("listen 10000;", rendered.decode("utf-8"))
            self.assertIn("worker_processes 1;", rendered.decode("utf-8"))
            calls = log_file.read_text(encoding="utf-8").splitlines()
            self.assertEqual(calls, [f"supervisord -c {to_posix_path(app_dir)}/docker/supervisord.all.conf"])

    def test_entrypoint_all_rejects_invalid_ports(self):
        for bad_port in ("abc", "0", "08080", "65536", "-1", "99999999999999999999"):
            with self.subTest(bad_port=bad_port), tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                app_dir, bin_dir, data_dir, _ = self._setup_sandbox(tmp)
                res = self._run_entrypoint(
                    "all", app_dir, bin_dir, data_dir, tmp / "nginx.conf", {"PORT": bad_port}
                )
                self.assertEqual(res.returncode, 64, msg=f"port={bad_port} stderr={res.stderr}")

    def test_entrypoint_all_fails_fast_when_nginx_directives_missing(self):
        for label, bad_nginx in (
            ("missing_listen", "worker_processes auto;\nserver { listen 9999; }\n"),
            ("missing_worker_processes", "worker_processes 4;\nserver { listen 8787; }\n"),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                app_dir, bin_dir, data_dir, _ = self._setup_sandbox(tmp, bad_nginx)
                res = self._run_entrypoint("all", app_dir, bin_dir, data_dir, tmp / "nginx.conf")
                self.assertEqual(res.returncode, 64, msg=res.stderr)

    def test_entrypoint_rejects_ha_mode_with_sqlite(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            app_dir, bin_dir, data_dir, _ = self._setup_sandbox(tmp)
            res = self._run_entrypoint(
                "all",
                app_dir,
                bin_dir,
                data_dir,
                tmp / "nginx.conf",
                {"HA_MODE": "1", "DB_CONNECTION": "sqlite", "RUN_MIGRATIONS": "0"},
            )
            self.assertEqual(res.returncode, 64)

    def test_fatal_exit_listener_terminates_pid_on_fatal_only(self):
        sh = find_sh()
        script = to_posix_path(ROOT / "php-backend/docker/supervisord-fatal-exit.sh")
        with tempfile.TemporaryDirectory() as tmpdir:
            pid_file = Path(tmpdir) / "supervisord.pid"
            posix_pid_file = to_posix_path(pid_file)
            proc = subprocess.Popen(
                [sh, "-c", f'echo $$ > "{posix_pid_file}"; exec sleep 30']
            )
            try:
                import time
                deadline = time.monotonic() + 3.0
                while not pid_file.exists() or not pid_file.read_text(encoding="utf-8").strip():
                    if time.monotonic() > deadline:
                        self.fail("Timed out waiting for test sleeper PID file")
                    time.sleep(0.05)

                payload = "processname:audit-worker groupname:audit-worker from_state:STARTING"
                non_fatal = f"ver:3.0 server:supervisor serial:1 pool:fatal-exit poolserial:1 eventname:PROCESS_STATE_RUNNING len:{len(payload)}\n{payload}"
                env = os.environ.copy()
                env["SUPERVISOR_PID_FILE"] = posix_pid_file
                res = subprocess.run([sh, script], input=non_fatal, env=env, capture_output=True, text=True, timeout=5)
                self.assertEqual(res.returncode, 0, msg=res.stderr)
                self.assertEqual(res.stdout, "READY\nRESULT 2\nOKREADY\n")
                self.assertIsNone(proc.poll(), "Non-fatal event must not kill supervisord")

                # Fatal event must terminate target PID and reply OK.
                fatal = f"ver:3.0 server:supervisor serial:2 pool:fatal-exit poolserial:2 eventname:PROCESS_STATE_FATAL len:{len(payload)}\n{payload}"
                res_fatal = subprocess.run([sh, script], input=fatal, env=env, capture_output=True, text=True, timeout=5)
                self.assertEqual(res_fatal.returncode, 0, msg=res_fatal.stderr)
                self.assertEqual(res_fatal.stdout, "READY\nRESULT 2\nOK")
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.fail("Fatal event did not terminate supervisord PID")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=3)


class RenderBlueprint(unittest.TestCase):
    def test_render_yaml_free_tier_contract(self):
        raw = (ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertNotIn("docs/RENDER_DEPLOY.md", raw)
        self.assertNotIn("type: worker", raw)
        self.assertNotIn("disk:", raw)

        services = parse_render_yaml(raw)
        self.assertEqual(set(services.keys()), {"aksaranetra-backend", "aksaranetra-frontend"})

        backend = services["aksaranetra-backend"]
        self.assertEqual(backend["type"], "web")
        self.assertEqual(backend["runtime"], "docker")
        self.assertEqual(backend["plan"], "free")
        self.assertEqual(backend["region"], "singapore")
        self.assertEqual(backend["autoDeploy"], "true")
        self.assertEqual(backend["dockerfilePath"], "./php-backend/Dockerfile")
        self.assertEqual(backend["dockerContext"], ".")
        self.assertEqual(backend["dockerCommand"], "/app/php-backend/docker/entrypoint.sh all")
        self.assertEqual(backend["healthCheckPath"], "/health")

        b_env = backend["envVars"]
        self.assertEqual(b_env["APP_ENV"]["value"], "production")
        self.assertEqual(b_env["APP_DEBUG"]["value"], "false")
        self.assertEqual(b_env["HA_MODE"]["value"], "0")
        self.assertEqual(b_env["RUN_MIGRATIONS"]["value"], "1")
        self.assertEqual(b_env["DB_CONNECTION"]["value"], "sqlite")
        self.assertEqual(b_env["ARTIFACT_STORE"]["value"], "local")
        self.assertEqual(b_env["BACKEND_DATA_DIR"]["value"], "/data")
        self.assertEqual(b_env["TRUST_PROXY"]["value"], "1")
        self.assertEqual(b_env["HOST"]["value"], "0.0.0.0")
        self.assertEqual(b_env["CHROMIUM_LOW_RESOURCE_MODE"]["value"], "1")
        self.assertEqual(b_env["CHROMIUM_JS_MAX_OLD_SPACE_MB"]["value"], "160")
        self.assertEqual(b_env["SCREENSHOT_MAX_HEIGHT_PX"]["value"], "2400")
        self.assertEqual(b_env["NODE_OPTIONS"]["value"], "--max-old-space-size=160")
        self.assertEqual(b_env["AUDIT_TIMEOUT_MS"]["value"], "180000")
        self.assertEqual(b_env["RESULT_RETENTION_MS"]["value"], "604800000")
        self.assertEqual(b_env["AUDIT_RATE_LIMIT"]["value"], "10")
        self.assertEqual(b_env["BACKEND_SECRET"]["generateValue"], "true")
        self.assertEqual(b_env["FRONTEND_ORIGINS"]["sync"], "false")

        frontend = services["aksaranetra-frontend"]
        self.assertEqual(frontend["type"], "web")
        self.assertEqual(frontend["runtime"], "docker")
        self.assertEqual(frontend["plan"], "free")
        self.assertEqual(frontend["region"], "singapore")
        self.assertEqual(frontend["autoDeploy"], "true")
        self.assertEqual(frontend["dockerfilePath"], "./Dockerfile.frontend")
        self.assertEqual(frontend["dockerContext"], ".")
        self.assertEqual(frontend["healthCheckPath"], "/")

        f_env = frontend["envVars"]
        self.assertEqual(f_env["NODE_ENV"]["value"], "production")
        self.assertEqual(f_env["HOSTNAME"]["value"], "0.0.0.0")
        self.assertEqual(f_env["NEXT_PUBLIC_AUDIT_API_URL"]["sync"], "false")


if __name__ == "__main__":
    unittest.main()
