#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { checkUrl } from "../../engine/src/fetcher/url-policy.mjs";

const [, , command, ...args] = process.argv;

function writeJsonAndExit(payload, code = 0) {
  return new Promise((resolve) => {
    process.stdout.write(JSON.stringify(payload) + "\n", () => {
      process.exit(code);
      resolve();
    });
  });
}

async function main() {
  if (command === "check-url") {
    const url = args[0] ?? "";
    const verdict = checkUrl(url);
    return await writeJsonAndExit(verdict, 0);
  }

  if (command === "audit") {
    const controller = new AbortController();
    const handleAbort = () => controller.abort();
    process.on("SIGTERM", handleAbort);
    process.on("SIGINT", handleAbort);

    let rawInput = "";
    try {
      for await (const chunk of process.stdin) {
        rawInput += chunk;
      }
    } catch (err) {
      process.stderr.write(`Failed to read stdin: ${err.message}\n`);
      process.exit(1);
      return;
    }

    let params;
    try {
      params = JSON.parse(rawInput);
    } catch (err) {
      return await writeJsonAndExit({
        type: "error",
        code: "invalid-input",
        stage: 1,
        message: "Invalid JSON input on stdin: " + err.message,
      }, 1);
    }

    const { id, url, artifactDir, mode, maxPages } = params;
    const normalizedMode = mode === "multi" ? "multi" : "single";
    const parsedMaxPages = Number(maxPages);
    const normalizedMaxPages = normalizedMode === "multi"
      ? Math.max(1, Math.min(5, Number.isFinite(parsedMaxPages) ? Math.trunc(parsedMaxPages) : 3))
      : 1;
    const { auditUrl } = await import("../../engine/src/api/index.mjs");

    const onProgress = async (update) => {
      const { earlyBeforeScreenshot, ...rest } = update ?? {};
      if (
        earlyBeforeScreenshot &&
        (Buffer.isBuffer(earlyBeforeScreenshot) || ArrayBuffer.isView(earlyBeforeScreenshot)) &&
        earlyBeforeScreenshot.byteLength > 0 &&
        artifactDir
      ) {
        try {
          fs.mkdirSync(artifactDir, { recursive: true });
          fs.writeFileSync(path.join(artifactDir, "before.png"), earlyBeforeScreenshot);
          if (rest.telemetry && typeof rest.telemetry === "object") {
            rest.telemetry = { ...rest.telemetry, earlyPreviewReady: true };
          }
        } catch {
          // Best-effort early preview write; never fail progress emission
        }
      }

      const payload = {
        type: "progress",
        progress: rest.progress,
        stage: rest.stage,
      };
      if (rest.telemetry !== undefined) {
        payload.telemetry = rest.telemetry;
      }
      process.stdout.write(JSON.stringify(payload) + "\n");
    };

    try {
      const outcome = await auditUrl({
        url,
        id,
        origin: "manual",
        outputDir: artifactDir,
        mode: normalizedMode,
        maxPages: normalizedMaxPages,
        signal: controller.signal,
        onProgress,
      });

      if (!outcome.ok) {
        return await writeJsonAndExit({
          type: "error",
          code: outcome.code,
          stage: outcome.stage,
          message: outcome.message,
        }, 0);
      }

      return await writeJsonAndExit({
        type: "result",
        snapshot: outcome.snapshot,
        files: outcome.files,
      }, 0);
    } catch (error) {
      if (controller.signal.aborted) {
        process.exit(0);
        return;
      }
      return await writeJsonAndExit({
        type: "error",
        code: error.code || "audit-failed",
        stage: error.stage || 7,
        message: error.message || String(error),
      }, 0);
    }
  }

  if (command === "render-pdf") {
    const [htmlPath, outPath] = args;
    if (!htmlPath || !outPath) {
      process.stderr.write("Usage: audit-cli.mjs render-pdf <htmlPath> <outPath>\n");
      process.exit(1);
      return;
    }

    const controller = new AbortController();
    const handleAbort = () => controller.abort();
    process.on("SIGTERM", handleAbort);
    process.on("SIGINT", handleAbort);

    const { renderPdf } = await import("../../engine/src/runner/index.mjs");

    try {
      const html = fs.readFileSync(htmlPath, "utf8");
      await renderPdf({ html, outputPath: outPath, signal: controller.signal });
      return await writeJsonAndExit({ ok: true, path: outPath }, 0);
    } catch (error) {
      if (controller.signal.aborted) {
        process.exit(0);
        return;
      }
      process.stderr.write((error?.message || String(error)) + "\n");
      return await writeJsonAndExit({ ok: false, message: error?.message || String(error) }, 1);
    }
  }

  process.stderr.write(`Unknown command: ${command}\n`);
  process.exit(1);
}

await main();
