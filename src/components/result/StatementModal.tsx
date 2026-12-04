"use client";

import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { badgeUrl, type Snapshot } from "@/lib/audit-api";
import { extractHost } from "./wave2-types";
import styles from "./StatementModal.module.css";

type ModalTab = "statement" | "badge";
type StatementViewMode = "preview" | "html" | "markdown";

function formatTanggalIndonesia(iso?: string): string {
  const bulan = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
  ];
  const date = iso ? new Date(iso) : new Date();
  if (Number.isNaN(date.getTime())) return "Tanggal belum tercatat";
  return `${date.getDate()} ${bulan[date.getMonth()]} ${date.getFullYear()}`;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function resolveHttpUrl(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

function triggerHtmlDownload(filename: string, content: string) {
  const blob = new Blob([content], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function StatementModal({
  open,
  onClose,
  snapshot,
}: {
  open: boolean;
  onClose: () => void;
  snapshot: Snapshot;
}) {
  const [activeTab, setActiveTab] = useState<ModalTab>("statement");
  const [viewMode, setViewMode] = useState<StatementViewMode>("preview");
  const [institutionName, setInstitutionName] = useState("");
  const [statementUrl, setStatementUrl] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [copiedKind, setCopiedKind] = useState<string | null>(null);
  const [copyMessage, setCopyMessage] = useState("");

  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const statementTabRef = useRef<HTMLButtonElement | null>(null);
  const badgeTabRef = useRef<HTMLButtonElement | null>(null);

  const titleId = useId();
  const institutionInputId = useId();
  const statementUrlInputId = useId();
  const statementUrlHintId = useId();
  const contactInputId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open]);

  // Fallback light-dismiss for browsers without <dialog closedby="any">
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if ("closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };

    const handlePointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const handlePointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener("pointerdown", handlePointerDown);
    dialog.addEventListener("pointerup", handlePointerUp);
    return () => {
      dialog.removeEventListener("pointerdown", handlePointerDown);
      dialog.removeEventListener("pointerup", handlePointerUp);
    };
  }, []);

  const rawSiteUrl = snapshot.source.finalUrl || snapshot.source.requestedUrl;
  const safeSiteUrl = resolveHttpUrl(rawSiteUrl) ?? "#";
  const host = extractHost(rawSiteUrl);
  const defaultTitle = snapshot.source.siteLabel || snapshot.source.title || host;
  const displayTitle = institutionName.trim() || defaultTitle;
  const afterScore = snapshot.score
    ? Math.round(snapshot.score.afterScore)
    : 0;
  const beforeScore = snapshot.score
    ? Math.round(snapshot.score.beforeScore)
    : 0;
  const grade = snapshot.score?.grade ?? "-";
  const auditDate = formatTanggalIndonesia(snapshot.capturedAt);
  const remainingIssues = snapshot.summary.afterTotal ?? 0;

  const contactDisplay = contactEmail.trim() || "[isi email/kontak bantuan]";
  const validStatementUrl = resolveHttpUrl(statementUrl);
  const badgeTargetUrl = validStatementUrl ?? safeSiteUrl;

  const statementMarkdown = useMemo(() => {
    return [
      `# Pernyataan Aksesibilitas: ${displayTitle}`,
      "",
      `Pengelola situs **${displayTitle}** (${safeSiteUrl}) berkomitmen membuat situs ini mudah diakses oleh semua pengunjung, termasuk penyandang disabilitas.`,
      "",
      "## Standar & Dasar Hukum",
      "- **UU No. 8 Tahun 2016** tentang Penyandang Disabilitas.",
      "- **PP No. 42 Tahun 2020** tentang Aksesibilitas Pelayanan Publik.",
      "- **PermenPANRB No. 11 Tahun 2024** tentang Pelayanan Publik Ramah Kelompok Rentan.",
      "- **SNI ISO/IEC 40500** (WCAG 2.1 Level AA).",
      "",
      "## Hasil Pemeriksaan Terakhir",
      `- **Tanggal pemeriksaan:** ${auditDate}`,
      `- **Skor otomatis:** ${afterScore}/100 (${grade}); sebelum perbaikan otomatis: ${beforeScore}/100; sisa temuan: ${remainingIssues}.`,
      "- **Batas uji otomatis:** Pemeriksaan otomatis baru mencakup sekitar 30–57% kriteria WCAG 2.1 Level AA dan tetap perlu uji pengguna langsung.",
      "",
      "## Laporkan Kendala Akses",
      `Jika Anda menemui bagian yang sulit diakses atau dibaca, hubungi pengelola melalui ${contactDisplay}.`,
    ].join("\n");
  }, [
    afterScore,
    auditDate,
    beforeScore,
    contactDisplay,
    displayTitle,
    grade,
    remainingIssues,
    safeSiteUrl,
  ]);

  const statementHtml = useMemo(() => {
    return [
      `<section aria-labelledby="pernyataan-aksesibilitas">`,
      `  <h1 id="pernyataan-aksesibilitas">Pernyataan Aksesibilitas: ${escapeHtml(displayTitle)}</h1>`,
      `  <p>Pengelola situs <strong>${escapeHtml(displayTitle)}</strong> (<a href="${escapeHtml(safeSiteUrl)}">${escapeHtml(safeSiteUrl)}</a>) berkomitmen membuat situs ini mudah diakses oleh semua pengunjung, termasuk penyandang disabilitas.</p>`,
      `  <h2>Standar &amp; Dasar Hukum</h2>`,
      `  <ul>`,
      `    <li><strong>UU No. 8 Tahun 2016</strong> tentang Penyandang Disabilitas.</li>`,
      `    <li><strong>PP No. 42 Tahun 2020</strong> tentang Aksesibilitas Pelayanan Publik.</li>`,
      `    <li><strong>PermenPANRB No. 11 Tahun 2024</strong> tentang Pelayanan Publik Ramah Kelompok Rentan.</li>`,
      `    <li><strong>SNI ISO/IEC 40500</strong> (WCAG 2.1 Level AA).</li>`,
      `  </ul>`,
      `  <h2>Hasil Pemeriksaan Terakhir</h2>`,
      `  <ul>`,
      `    <li><strong>Tanggal pemeriksaan:</strong> ${escapeHtml(auditDate)}</li>`,
      `    <li><strong>Skor otomatis:</strong> ${afterScore}/100 (${escapeHtml(grade)}); sebelum perbaikan otomatis: ${beforeScore}/100; sisa temuan: ${remainingIssues}.</li>`,
      `    <li><strong>Batas uji otomatis:</strong> Pemeriksaan otomatis baru mencakup sekitar 30–57% kriteria WCAG 2.1 Level AA dan tetap perlu uji pengguna langsung.</li>`,
      `  </ul>`,
      `  <h2>Laporkan Kendala Akses</h2>`,
      `  <p>Jika Anda menemui bagian yang sulit diakses atau dibaca, hubungi pengelola melalui ${escapeHtml(contactDisplay)}.</p>`,
      `</section>`,
    ].join("\n");
  }, [
    afterScore,
    auditDate,
    beforeScore,
    contactDisplay,
    displayTitle,
    grade,
    remainingIssues,
    safeSiteUrl,
  ]);

  const standaloneHtml = useMemo(() => {
    const jsonLd = JSON.stringify(
      {
        "@context": "https://schema.org",
        "@type": "WebPage",
        name: `Pernyataan Aksesibilitas: ${displayTitle}`,
        url: badgeTargetUrl,
        dateModified: snapshot.capturedAt || new Date().toISOString(),
        accessibilitySummary: `Skor pemeriksaan otomatis ${afterScore}/100 (${grade}) mengacu pada WCAG 2.1 Level AA (SNI ISO/IEC 40500).`,
      },
      null,
      2,
    )
      .replace(/</g, "\\u003c")
      .replace(/>/g, "\\u003e");

    return [
      "<!DOCTYPE html>",
      '<html lang="id">',
      "<head>",
      '  <meta charset="utf-8" />',
      '  <meta name="viewport" content="width=device-width, initial-scale=1" />',
      `  <title>Pernyataan Aksesibilitas: ${escapeHtml(displayTitle)}</title>`,
      "  <style>",
      "    body { font-family: system-ui, -apple-system, sans-serif; line-height: 1.65; color: #16181d; background: #f8fafc; margin: 0; padding: 32px 16px; }",
      "    main { max-width: 720px; margin: 0 auto; background: #ffffff; border: 1px solid rgba(15, 23, 42, 0.1); border-radius: 16px; padding: 28px 32px; }",
      "    h1 { font-size: 1.5rem; line-height: 1.25; margin-top: 0; }",
      "    h2 { font-size: 1.125rem; margin-top: 1.5rem; }",
      "    ul { padding-left: 1.25rem; }",
      "    a { color: #1d4ed8; }",
      "  </style>",
      `  <script type="application/ld+json">\n${jsonLd}\n  </script>`,
      "</head>",
      "<body>",
      "  <main>",
      statementHtml
        .split("\n")
        .map((line) => `    ${line}`)
        .join("\n"),
      "  </main>",
      "</body>",
      "</html>",
    ].join("\n");
  }, [
    afterScore,
    badgeTargetUrl,
    displayTitle,
    grade,
    snapshot.capturedAt,
    statementHtml,
  ]);

  const badgeSrc = badgeUrl(host);
  const badgeAlt = `AksaraNetra (Skor Otomatis): ${afterScore}/100 (${grade}) untuk ${host}`;
  const badgeHtmlSnippet = `<a href="${escapeHtml(badgeTargetUrl)}" target="_blank" rel="noopener noreferrer"><img src="${escapeHtml(badgeSrc)}" alt="${escapeHtml(badgeAlt)}" height="20" /></a>`;
  const markdownTargetUrl = badgeTargetUrl
    .replace(/\(/g, "%28")
    .replace(/\)/g, "%29");
  const badgeMarkdownSnippet = `[![${badgeAlt}](${badgeSrc})](${markdownTargetUrl})`;

  const copyPayload = async (kind: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKind(kind);
      setCopyMessage(`${kind} berhasil disalin ke papan klip.`);
      setTimeout(() => {
        setCopiedKind((curr) => (curr === kind ? null : curr));
      }, 2400);
    } catch {
      setCopyMessage("Gagal menyalin otomatis. Salin teks dari kotak pratinjau.");
    }
  };

  const handleTabKeyDown = (
    e: KeyboardEvent<HTMLButtonElement>,
    current: ModalTab,
  ) => {
    if (
      e.key === "ArrowRight" ||
      e.key === "ArrowLeft" ||
      e.key === "Home" ||
      e.key === "End"
    ) {
      e.preventDefault();
      const next: ModalTab =
        e.key === "Home"
          ? "statement"
          : e.key === "End"
            ? "badge"
            : current === "statement"
              ? "badge"
              : "statement";
      setActiveTab(next);
      requestAnimationFrame(() => {
        (next === "statement" ? statementTabRef : badgeTabRef).current?.focus();
      });
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      {...({ closedby: "any" } as Record<string, string>)}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClose={onClose}
    >
      <div className={styles.header}>
        <h2
          id={titleId}
          style={{
            fontSize: "19px",
            fontWeight: 800,
            lineHeight: 1.25,
            color: "var(--color-heading)",
          }}
        >
          Publikasi &amp; Badge
        </h2>
        <button
          type="button"
          className={styles.closeBtn}
          onClick={onClose}
        >
          Tutup
        </button>
      </div>

      <div
        role="tablist"
        aria-label="Pilih format publikasi aksesibilitas"
        className={styles.tablist}
      >
        <button
          ref={statementTabRef}
          id="statement-modal-tab-a"
          type="button"
          role="tab"
          aria-selected={activeTab === "statement"}
          tabIndex={activeTab === "statement" ? 0 : -1}
          className={styles.tabBtn}
          onClick={() => setActiveTab("statement")}
          onKeyDown={(e) => handleTabKeyDown(e, "statement")}
        >
          Pernyataan Aksesibilitas
        </button>
        <button
          ref={badgeTabRef}
          id="statement-modal-tab-b"
          type="button"
          role="tab"
          aria-selected={activeTab === "badge"}
          tabIndex={activeTab === "badge" ? 0 : -1}
          className={styles.tabBtn}
          onClick={() => setActiveTab("badge")}
          onKeyDown={(e) => handleTabKeyDown(e, "badge")}
        >
          Badge Skor
        </button>
      </div>

      <div className={styles.body}>
        <p className="sr-only" aria-live="polite" aria-atomic="true">
          {copyMessage}
        </p>

        <div
          role="tabpanel"
          aria-labelledby="statement-modal-tab-a"
          hidden={activeTab !== "statement"}
        >
          <div className={styles.panelInner}>
            <div className={styles.honestyBanner}>
              Buat halaman resmi yang menjelaskan kondisi aksesibilitas situs
              dan kontak bantuan untuk dipasang di footer web. Skor otomatis{" "}
              <strong>
                {afterScore}/100 ({grade})
              </strong>{" "}
              baru mencakup sekitar 30–57% kriteria WCAG 2.1 AA, jadi tetap
              perlu uji pengguna langsung.
            </div>

            <div className={styles.fieldsGrid}>
              <div className={styles.fieldRow}>
                <label htmlFor={institutionInputId}>
                  Nama instansi / situs
                </label>
                <input
                  id={institutionInputId}
                  type="text"
                  className="input"
                  placeholder={defaultTitle}
                  value={institutionName}
                  onChange={(e) => setInstitutionName(e.target.value)}
                />
              </div>

              <div className={styles.fieldRow}>
                <label htmlFor={contactInputId}>
                  Email / kontak bantuan
                </label>
                <input
                  id={contactInputId}
                  type="text"
                  className="input"
                  placeholder="ppid@instansi.go.id"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                />
              </div>

              <div className={`${styles.fieldRow} ${styles.fieldRowFull}`}>
                <label htmlFor={statementUrlInputId}>
                  Link halaman pernyataan di situsmu (opsional)
                </label>
                <input
                  id={statementUrlInputId}
                  type="url"
                  className="input"
                  aria-describedby={statementUrlHintId}
                  placeholder={`https://${host}/aksesibilitas`}
                  value={statementUrl}
                  onChange={(e) => setStatementUrl(e.target.value)}
                />
                <p id={statementUrlHintId} className={styles.fieldHint}>
                  Jika diisi, klik badge akan membuka halaman ini.
                </p>
              </div>
            </div>

            <div className={styles.viewToolbar}>
              <span className={styles.viewLabel}>Tampilan pernyataan</span>
              <div
                className={styles.viewToggle}
                role="group"
                aria-label="Mode tampilan pernyataan"
              >
                {(
                  [
                    { id: "preview", label: "Pratinjau" },
                    { id: "html", label: "HTML" },
                    { id: "markdown", label: "Markdown" },
                  ] as const
                ).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={styles.viewToggleBtn}
                    aria-pressed={viewMode === item.id}
                    onClick={() => setViewMode(item.id)}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            {viewMode === "preview" ? (
              <article
                className={styles.renderedPreview}
                aria-label="Pratinjau pernyataan aksesibilitas"
              >
                <h3>Pernyataan Aksesibilitas: {displayTitle}</h3>
                <p>
                  Pengelola situs <strong>{displayTitle}</strong> (
                  <a
                    href={safeSiteUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {safeSiteUrl}
                  </a>
                  ) berkomitmen membuat situs ini mudah diakses oleh semua
                  pengunjung, termasuk penyandang disabilitas.
                </p>
                <h4>Standar &amp; Dasar Hukum</h4>
                <ul>
                  <li>
                    <strong>UU No. 8 Tahun 2016</strong> tentang Penyandang
                    Disabilitas.
                  </li>
                  <li>
                    <strong>PP No. 42 Tahun 2020</strong> tentang Aksesibilitas
                    Pelayanan Publik.
                  </li>
                  <li>
                    <strong>PermenPANRB No. 11 Tahun 2024</strong> tentang
                    Pelayanan Publik Ramah Kelompok Rentan.
                  </li>
                  <li>
                    <strong>SNI ISO/IEC 40500</strong> (WCAG 2.1 Level AA).
                  </li>
                </ul>
                <h4>Hasil Pemeriksaan Terakhir</h4>
                <ul>
                  <li>
                    <strong>Tanggal pemeriksaan:</strong> {auditDate}
                  </li>
                  <li>
                    <strong>Skor otomatis:</strong> {afterScore}/100 ({grade});
                    sebelum perbaikan otomatis: {beforeScore}/100; sisa temuan:{" "}
                    {remainingIssues}.
                  </li>
                  <li>
                    <strong>Batas uji otomatis:</strong> Pemeriksaan otomatis
                    baru mencakup sekitar 30–57% kriteria WCAG 2.1 Level AA dan
                    tetap perlu uji pengguna langsung.
                  </li>
                </ul>
                <h4>Laporkan Kendala Akses</h4>
                <p>
                  Jika Anda menemui bagian yang sulit diakses atau dibaca,
                  hubungi pengelola melalui <strong>{contactDisplay}</strong>.
                </p>
              </article>
            ) : (
              <pre className={styles.previewBox}>
                {viewMode === "html" ? statementHtml : statementMarkdown}
              </pre>
            )}

            <div className={styles.actionRow}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() =>
                  void copyPayload("HTML pernyataan", statementHtml)
                }
              >
                {copiedKind === "HTML pernyataan"
                  ? "HTML Tersalin"
                  : "Salin HTML"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() =>
                  void copyPayload("Markdown pernyataan", statementMarkdown)
                }
              >
                {copiedKind === "Markdown pernyataan"
                  ? "Markdown Tersalin"
                  : "Salin Markdown"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() =>
                  triggerHtmlDownload(
                    `pernyataan-aksesibilitas-${host}.html`,
                    standaloneHtml,
                  )
                }
              >
                Unduh .html
              </button>
            </div>
          </div>
        </div>

        <div
          role="tabpanel"
          aria-labelledby="statement-modal-tab-b"
          hidden={activeTab !== "badge"}
        >
          <div className={styles.panelInner}>
            <p className={styles.badgeLead}>
              Tempel kode di bawah ini ke footer situs untuk menampilkan skor
              aksesibilitas otomatis.
            </p>

            <div className={styles.badgeStage}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={badgeSrc}
                alt={badgeAlt}
                height={20}
                style={{ width: "auto", height: "20px" }}
              />
              <p className={styles.badgeNote}>
                Badge menampilkan skor otomatis{" "}
                <strong>
                  {afterScore}/100 ({grade})
                </strong>{" "}
                dan saat diklik membuka{" "}
                {validStatementUrl
                  ? "link halaman pernyataan yang kamu isi di tab Pernyataan Aksesibilitas"
                  : "alamat situs ini (isi Link halaman pernyataan di tab pertama agar badge mengarah ke sana)"}
                .
              </p>
            </div>

            <pre className={styles.previewBox}>{badgeHtmlSnippet}</pre>

            <div className={styles.actionRow}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void copyPayload("HTML badge", badgeHtmlSnippet)}
              >
                {copiedKind === "HTML badge" ? "HTML Tersalin" : "Salin HTML"}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() =>
                  void copyPayload("Markdown badge", badgeMarkdownSnippet)
                }
              >
                {copiedKind === "Markdown badge"
                  ? "Markdown Tersalin"
                  : "Salin Markdown"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </dialog>
  );
}
