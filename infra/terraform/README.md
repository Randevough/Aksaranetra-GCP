# Infrastruktur GCP AksaraNetra (Terraform)

Konfigurasi Terraform untuk menyiapkan infrastruktur AksaraNetra di Google Cloud Platform (GCP).

## Modul yang Digunakan

1. `modules/vpc` — Jaringan VPC privat, subnet, dan aturan firewall internal + health check GCP.
2. `modules/cloud_sql` — Instance PostgreSQL 16 HA dengan IP privat untuk menyimpan data job dan lease worker.
3. `modules/gcs` — Bucket Google Cloud Storage untuk menyimpan artefak audit (screenshot dan laporan).
4. `modules/mig` — Regional Managed Instance Group (VM) yang menjalankan container API dan worker beserta autoscaler.
5. `modules/alb` — Application Load Balancer (HTTPS + Google-managed SSL certificate) dengan IP statis global untuk diarahkan dari Cloudflare DNS.

## Cara Menggunakan

### 1. Siapkan Variabel

Salin file contoh variabel dan isi sesuai project GCP kamu:

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars
```

### 2. Inisialisasi & Plan

```bash
terraform init
terraform plan
```

### 3. Apply

```bash
terraform apply
```

`terraform apply` menyiapkan infrastruktur. Jalankan migrasi Laravel secara terpisah setelah container `aksaranetra-backend-api` aktif di salah satu VM.

Untuk deployment lama yang masih memakai nama Cloud SQL `aksaranetra-pg16-ha`, biarkan `use_unique_cloud_sql_name = false`. Setelah `terraform destroy` pertama berhasil, ubah menjadi `true` sebelum `terraform apply` berikutnya. Setelah itu setiap siklus `destroy` lalu `apply` mendapat nama Cloud SQL baru tanpa menabrak masa karantina nama lama.

> **Peringatan:** `terraform apply` akan membuat resource berbayar di GCP (Cloud SQL, VM MIG, Load Balancer). Pastikan anggaran dan region sudah sesuai sebelum menyetujui perubahan.

### 4. Migrasi Database

Dari `infra/terraform`, isi `PROJECT_ID` dan `REGION` sesuai `terraform.tfvars`, lalu lihat daftar VM:

```bash
gcloud compute instance-groups managed list-instances "$(terraform output -raw mig_name)" \
  --project=PROJECT_ID --region=REGION
```

Pilih satu VM `RUNNING` dari daftar. Ganti `ZONE` dan `VM_NAME` dengan nilai dari baris yang sama. Jalankan dari Cloud Shell dengan akun yang punya akses SSH lewat IAP:

```bash
bash scripts/run-migrations.sh PROJECT_ID ZONE VM_NAME
```

Jalankan sekali setelah membuat database baru. Jika migrasi yang sama sudah berhasil, Laravel akan menampilkan `Nothing to migrate`. Setelah sukses, cek `https://DOMAIN/api/health` dan jalankan satu audit uji.

Jika kamu melanjutkan `apply` lama yang macet saat migrasi, hentikan proses lama dan buat plan baru dengan state yang sama. Plan bisa menampilkan penghapusan `terraform_data.database_migrations`. Entri itu penanda di state Terraform dan penghapusannya tidak menghapus Cloud SQL. Periksa perubahan lain sebelum `apply`.

### 5. Hapus Infrastruktur (Jika Tidak Dipakai)

```bash
terraform destroy
```

`destroy` hanya menghapus resource yang masih tercatat di state Terraform. Pada repo ini, bucket GCS beserta objeknya ikut dihapus. Terraform juga melepas peering Private Service Access setelah Cloud SQL dihapus agar VPC bisa ikut terhapus pada provider Google v5. Resource manual, DNS Cloudflare, image di Artifact Registry, resource yang sudah dilepas dari state, backup yang disimpan layanan, dan resource dengan deletion protection tidak dijamin ikut terhapus. Selalu periksa rencana destroy sebelum menyetujuinya.

## Output Utama

| Output | Keterangan |
|---|---|
| `load_balancer_ip` | IPv4 statis global untuk A record di Cloudflare (DNS-Only). |
| `cloud_sql_private_ip` | IP privat instance PostgreSQL 16 HA. |
| `cloud_sql_connection_name` | Nama koneksi Cloud SQL (`project:region:instance`). |
| `mig_name` | Nama Regional Managed Instance Group. |
| `mig_target_size` | Jumlah instance aktif yang dikelola autoscaler. |
| `ssl_certificate_status` | Metadata dan status sertifikat SSL Google-managed. |
| `artifacts_bucket_name` | Nama bucket GCS untuk artefak audit. |
