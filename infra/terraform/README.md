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

Mulai dari root repo di Cloud Shell. Semua perintah Terraform di bawah dijalankan dari `infra/terraform`. Kalau `terraform.tfvars` sudah ada, pakai file itu dan pertahankan state deployment yang sama.

```bash
cd infra/terraform
test -f terraform.tfvars || cp terraform.tfvars.example terraform.tfvars
```

Isi `terraform.tfvars` sesuai project GCP dan image aplikasi yang mau dipakai.

### 2. Inisialisasi & Plan

```bash
terraform init
terraform validate
terraform plan -out=tfplan
```

Periksa ringkasan plan. Kalau ada penghapusan atau penggantian VM atau Cloud SQL di luar rencana, berhenti sebelum `apply`.

### 3. Apply

```bash
terraform apply tfplan
```

`terraform apply` menyiapkan infrastruktur. Jalankan migrasi Laravel secara terpisah setelah container `aksaranetra-backend-api` aktif di salah satu VM.

Untuk deployment lama yang masih memakai nama Cloud SQL `aksaranetra-pg16-ha`, biarkan `use_unique_cloud_sql_name = false`. Setelah `terraform destroy` pertama berhasil, ubah menjadi `true` sebelum `terraform apply` berikutnya. Setelah itu setiap siklus `destroy` lalu `apply` mendapat nama Cloud SQL baru tanpa menabrak masa karantina nama lama.

> **Peringatan:** `terraform apply` akan membuat resource berbayar di GCP (Cloud SQL, VM MIG, Load Balancer). Pastikan anggaran dan region sudah sesuai sebelum menyetujui perubahan.

### 4. Migrasi Database

Setelah `apply` sukses, isi `PROJECT_ID` dan `REGION` sesuai `terraform.tfvars`. Lihat daftar VM dari Cloud Shell.

```bash
gcloud compute instance-groups managed list-instances "$(terraform output -raw mig_name)" \
  --project=PROJECT_ID --region=REGION
```

Pilih satu VM `RUNNING` dari daftar. Isi `ZONE` dan `VM_NAME` dari baris yang sama. Sebelum migrasi, cek apakah container API sudah aktif. Kedua perintah ini butuh akun yang punya akses SSH lewat IAP.

```bash
gcloud compute ssh VM_NAME --project=PROJECT_ID --zone=ZONE --tunnel-through-iap \
  --command='sudo docker inspect -f "{{.State.Status}}" aksaranetra-backend-api'
```

Kalau hasilnya `running`, jalankan skrip dari `infra/terraform`.

```bash
bash scripts/run-migrations.sh PROJECT_ID ZONE VM_NAME
```

Jalankan di satu VM saja setelah membuat database baru. Kalau migrasi manual sudah sukses, kamu bisa lanjut ke pengecekan layanan. Jika skrip dijalankan lagi dan semua migrasi sudah terpasang, Laravel akan menampilkan `Nothing to migrate`. Kalau skrip gagal, lihat pesan error SSH, Docker, atau Laravel yang keluar.

### 5. Cek layanan

Kalau IP load balancer berubah setelah membuat ulang infra, ambil IP barunya dengan `terraform output -raw load_balancer_ip` dan perbarui A record di Cloudflare. Setelah domain bisa diakses lewat HTTPS, ganti `DOMAIN` dengan domain deployment dan cek API.

```bash
curl -fsS https://DOMAIN/api/health
```

Lalu jalankan satu audit dari web dan tunggu sampai hasilnya muncul.

### Pemulihan dari apply lama yang macet

Jika proses lama masih loop di `terraform_data.database_migrations`, tekan Ctrl+C sekali dan tunggu proses berhenti. Pakai konfigurasi terbaru dan buat `terraform plan -out=tfplan` dengan state yang sama. Plan bisa menampilkan penghapusan penanda `terraform_data.database_migrations` dari state. Cloud SQL punya entri terpisah. Periksa perubahan lain sebelum menjalankan `terraform apply tfplan`.

### Hapus infrastruktur (jika tidak dipakai)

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
