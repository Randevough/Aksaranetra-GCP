module "vpc" {
  source = "./modules/vpc"

  project_id = var.project_id
  region     = var.region
  vpc_cidr   = var.vpc_cidr
}

module "cloud_sql" {
  source = "./modules/cloud_sql"

  project_id             = var.project_id
  region                 = var.region
  primary_zone           = var.zones[0]
  secondary_zone         = var.zones[1]
  vpc_id                 = module.vpc.vpc_id
  psa_connection_id      = module.vpc.psa_connection_id
  db_password            = var.db_password
  db_deletion_protection = var.db_deletion_protection
  use_unique_name        = var.use_unique_cloud_sql_name

  depends_on = [terraform_data.psa_teardown]
}

module "mig" {
  source = "./modules/mig"

  project_id             = var.project_id
  region                 = var.region
  zones                  = var.zones
  subnet_id              = module.vpc.subnet_id
  machine_type           = var.machine_type
  min_replicas           = var.min_replicas
  max_replicas           = var.max_replicas
  db_host                = module.cloud_sql.private_ip_address
  db_name                = "aksaranetra"
  db_user                = "aksaranetra_user"
  db_password            = var.db_password
  db_sslmode             = var.db_sslmode
  backend_secret         = var.backend_secret
  domain_name            = var.domain_name
  artifact_registry_repo = var.artifact_registry_repo
  image_tag              = var.image_tag

  depends_on = [module.vpc, module.cloud_sql]
}

module "alb" {
  source = "./modules/alb"

  project_id         = var.project_id
  domain_name        = var.domain_name
  mig_instance_group = module.mig.mig_instance_group

  depends_on = [module.mig]
}

module "gcs" {
  source = "./modules/gcs"

  project_id                    = var.project_id
  region                        = var.region
  bucket_name                   = "aksaranetra-artifacts-${var.project_id}"
  compute_service_account_email = module.mig.service_account_email
  force_destroy                 = true

  depends_on = [module.mig]
}

resource "terraform_data" "psa_teardown" {
  input = {
    project_id   = var.project_id
    network_name = module.vpc.vpc_name
  }

  provisioner "local-exec" {
    when    = destroy
    command = "bash ${path.module}/scripts/remove-psa-peering.sh '${self.input.project_id}' '${self.input.network_name}'"
  }

  depends_on = [module.vpc]
}

locals {
  migration_directory = "${path.root}/../../php-backend/database/migrations"
  migration_files     = sort(fileset(local.migration_directory, "*.php"))
  migration_hash      = sha256(join("", [for file in local.migration_files : filesha256("${local.migration_directory}/${file}")]))
}

resource "terraform_data" "database_migrations" {
  triggers_replace = [
    module.cloud_sql.instance_name,
    local.migration_hash,
    var.image_tag,
  ]

  provisioner "local-exec" {
    command = "bash ${path.module}/scripts/run-migrations.sh '${var.project_id}' '${var.region}' '${module.mig.mig_name}'"
  }

  depends_on = [module.cloud_sql, module.mig]
}
