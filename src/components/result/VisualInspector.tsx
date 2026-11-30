"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type Dispatch,
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  type SetStateAction,
} from "react";
import { MoveHorizontal } from "lucide-react";
import type { AuditIssue, PageReadiness, TabStop } from "@/lib/audit-api";
import styles from "./VisualInspector.module.css";

type ModeKey = "pins" | "focus" | "compare";

const IMPACT_LABEL: Record<AuditIssue["impact"], string> = {
  critical: "Kritis",
  serious: "Serius",
  moderate: "Sedang",
  minor: "Rendah",
};

export default function VisualInspector({
  beforeUrl,
  afterUrl,
  issues = [],
  tabStops = [],
  readiness,
  selectedIssueId,
  onSelectIssue,
  onJumpToIssue,
}: {
  beforeUrl?: string | null;
  afterUrl?: string | null;
  issues?: AuditIssue[];
  tabStops?: TabStop[];
  readiness?: PageReadiness;
  selectedIssueId?: string | null;
  onSelectIssue?: (issueId: string) => void;
  onJumpToIssue?: (issueId: string) => void;
}) {
  const [activeMode, setActiveMode] = useState<ModeKey>("pins");
  const [sliderPos, setSliderPos] = useState(50);
  const [isDraggingCompare, setIsDraggingCompare] = useState(false);
  const [beforeBroken, setBeforeBroken] = useState(false);
  const [afterBroken, setAfterBroken] = useState(false);
  const [beforeDims, setBeforeDims] = useState<{
    url: string;
    width: number;
    height: number;
  } | null>(null);
  const [afterDims, setAfterDims] = useState<{
    url: string;
    width: number;
    height: number;
  } | null>(null);
  const compareStageRef = useRef<HTMLDivElement | null>(null);
  const beforeImgRef = useRef<HTMLImageElement | null>(null);
  const afterImgRef = useRef<HTMLImageElement | null>(null);

  const syncImageDims = useCallback(
    (
      img: HTMLImageElement | null,
      url: string | null | undefined,
      setter: Dispatch<
        SetStateAction<{ url: string; width: number; height: number } | null>
      >,
    ) => {
      if (
        !img ||
        !url ||
        !img.complete ||
        img.naturalWidth <= 0 ||
        img.naturalHeight <= 0
      ) {
        return;
      }
      setter((prev) =>
        prev &&
        prev.url === url &&
        prev.width === img.naturalWidth &&
        prev.height === img.naturalHeight
          ? prev
          : { url, width: img.naturalWidth, height: img.naturalHeight },
      );
    },
    [],
  );

  useEffect(() => {
    syncImageDims(beforeImgRef.current, beforeUrl, setBeforeDims);
  }, [beforeUrl, syncImageDims]);

  useEffect(() => {
    syncImageDims(afterImgRef.current, afterUrl, setAfterDims);
  }, [afterUrl, syncImageDims]);

  const updateSliderFromPointer = useCallback((clientX: number) => {
    const stage = compareStageRef.current;
    if (!stage) return;
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0) return;
    const pct = Math.round(((clientX - rect.left) / rect.width) * 100);
    setSliderPos(Math.max(0, Math.min(100, pct)));
  }, []);

  const handleComparePointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    setIsDraggingCompare(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
    updateSliderFromPointer(e.clientX);
  };

  const handleComparePointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!isDraggingCompare) return;
    updateSliderFromPointer(e.clientX);
  };

  const handleComparePointerEnd = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!isDraggingCompare) return;
    setIsDraggingCompare(false);
    if (e.currentTarget.hasPointerCapture?.(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  const tabRefs = useRef<Record<ModeKey, HTMLButtonElement | null>>({
    pins: null,
    focus: null,
    compare: null,
  });

  const stageWidth = readiness?.viewport?.width || 1280;
  const rawPageHeight = readiness?.pageHeight || readiness?.viewport?.height || 800;

  const activeBeforeDims = beforeDims?.url === beforeUrl ? beforeDims : null;
  const activeAfterDims = afterDims?.url === afterUrl ? afterDims : null;
  const beforeStageHeight =
    activeBeforeDims && activeBeforeDims.width > 0
      ? Math.max(
          1,
          Math.round((activeBeforeDims.height / activeBeforeDims.width) * stageWidth),
        )
      : rawPageHeight;
  const compareStageHeight =
    activeAfterDims && activeAfterDims.width > 0
      ? Math.max(
          1,
          Math.round((activeAfterDims.height / activeAfterDims.width) * stageWidth),
        )
      : beforeStageHeight;

  const pinnedIssues = useMemo(
    () => issues.filter((item) => item.boundingBox !== null),
    [issues],
  );

  const numberedPinnedIssues = useMemo(
    () => pinnedIssues.map((issue, idx) => ({ issue, number: idx + 1 })),
    [pinnedIssues],
  );

  const visiblePinnedIssues = useMemo(
    () =>
      numberedPinnedIssues.filter(
        ({ issue }) => issue.boundingBox!.y <= beforeStageHeight,
      ),
    [numberedPinnedIssues, beforeStageHeight],
  );

  const offCanvasPinnedIssues = useMemo(
    () =>
      activeBeforeDims
        ? numberedPinnedIssues.filter(
            ({ issue }) => issue.boundingBox!.y > beforeStageHeight,
          )
        : [],
    [activeBeforeDims, numberedPinnedIssues, beforeStageHeight],
  );

  const visibleTabStops = useMemo(
    () => tabStops.filter((stop) => stop.rect.y <= beforeStageHeight),
    [tabStops, beforeStageHeight],
  );

  const selectedIssue = useMemo(
    () =>
      pinnedIssues.find((item) => item.id === selectedIssueId) ??
      pinnedIssues[0] ??
      null,
    [pinnedIssues, selectedIssueId],
  );

  const focusFlags = useMemo(() => {
    const obscuredCount = tabStops.filter((s) => s.obscured).length;
    const noFocusCount = tabStops.filter((s) => !s.hasVisibleFocus).length;
    return { obscuredCount, noFocusCount };
  }, [tabStops]);

  const tabOrder: ModeKey[] = ["pins", "focus", "compare"];
  const handleTabKeyDown = (e: KeyboardEvent<HTMLButtonElement>, current: ModeKey) => {
    const idx = tabOrder.indexOf(current);
    let nextIdx = -1;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabOrder.length;
    else if (e.key === "ArrowLeft")
      nextIdx = (idx - 1 + tabOrder.length) % tabOrder.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = tabOrder.length - 1;

    if (nextIdx !== -1) {
      e.preventDefault();
      const nextTab = tabOrder[nextIdx];
      setActiveMode(nextTab);
      tabRefs.current[nextTab]?.focus();
    }
  };

  const hasBefore = Boolean(beforeUrl) && !beforeBroken;
  const hasAfter = Boolean(afterUrl) && !afterBroken;
  const fullImageHref = activeMode === "compare" ? afterUrl || beforeUrl : beforeUrl || afterUrl;

  const toPercentX = (x: number) =>
    Math.max(2, Math.min(97, (x / stageWidth) * 100));
  const toPercentY = (y: number, stageH: number = beforeStageHeight) =>
    Math.max(1, Math.min(98, (y / Math.max(1, stageH)) * 100));

  return (
    <section className={styles.wrapper} aria-label="Inspeksi visual halaman">
      <div className={styles.toolbarRow}>
        <div
          role="tablist"
          aria-label="Mode inspeksi visual halaman"
          className={styles.tabList}
        >
          <button
            ref={(el) => {
              tabRefs.current.pins = el;
            }}
            id="inspector-tab-pins"
            type="button"
            role="tab"
            aria-selected={activeMode === "pins"}
            tabIndex={activeMode === "pins" ? 0 : -1}
            className={styles.tabBtn}
            onClick={() => setActiveMode("pins")}
            onKeyDown={(e) => handleTabKeyDown(e, "pins")}
          >
            Pin Temuan ({pinnedIssues.length})
          </button>
          <button
            ref={(el) => {
              tabRefs.current.focus = el;
            }}
            id="inspector-tab-focus"
            type="button"
            role="tab"
            aria-selected={activeMode === "focus"}
            tabIndex={activeMode === "focus" ? 0 : -1}
            className={styles.tabBtn}
            onClick={() => setActiveMode("focus")}
            onKeyDown={(e) => handleTabKeyDown(e, "focus")}
          >
            Urutan Fokus ({tabStops.length})
          </button>
          <button
            ref={(el) => {
              tabRefs.current.compare = el;
            }}
            id="inspector-tab-compare"
            type="button"
            role="tab"
            aria-selected={activeMode === "compare"}
            tabIndex={activeMode === "compare" ? 0 : -1}
            className={styles.tabBtn}
            onClick={() => setActiveMode("compare")}
            onKeyDown={(e) => handleTabKeyDown(e, "compare")}
          >
            Sebelum &amp; Sesudah
          </button>
        </div>

        {fullImageHref && (
          <a
            href={fullImageHref}
            target="_blank"
            rel="noopener noreferrer"
            className={styles.fullImageLink}
          >
            Buka gambar penuh
            <span className="sr-only"> (buka di tab baru)</span>
          </a>
        )}
      </div>

      {/* Mode 1: Pin Temuan */}
      <div
        role="tabpanel"
        aria-labelledby="inspector-tab-pins"
        hidden={activeMode !== "pins"}
      >
        <div className={styles.panelBox}>
          {hasBefore ? (
            <div
              className={styles.canvasViewport}
              tabIndex={0}
              role="region"
              aria-label="Gulir pratinjau halaman dengan pin temuan"
            >
              <div
                className={styles.canvasWrap}
                style={{ aspectRatio: `${stageWidth} / ${beforeStageHeight}` }}
              >
                <img
                  ref={beforeImgRef}
                  src={beforeUrl!}
                  alt="Tangkapan layar halaman sebelum perbaikan dengan penanda lokasi temuan"
                  className={styles.canvasImg}
                  onLoad={(e) =>
                    syncImageDims(e.currentTarget, beforeUrl, setBeforeDims)
                  }
                  onError={() => setBeforeBroken(true)}
                />
                {visiblePinnedIssues.map(({ issue, number }) => {
                  const box = issue.boundingBox!;
                  const left = toPercentX(box.x);
                  const top = toPercentY(box.y, beforeStageHeight);
                  const active = selectedIssue?.id === issue.id;
                  return (
                    <button
                      key={issue.id}
                      type="button"
                      className={`${styles.pin} ${styles[`pin_${issue.impact}`]} ${
                        active ? styles.pinActive : ""
                      }`}
                      style={{ left: `${left}%`, top: `${top}%` }}
                      aria-label={`Pin ${number}: ${IMPACT_LABEL[issue.impact]}, ${issue.titleId}`}
                      aria-pressed={active}
                      onClick={() => onSelectIssue?.(issue.id)}
                    >
                      {number}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className={styles.emptyNotice}>
              <p>
                Gambar halaman belum tersedia. Lihat detail di tab Daftar Temuan.
              </p>
            </div>
          )}

          {offCanvasPinnedIssues.length > 0 && (
            <div className={styles.offCanvasRow}>
              <span className={styles.offCanvasLabel}>
                {offCanvasPinnedIssues.length} temuan berada di bawah area tangkapan layar:
              </span>
              <div className={styles.offCanvasChips}>
                {offCanvasPinnedIssues.map(({ issue, number }) => {
                  const active = selectedIssue?.id === issue.id;
                  return (
                    <button
                      key={issue.id}
                      type="button"
                      className={`${styles.offCanvasChip} ${
                        active ? styles.offCanvasChipActive : ""
                      }`}
                      aria-label={`Pin ${number}: ${IMPACT_LABEL[issue.impact]}, ${issue.titleId}`}
                      aria-pressed={active}
                      onClick={() => onSelectIssue?.(issue.id)}
                    >
                      #{number}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {selectedIssue && (
            <div className={styles.pinDetailBar} aria-live="polite">
              <div className={styles.pinDetailText}>
                <span
                  className={`${styles.badge} ${styles[`badge_${selectedIssue.impact}`]}`}
                >
                  {IMPACT_LABEL[selectedIssue.impact]}
                </span>
                <strong>{selectedIssue.titleId}</strong>
                <code>{selectedIssue.selector}</code>
              </div>
              {onJumpToIssue && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => onJumpToIssue(selectedIssue.id)}
                >
                  Lihat Detail
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Mode 2: Alur Fokus Keyboard */}
      <div
        role="tabpanel"
        aria-labelledby="inspector-tab-focus"
        hidden={activeMode !== "focus"}
      >
        <div className={styles.panelBox}>
          <div className={styles.focusSummaryRow}>
            <span>
              Titik Tab: <strong>{tabStops.length}</strong>
            </span>
            <span className={focusFlags.obscuredCount > 0 ? styles.flagWarn : styles.flagOk}>
              Tertutup (WCAG 2.4.11):{" "}
              <strong>{focusFlags.obscuredCount}</strong>
            </span>
            <span className={focusFlags.noFocusCount > 0 ? styles.flagWarn : styles.flagOk}>
              Tanpa fokus terlihat (WCAG 2.4.7):{" "}
              <strong>{focusFlags.noFocusCount}</strong>
            </span>
          </div>

          {hasBefore && tabStops.length > 0 ? (
            <div
              className={styles.canvasViewport}
              tabIndex={0}
              role="region"
              aria-label="Gulir visualisasi urutan fokus keyboard"
            >
              <div
                className={styles.canvasWrap}
                style={{ aspectRatio: `${stageWidth} / ${beforeStageHeight}` }}
              >
                <img
                  src={beforeUrl!}
                  alt="Visualisasi urutan fokus keyboard pada halaman sebelum perbaikan"
                  className={styles.canvasImg}
                  onLoad={(e) =>
                    syncImageDims(e.currentTarget, beforeUrl, setBeforeDims)
                  }
                  onError={() => setBeforeBroken(true)}
                />
                <svg
                  className={styles.focusSvg}
                  viewBox={`0 0 ${stageWidth} ${beforeStageHeight}`}
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <polyline
                    fill="none"
                    stroke="#1d4ed8"
                    strokeWidth="3"
                    strokeDasharray="8 6"
                    points={visibleTabStops
                      .map(
                        (s) =>
                          `${s.rect.x + s.rect.width / 2},${s.rect.y + s.rect.height / 2}`,
                      )
                      .join(" ")}
                  />
                </svg>
                {visibleTabStops.map((stop) => {
                  const hasIssue = stop.obscured || !stop.hasVisibleFocus;
                  return (
                    <span
                      key={`${stop.index}-${stop.selector}`}
                      className={`${styles.tabMarker} ${
                        hasIssue ? styles.tabMarkerWarn : styles.tabMarkerOk
                      }`}
                      style={{
                        left: `${toPercentX(stop.rect.x)}%`,
                        top: `${toPercentY(stop.rect.y, beforeStageHeight)}%`,
                      }}
                      title={`#${stop.index} ${stop.label || stop.tag}`}
                    >
                      {stop.index}
                    </span>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className={styles.emptyNotice}>
              <p>Data urutan Tab belum tersedia.</p>
            </div>
          )}

          {tabStops.length > 0 && (
            <div
              className={styles.tableWrap}
              tabIndex={0}
              role="region"
              aria-label="Daftar urutan fokus keyboard"
            >
              <table className={styles.focusTable}>
                <thead>
                  <tr>
                    <th scope="col">Urutan</th>
                    <th scope="col">Elemen</th>
                    <th scope="col">Fokus Terlihat (2.4.7)</th>
                    <th scope="col">Tidak Tertutup (2.4.11)</th>
                  </tr>
                </thead>
                <tbody>
                  {tabStops.map((stop) => (
                    <tr key={`${stop.index}-${stop.selector}`}>
                      <td>#{stop.index}</td>
                      <td>
                        <strong>{stop.label || "(tanpa label)"}</strong>{" "}
                        <code>{stop.tag}</code>
                      </td>
                      <td>
                        {stop.hasVisibleFocus
                          ? "Terlihat"
                          : "Tidak terlihat"}
                      </td>
                      <td>
                        {stop.obscured
                          ? "Tertutup"
                          : "Aman"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Mode 3: Slider Sebelum & Sesudah */}
      <div
        role="tabpanel"
        aria-labelledby="inspector-tab-compare"
        hidden={activeMode !== "compare"}
      >
        <div className={styles.panelBox}>
          {hasBefore && hasAfter ? (
            <div className={styles.compareWrap}>
              <div className={styles.compareControls}>
                <label htmlFor="compare-slider" className={styles.compareLabel}>
                  Sebelum ({sliderPos}%) / Sesudah ({100 - sliderPos}%)
                </label>
                <input
                  id="compare-slider"
                  type="range"
                  min={0}
                  max={100}
                  value={sliderPos}
                  aria-valuetext={`Sebelum ${sliderPos} persen, Sesudah ${100 - sliderPos} persen`}
                  style={{ "--slider-progress": `${sliderPos}%` } as CSSProperties}
                  onChange={(e) => setSliderPos(Number(e.target.value))}
                  className={styles.rangeInput}
                />
                <div className={styles.comparePresets} role="group" aria-label="Posisi cepat slider">
                  <button
                    type="button"
                    className={`${styles.presetBtn} ${sliderPos === 0 ? styles.presetBtnActive : ""}`}
                    onClick={() => setSliderPos(0)}
                  >
                    Sesudah
                  </button>
                  <button
                    type="button"
                    className={`${styles.presetBtn} ${sliderPos === 50 ? styles.presetBtnActive : ""}`}
                    onClick={() => setSliderPos(50)}
                  >
                    50/50
                  </button>
                  <button
                    type="button"
                    className={`${styles.presetBtn} ${sliderPos === 100 ? styles.presetBtnActive : ""}`}
                    onClick={() => setSliderPos(100)}
                  >
                    Sebelum
                  </button>
                </div>
              </div>

              <div
                className={styles.compareViewport}
                tabIndex={0}
                role="region"
                aria-label="Perbandingan visual sebelum dan sesudah perbaikan"
              >
                <div
                  ref={compareStageRef}
                  className={`${styles.compareStage} ${isDraggingCompare ? styles.compareStageDragging : ""}`}
                  style={{ aspectRatio: `${stageWidth} / ${compareStageHeight}` }}
                  onPointerDown={handleComparePointerDown}
                  onPointerMove={handleComparePointerMove}
                  onPointerUp={handleComparePointerEnd}
                  onPointerCancel={handleComparePointerEnd}
                >
                  <img
                    ref={afterImgRef}
                    src={afterUrl!}
                    alt="Tampilan halaman setelah perbaikan aksesibilitas"
                    className={styles.compareImgBase}
                    draggable={false}
                    onLoad={(e) =>
                      syncImageDims(e.currentTarget, afterUrl, setAfterDims)
                    }
                    onError={() => setAfterBroken(true)}
                  />
                  <div
                    className={styles.compareOverlay}
                    style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
                  >
                    <img
                      src={beforeUrl!}
                      alt="Tampilan halaman sebelum perbaikan aksesibilitas"
                      className={styles.compareImgTop}
                      draggable={false}
                      onLoad={(e) =>
                        syncImageDims(e.currentTarget, beforeUrl, setBeforeDims)
                      }
                      onError={() => setBeforeBroken(true)}
                    />
                  </div>
                  <div className={styles.compareStickyChrome} aria-hidden="true">
                    <span className={styles.compareTagBefore}>Sebelum</span>
                    <span className={styles.compareTagAfter}>Sesudah</span>
                  </div>
                  <div
                    className={styles.compareDivider}
                    style={{ left: `${sliderPos}%` }}
                    aria-hidden="true"
                  >
                    <span className={styles.compareHandle}>
                      <MoveHorizontal size={16} strokeWidth={2.2} />
                    </span>
                  </div>
                </div>
              </div>
              <p className={styles.compareHint}>
                Geser langsung di atas gambar atau gunakan slider di atas sambil menggulir halaman di dalam bingkai.
              </p>
            </div>
          ) : (
            <div className={styles.emptyNotice}>
              <p>
                Gambar sebelum atau sesudah perbaikan belum tersedia.
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
