"""RMIG HA deploy, VM bootstrap, and monitoring contracts; stdlib only."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HaDeploy(unittest.TestCase):
    def test_rmig_workflow_rollout(self):
        workflow = (ROOT / ".github/workflows/deploy.yml").read_text()
        self.assertIn("RMIG_NAME: aksaranetra-rmig", workflow)
        self.assertIn("GCP_REGION:", workflow)
        self.assertIn("gcloud compute instance-groups managed list-instances", workflow)
        self.assertIn("--tunnel-through-iap", workflow)
        self.assertIn("MIGRATION_APPROVED=1 aksaranetra-backend-api /app/php-backend/docker/entrypoint.sh migrate", workflow)
        self.assertIn("gcloud compute instance-groups managed rolling-action replace", workflow)
        self.assertIn("--max-surge=2", workflow)
        self.assertIn("--max-unavailable=0", workflow)
        self.assertIn("gcloud compute instance-groups managed wait-until", workflow)
        self.assertIn("--stable", workflow)

        for legacy in (
            "aksaranetra-vm",
            "VM_NAME",
            "VM_ZONE",
            "gcloud compute scp",
            "Caddyfile",
            "docker-compose.prod.yml",
            "docker-compose.prod-ha.yml",
        ):
            self.assertNotIn(legacy, workflow)

    def test_startup_ha_and_memory_contract(self):
        startup = (ROOT / "infra/terraform/modules/mig/scripts/startup.sh").read_text()
        for expected in (
            "HA_MODE=1",
            "RUN_MIGRATIONS=0",
            "DB_CONNECTION=pgsql",
            "DB_SSLMODE=${db_sslmode}",
            "ARTIFACT_STORE=gcs",
            "google-cloud-ops-agent",
            "add-google-cloud-ops-agent-repo.sh --also-install",
            "AKSARA_INSTANCE_NAME=",
            "AKSARA_INSTANCE_ZONE=",
            'shm_size: "128m"',
        ):
            self.assertIn(expected, startup)

        self.assertNotIn('shm_size: "1gb"', startup)

        service_limits = {
            "backend-worker": ('"2304m"', '"3328m"'),
            "backend-api": ('"384m"', '"512m"'),
            "frontend": ('"320m"', '"448m"'),
        }
        for service, (mem, swap) in service_limits.items():
            pattern = rf"  {service}:\n(?:    .*\n)*?    mem_limit: {re.escape(mem)}\n    memswap_limit: {re.escape(swap)}\n"
            self.assertRegex(startup, pattern)

    def test_monitoring_alignment(self):
        main_tf = (ROOT / "infra/monitoring/main.tf").read_text()
        variables_tf = (ROOT / "infra/monitoring/variables.tf").read_text()
        tfvars = (ROOT / "infra/monitoring/terraform.tfvars.example").read_text()
        alerts_tf = (ROOT / "infra/monitoring/alert_policies.tf").read_text()
        deploy_sh = (ROOT / "infra/monitoring/deploy_monitoring.sh").read_text()

        self.assertIn('content = "\\"ok\\":true"', main_tf)
        self.assertNotIn('\\"status\\":\\"ok\\"', main_tf)
        self.assertIn("var.vm_name_pattern", main_tf)
        self.assertNotIn("vm_zone_a_name", main_tf)
        self.assertNotIn("vm_zone_b_name", main_tf)

        for text in (variables_tf, tfvars):
            self.assertIn("aksaranetra-https-url-map", text)
            self.assertIn("aksaranetra-pg16-ha", text)
            self.assertIn("aksaranetra-node-.*", text)
            self.assertNotIn("aksaranetra-url-map", text)
            self.assertNotIn("aksaranetra-db", text)
            self.assertNotIn("aksaranetra-vm", text)

        for text in (alerts_tf, deploy_sh):
            self.assertIn("aksaranetra-rmig", text)
            self.assertIn("aksaranetra-node-*", text)
            self.assertNotIn("aksaranetra-vm", text)

        self.assertIn(
            'gcloud compute instance-groups managed list-instances aksaranetra-rmig --region="${REGION}"',
            deploy_sh,
        )


if __name__ == "__main__":
    unittest.main()
