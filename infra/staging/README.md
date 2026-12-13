# Staging AksaraNetra

VM staging menjalankan frontend, API, worker, PostgreSQL, dan Caddy. Caddy menerima HTTPS untuk `staging.rafifernanda.site` dan meneruskan `/api/*` ke API. Akses staging bersifat publik. Gunakan data dummy untuk rekaman.

## GCP Console

1. Pilih VM `aksaranetra-staging` yang sudah dibuat, di luar grup `aksaranetra-rmig`. Di halaman VM, salin **External IP**. IP ephemeral cukup selama VM tetap menyala. Setelah VM dimatikan dan dinyalakan, cek IP lagi dan perbarui DNS bila berubah.
2. Buat aturan ingress yang ditargetkan hanya ke VM staging. Tambahkan network tag `aksaranetra-staging-web` ke VM staging saja. Di VPC firewall, buat aturan **Ingress / Allow** pada jaringan VM itu, target **Specified target tags** → `aksaranetra-staging-web`, source `0.0.0.0/0`, protokol TCP port `80,443`. Port database, frontend, dan API tetap internal.
3. Cek `sudo docker compose version` dari SSH VM staging. Siapkan checkout `development` dan terapkan patch staging yang sesuai dengan kondisi checkout.

## Cloudflare DNS

Buka **DNS → Records** untuk `rafifernanda.site`. Buat atau perbarui record **A** dengan nama `staging`, isi **IPv4 address** dengan External IP VM staging, dan pilih **DNS only**. Jika sebelumnya ada CNAME untuk `staging`, ganti record staging itu dengan record A. Caddy meminta sertifikat otomatis setelah DNS mengarah ke VM dan port web bisa dijangkau. [HTTPS otomatis Caddy](https://caddyserver.com/docs/automatic-https#overview)

## Deploy pertama di VM

Jalankan di root checkout staging.

```bash
install -d -m 700 "$HOME/.config/aksaranetra-staging"
if [ ! -e "$HOME/.config/aksaranetra-staging/staging.env" ]; then
  install -m 600 infra/staging/.env.example "$HOME/.config/aksaranetra-staging/staging.env"
fi
nano "$HOME/.config/aksaranetra-staging/staging.env"
```

Gunakan `STAGING_ORIGIN=https://staging.rafifernanda.site`. Isi `STAGING_DB_PASSWORD` dan `STAGING_BACKEND_SECRET` dengan nilai berbeda dari `openssl rand -hex 32`. Pertahankan password database saat deploy ulang karena PostgreSQL menggunakannya saat volume pertama dibuat.

```bash
staging() {
  commit="${STAGING_IMAGE_TAG:-$(git rev-parse HEAD)}"
  sudo env STAGING_IMAGE_TAG="$commit" STAGING_COMMIT="$commit" docker compose \
    --env-file "$HOME/.config/aksaranetra-staging/staging.env" \
    -f infra/staging/compose.yaml "$@"
}

staging config --quiet
```

Deploy aplikasi pertama dilakukan oleh workflow CD setelah akses pada bagian berikut siap. Buka `https://staging.rafifernanda.site/` dan `/api/health` setelah job hijau. Jika HTTPS belum siap, cek `staging logs --tail 60 caddy`, lalu cek DNS dan firewall VM. Setelah UI dan API siap, jalankan satu audit halaman demo sampai laporan muncul.

## CD otomatis dari GitHub Actions

Workflow Quality checks membangun image frontend dan backend secara paralel dengan tes, memakai cache GitHub Actions, lalu mengirim image bertag commit ke Artifact Registry. Setelah semua cek lulus untuk push `development`, VM hanya menarik image, migrasi, restart, dan health check. Job melewati PR dan branch lain. GitHub Actions memakai kredensial GCP sementara dan SSH melalui IAP.

1. Di GCP, aktifkan OS Login pada **VM staging saja**. Pastikan operator masih punya akses sebelum mengubah metode login. Izinkan TCP 22 dari rentang IAP `35.235.240.0/20` hanya ke VM staging. Berikan service account deploy staging `roles/iap.tunnelResourceAccessor` untuk tunnel VM staging dan `roles/compute.osAdminLogin` untuk VM itu. Jika diperlukan oleh CLI, berikan akses baca `compute.projects.get` di level proyek. [IAP TCP forwarding](https://docs.cloud.google.com/iap/docs/using-tcp-forwarding) · [OS Login](https://docs.cloud.google.com/compute/docs/oslogin/set-up-oslogin)
2. Buat provider Workload Identity Federation khusus staging dan hubungkan ke service account tadi. Batasi trust ke repository `Randevough/Aksaranetra-GCP`, `refs/heads/development`, event `push`, dan workflow `.github/workflows/scan.yml`. Gunakan identitas numerik repository/owner dari GitHub untuk kondisi trust jika tersedia. Berikan `roles/iam.workloadIdentityUser` ke principal staging yang sesuai dan `roles/artifactregistry.writer` pada repository Artifact Registry `aksaranetra`. [GitHub Actions dan Workload Identity Federation](https://github.com/google-github-actions/auth#indirect-wif)
3. Di SSH VM staging, salin konfigurasi dari deploy sebelumnya ke lokasi privat. Ambil public key host langsung dari SSH VM untuk verifikasi koneksi. Skrip deploy dikirim dan diperbarui otomatis oleh workflow setiap kali.

```bash
sudo install -d -m 700 /etc/aksaranetra-staging
sudo test -e /etc/aksaranetra-staging/staging.env ||
  sudo install -m 600 "$HOME/.config/aksaranetra-staging/staging.env" /etc/aksaranetra-staging/staging.env
sudo awk '{print $1, $2}' /etc/ssh/ssh_host_ed25519_key.pub
```

4. Di **GitHub → Settings → Secrets and variables → Actions → Variables**, isi `STAGING_WIF_PROVIDER`, `STAGING_DEPLOY_SERVICE_ACCOUNT`, `STAGING_SSH_HOST_KEY` (dua kolom dari perintah tadi), dan `STAGING_GCP_ZONE` sesuai VM. Buat push ke `development`. Pastikan job Deploy staging hijau, cek header `X-Aksaranetra-Commit` sama dengan commit push, lalu coba satu audit dari UI.

Setiap push `development` yang lulus semua quality check langsung masuk antrean deploy. Deploy lama tidak menimpa commit baru jika branch bergerak saat build. Cadangan database sebelum migrasi otomatis ada di `/var/lib/aksaranetra-staging/backups`.

## Update dan rollback

Saat update, workflow menarik image revisi baru, menghentikan worker dan API, backup database staging jika ada migrasi, lalu migrasi dan mulai stack. Ulangi tes UI, API, dan satu audit. Untuk rollback, set `STAGING_IMAGE_TAG` ke tag sebelumnya yang masih lokal dan jalankan `staging up -d --wait --no-build`. Pulihkan backup staging dulu jika skema database tidak kompatibel.

Setelah rekaman, `staging stop caddy` menutup akses web. VM juga bisa dimatikan dari GCP saat selesai dipakai. Disk tetap tersimpan dan tetap ditagih.
