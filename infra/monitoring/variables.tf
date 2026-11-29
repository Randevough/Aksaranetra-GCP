variable "project_id" {
  description = "GCP Project ID for AksaraNetra"
  type        = string
  default     = "linear-ellipse-513814-b9"
}

variable "region" {
  description = "Primary GCP region"
  type        = string
  default     = "asia-southeast2"
}

variable "domain_name" {
  description = "Production HTTPS domain behind Global External ALB"
  type        = string
  default     = "aksaranetra.rafifernanda.site"
}

variable "vm_name_pattern" {
  description = "Regex pattern matching RMIG Compute Engine instance names for CPU monitoring"
  type        = string
  default     = "aksaranetra-node-.*"
}

variable "cloudsql_instance_id" {
  description = "Cloud SQL PostgreSQL 16 Regional HA instance name"
  type        = string
  default     = "aksaranetra-pg16-ha"
}

variable "cloudsql_max_connections" {
  description = "Configured max_connections pool limit on Cloud SQL PostgreSQL"
  type        = number
  default     = 100
}

variable "alb_url_map_name" {
  description = "GCP Global External HTTPS Load Balancer URL map name for metric scoping"
  type        = string
  default     = "aksaranetra-https-url-map"
}

variable "sysadmin_email" {
  description = "Email address for sysadmin incident notifications"
  type        = string
}

variable "webhook_url" {
  description = "Discord/Telegram relay webhook URL (must accept GCP Monitoring JSON)"
  type        = string
  sensitive   = true
}
