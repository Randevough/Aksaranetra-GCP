"use client";

import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import { useRouter } from "next/navigation";
import { Shuffle } from "lucide-react";
import type { AuditMode } from "@/lib/audit-api";
import {
  CURATED_EXAMPLE_SITES,
  EXAMPLE_SECTORS,
  type ExampleSector,
} from "@/lib/example-sites";
import { readRecentAudits } from "@/lib/recent-audits";
import styles from "./page.module.css";

interface RecentQuickItem {
  host: string;
  url: string;
}

function normalizeRecentHost(rawUrl: string): string {
  try {
    return new URL(rawUrl).hostname.toLowerCase().replace(/^www\./i, "");
  } catch {
    return rawUrl;
  }
}

function normalizePublicUrl(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const candidate = /^https?:\/\//i.test(trimmed)
    ? trimmed
    : `https://${trimmed}`;
  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    if (!parsed.hostname || !parsed.hostname.includes(".")) {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}

export default function PeriksaPage() {
  const [url, setUrl] = useState("");
  const [mode, setMode] = useState<AuditMode>("single");
  const [error, setError] = useState("");
  const [sector, setSector] = useState<ExampleSector>("Pemda");
  const [shuffleOffset, setShuffleOffset] = useState(0);
  const [recentItems, setRecentItems] = useState<RecentQuickItem[]>([]);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const router = useRouter();

  useEffect(() => {
    const search = new URLSearchParams(window.location.search);
    const prefill = search.get("url");
    const prefillMode = search.get("mode");
    if (prefill) queueMicrotask(() => setUrl(prefill));
    if (prefillMode === "multi") queueMicrotask(() => setMode("multi"));

    try {
      const audits = readRecentAudits();
      const seenHosts = new Set<string>();
      const deduped: RecentQuickItem[] = [];
      for (const item of audits) {
        if (item.status !== "completed") continue;
        const host = normalizeRecentHost(item.sourceUrl);
        if (!host || seenHosts.has(host)) continue;
        seenHosts.add(host);
        deduped.push({ host, url: item.sourceUrl });
        if (deduped.length >= 3) break;
      }
      if (deduped.length > 0) {
        queueMicrotask(() => setRecentItems(deduped));
      }
    } catch {
      // Abaikan bila localStorage tidak tersedia.
    }
  }, []);

  const sectorPool = CURATED_EXAMPLE_SITES.filter(
    (site) => site.sector === sector,
  );
  const visibleExamples = Array.from(
    { length: Math.min(3, sectorPool.length) },
    (_, idx) => sectorPool[(shuffleOffset + idx) % sectorPool.length],
  );

  const fillExampleUrl = (nextUrl: string) => {
    setUrl(nextUrl);
    setError("");
    inputRef.current?.focus();
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Masukkan alamat halaman terlebih dahulu.");
      inputRef.current?.focus();
      return;
    }
    const normalized = normalizePublicUrl(trimmed);
    if (!normalized) {
      setError(
        "Format alamat belum valid. Contoh: https://contoh.go.id atau contoh.go.id.",
      );
      inputRef.current?.focus();
      return;
    }
    setError("");
    const query =
      mode === "multi"
        ? `url=${encodeURIComponent(normalized)}&mode=multi&pages=3`
        : `url=${encodeURIComponent(normalized)}`;
    router.push(`/result?${query}`);
  };

  return (
    <main className={styles.main}>
      <div className="container">
        <section
          className={styles.formPanel}
          aria-labelledby="audit-title"
        >
          <div className={styles.formIntro}>
            <h1 id="audit-title">Periksa satu halaman</h1>
            <p>Tempel alamat halaman yang ingin diperiksa.</p>
          </div>

          <form className={styles.form} onSubmit={handleSubmit} noValidate>
            <div className={styles.inputGroup}>
              <label htmlFor="url-input" className="label">
                Alamat halaman
              </label>
              <input
                ref={inputRef}
                id="url-input"
                type="text"
                inputMode="url"
                className={`input ${styles.urlInput}`}
                placeholder="https://contoh.go.id/layanan"
                value={url}
                onChange={(event: ChangeEvent<HTMLInputElement>) => {
                  setUrl(event.target.value);
                  if (error) setError("");
                }}
                aria-invalid={error ? "true" : "false"}
                aria-describedby={error ? "url-hint url-error" : "url-hint"}
                required
                autoComplete="url"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
              />
              <p id="url-hint" className="hint">
                Gunakan halaman publik tanpa login; protokol https:// ditambahkan otomatis.
              </p>
              {error && (
                <p id="url-error" className={styles.errorText} role="alert">
                  {error}
                </p>
              )}
            </div>

            <fieldset className={styles.modeFieldset}>
              <legend className="label">Cakupan pemeriksaan</legend>
              <div className={styles.modeSegmented}>
                <input
                  type="radio"
                  id="mode-single"
                  name="audit-mode"
                  value="single"
                  checked={mode === "single"}
                  onChange={() => setMode("single")}
                  className={styles.modeRadio}
                  aria-describedby="mode-helper"
                />
                <label htmlFor="mode-single" className={styles.modeOption}>
                  1 Halaman (Cepat)
                </label>

                <input
                  type="radio"
                  id="mode-multi"
                  name="audit-mode"
                  value="multi"
                  checked={mode === "multi"}
                  onChange={() => setMode("multi")}
                  className={styles.modeRadio}
                  aria-describedby="mode-helper"
                />
                <label htmlFor="mode-multi" className={styles.modeOption}>
                  Multi-Halaman (3 Halaman)
                </label>
              </div>
              <p id="mode-helper" className="hint">
                1 halaman untuk cek cepat, atau Multi-Halaman untuk menelusuri 3 halaman.
              </p>
            </fieldset>

            <button
              type="submit"
              className={`btn btn-primary ${styles.submitBtn}`}
            >
              Mulai pemeriksaan
            </button>
          </form>

          <div className={styles.cardFooter}>
            <div className={styles.examplesSection}>
              <div className={styles.examplesHeader}>
                <span className={styles.examplesLabel}>Coba contoh</span>
                <span className={styles.modeNote}>
                  {mode === "multi"
                    ? "Mengisi beranda portal (3 halaman)"
                    : "Mengisi halaman spesifik (1 halaman)"}
                </span>
                <button
                  type="button"
                  className={styles.shuffleButton}
                  aria-label="Acak contoh situs"
                  onClick={() => setShuffleOffset((prev) => prev + 1)}
                >
                  <Shuffle size={13} strokeWidth={2} aria-hidden="true" />
                  <span>Acak</span>
                </button>
              </div>

              <div
                className={styles.sectorChips}
                role="group"
                aria-label="Filter sektor contoh"
              >
                {EXAMPLE_SECTORS.map((item) => (
                  <button
                    key={item}
                    type="button"
                    className={styles.sectorChip}
                    aria-pressed={sector === item}
                    onClick={() => {
                      setSector(item);
                      setShuffleOffset(0);
                    }}
                  >
                    {item}
                  </button>
                ))}
              </div>

              <div className={styles.exampleButtons}>
                {visibleExamples.map((site) => {
                  const targetUrl =
                    mode === "multi" ? site.multiUrl : site.singleUrl;
                  return (
                    <button
                      key={site.id}
                      type="button"
                      className={styles.exampleButton}
                      title={targetUrl}
                      aria-label={`Isi contoh ${site.label} (${site.caseTag}, mode ${mode === "multi" ? "Multi-Halaman" : "1 Halaman"})`}
                      onClick={() => fillExampleUrl(targetUrl)}
                    >
                      <span>{site.label}</span>
                      <span className={styles.exampleTag}>{site.caseTag}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {recentItems.length > 0 && (
              <div className={styles.recentSection}>
                <span className={styles.examplesLabel}>Baru kamu cek</span>
                <div className={styles.exampleButtons}>
                  {recentItems.map((item) => (
                    <button
                      key={item.host}
                      type="button"
                      className={styles.recentButton}
                      title={item.url}
                      onClick={() => fillExampleUrl(item.url)}
                    >
                      {item.host}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
