"""HTTPS edge, port-80 cleanup, and CI/CD deployment contract checks; stdlib only."""
import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HEAD = "--head" in sys.argv
if HEAD:
    sys.argv.remove("--head")


def source(path):
    if HEAD:
        result = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, text=True)
        return result.stdout if result.returncode == 0 else ""
    return (ROOT / path).read_text()


class HttpsDeployment(unittest.TestCase):
    def test_edge_and_port_cleanup(self):
        alb_tf = source("infra/terraform/modules/alb/main.tf")
        self.assertIn('name            = "aksaranetra-https-url-map"', alb_tf)
        self.assertIn('paths   = ["/api", "/api/*"]', alb_tf)
        self.assertIn('path_prefix_rewrite = "/"', alb_tf)

        mig_tf = source("infra/terraform/modules/mig/main.tf")
        self.assertIn('name = "frontend"', mig_tf)
        self.assertIn("port = 3000", mig_tf)
        self.assertIn('name = "api"', mig_tf)
        self.assertIn("port = 8787", mig_tf)
        self.assertNotIn('name = "http"', mig_tf)
        self.assertNotIn("port = 80", mig_tf)

        vpc_tf = source("infra/terraform/modules/vpc/main.tf")
        self.assertIn('ports    = ["3000", "8787"]', vpc_tf)
        self.assertNotIn('"80"', vpc_tf)

    def test_startup_https_origins_and_frontend_env(self):
        startup = source("infra/terraform/modules/mig/scripts/startup.sh")
        self.assertIn("APP_URL=https://${domain_name}", startup)
        self.assertIn("FRONTEND_ORIGINS=https://${domain_name}\n", startup)
        self.assertNotIn("http://${domain_name}", startup)
        self.assertNotIn("http://localhost:3000", startup)

        frontend_block = startup.split("  frontend:\n")[1].split("\nvolumes:")[0]
        self.assertIn("NODE_ENV=production", frontend_block)
        self.assertNotIn("NEXT_PUBLIC_BACKEND_URL", frontend_block)
        self.assertNotIn("NEXT_PUBLIC_AUDIT_API_URL", frontend_block)

    def test_workflow_build_and_rmig_deploy(self):
        workflow = source(".github/workflows/deploy.yml")
        self.assertIn("NEXT_PUBLIC_AUDIT_API_URL: /api", workflow)
        self.assertNotIn("vars.NEXT_PUBLIC_AUDIT_API_URL", workflow)
        self.assertIn('--build-arg NEXT_PUBLIC_AUDIT_API_URL="$NEXT_PUBLIC_AUDIT_API_URL"', workflow)
        self.assertIn("rolling-action replace aksaranetra-rmig", workflow)
        self.assertNotRegex(workflow, r"gcloud compute (ssh|scp)[^\n]*aksaranetra-vm")


if __name__ == "__main__":
    unittest.main()
