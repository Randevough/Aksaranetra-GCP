<?php

declare(strict_types=1);

namespace App\Services;

use App\Exceptions\AuditCancelledException;
use App\Exceptions\AuditFailedException;
use App\Exceptions\AuditTimeoutException;
use App\Models\AuditJob;
use Symfony\Component\Process\Exception\ProcessTimedOutException;
use Throwable;

class AuditWorker implements AuditWorkerInterface
{
    public const TRANSIENT_CODES = [
        'dns-lookup-failed',
        'robots-fetch-failed',
        'browser-failed',
        'audit-failed',
    ];

    private bool $stopped = false;
    private ?string $activeJobId = null;
    private bool $activeJobCancelled = false;

    public function __construct(
        private readonly JobStore $store,
        private readonly AuditorInterface $auditor,
        private int $timeoutMs = 180_000,
        private readonly int $concurrency = 1,
        private readonly ?\App\Services\GcsArtifacts $gcs = null
    ) {}

    public function setTimeoutMs(int $timeoutMs): void
    {
        $this->timeoutMs = max(1000, $timeoutMs);
    }

    public function kick(): void
    {
        // For long-running worker loops or external triggers
    }

    public function stop(): void
    {
        $this->stopped = true;
        $this->activeJobCancelled = true;
    }

    public function isStopped(): bool
    {
        return $this->stopped;
    }

    public function cancel(string $id): ?AuditJob
    {
        $job = $this->store->requestCancel($id);
        if ($this->activeJobId === $id) {
            $this->activeJobCancelled = true;
        }

        return $job;
    }

    public function recover(): int
    {
        return $this->store->recoverInterrupted();
    }

    public function processNext(): bool
    {
        if ($this->stopped) {
            return false;
        }

        $job = $this->store->claimNext();
        if ($job === null) {
            return false;
        }

        $this->run($job);

        return true;
    }

    public function drain(): int
    {
        $count = 0;
        while (!$this->stopped && $this->processNext()) {
            $count++;
        }

        return $count;
    }

    public function run(AuditJob $job): void
    {
        $this->activeJobId = $job->id;
        $this->activeJobCancelled = false;
        $effectiveTimeoutMs = $job->mode === 'multi'
            ? max($this->timeoutMs, 240_000)
            : $this->timeoutMs;
        $startTime = microtime(true);
        $timedOut = false;
        $leaseLost = false;
        $lastHeartbeat = 0.0;
        $ownsLease = function () use ($job, &$leaseLost): bool {
            if ($job->leaseToken === null) {
                return true;
            }
            if (!$this->store->heartbeat($job->id, $job->leaseToken)) {
                $leaseLost = true;
            }
            return !$leaseLost;
        };

        $shouldCancel = function () use ($job, $startTime, $effectiveTimeoutMs, &$timedOut, &$lastHeartbeat, $ownsLease): bool {
            if (microtime(true) - $lastHeartbeat >= 10) {
                $lastHeartbeat = microtime(true);
                if (!$ownsLease()) {
                    return true;
                }
            }
            if ($this->stopped) {
                return true;
            }
            if ($this->activeJobCancelled) {
                return true;
            }
            $elapsedMs = (microtime(true) - $startTime) * 1000;
            if ($elapsedMs >= $effectiveTimeoutMs) {
                $timedOut = true;

                return true;
            }
            $current = $this->store->getJob($job->id);
            if ($current !== null && $current->cancelRequested) {
                $this->activeJobCancelled = true;

                return true;
            }

            return false;
        };

        $earlyPreviewUploaded = false;
        $onProgress = function (array $update) use ($job, &$earlyPreviewUploaded, $ownsLease): void {
            if (
                !$earlyPreviewUploaded
                && ($update['telemetry']['earlyPreviewReady'] ?? false) === true
                && $this->gcs !== null
            ) {
                $beforePath = $job->artifactDir . DIRECTORY_SEPARATOR . 'before.png';
                if (is_file($beforePath)) {
                    try {
                        $attemptKey = 'attempt-' . $job->attempts . '-' . ($job->leaseToken ?? '1');
                        $this->gcs->uploadEarlyPreview($job->id, $attemptKey, $beforePath, $ownsLease);
                        $earlyPreviewUploaded = true;
                    } catch (Throwable) {
                        // Best-effort upload; job completion publish still uploads artifacts
                    }
                }
            }
            $this->store->updateProgress($job->id, $update, $job->leaseToken);
        };

        try {
            $result = $this->auditor->audit($job, $onProgress, $shouldCancel);

            if ($leaseLost || !$ownsLease()) {
                return;
            }
            $current = $this->store->getJob($job->id);
            if ($this->stopped && $current?->status === 'running') {
                return;
            }

            if ($timedOut) {
                $this->store->fail($job->id, [
                    'code' => 'audit-timeout',
                    'message' => 'Audit melewati batas ' . (int) round($effectiveTimeoutMs / 1000) . ' detik.',
                ], $job->leaseToken);
                $this->deleteArtifactDir($job->artifactDir);
            } elseif ($this->activeJobCancelled || ($current !== null && $current->cancelRequested)) {
                $this->store->cancelRunning($job->id, $job->leaseToken);
                $this->deleteArtifactDir($job->artifactDir);
            } else {
                $publishedToGcs = false;
                if ($this->gcs !== null && is_dir($job->artifactDir)) {
                    $attemptKey = 'attempt-' . $job->attempts . '-' . ($job->leaseToken ?? '1');
                    try {
                        $manifest = $this->gcs->publish($job->id, $attemptKey, $job->artifactDir, $ownsLease);
                    } catch (Throwable $gcsError) {
                        if ($leaseLost || !$ownsLease()) {
                            return;
                        }
                        error_log(sprintf(
                            '[AuditWorker] job=%s gcs-publish-failed %s: %s',
                            $job->id,
                            $gcsError::class,
                            $gcsError->getMessage()
                        ));
                        throw new AuditFailedException(
                            'gcs-publish-failed',
                            'Mengunggah artefak hasil audit',
                            'Gagal mengunggah artefak hasil audit: ' . ($gcsError->getMessage() ?: $gcsError::class),
                            $gcsError
                        );
                    }
                    $result['manifest'] = $manifest;
                    $publishedToGcs = true;
                }
                $this->store->complete($job->id, $result, $job->leaseToken);
                if ($publishedToGcs) {
                    $this->deleteArtifactDir($job->artifactDir);
                }
            }
        } catch (Throwable $error) {
            if ($leaseLost || !$ownsLease()) {
                return;
            }
            $current = $this->store->getJob($job->id);
            if ($this->stopped && $current?->status === 'running') {
                return;
            }

            if ($timedOut || ($error instanceof AuditTimeoutException) || ($error instanceof ProcessTimedOutException)) {
                $this->store->fail($job->id, [
                    'code' => 'audit-timeout',
                    'message' => 'Audit melewati batas ' . (int) round($effectiveTimeoutMs / 1000) . ' detik.',
                ], $job->leaseToken);
                $this->deleteArtifactDir($job->artifactDir);
            } elseif ($this->activeJobCancelled || ($current !== null && $current->cancelRequested) || ($error instanceof AuditCancelledException)) {
                $this->store->cancelRunning($job->id, $job->leaseToken);
                $this->deleteArtifactDir($job->artifactDir);
            } else {
                if ($error instanceof AuditFailedException) {
                    $code = $error->errorCode;
                } else {
                    error_log(sprintf(
                        '[AuditWorker] job=%s unexpected %s: %s',
                        $job->id,
                        $error::class,
                        $error->getMessage()
                    ));
                    $rawCode = $error->getCode();
                    $code = (is_string($rawCode) && $rawCode !== '') ? $rawCode : 'internal-error';
                }
                $message = $error->getMessage() ?: 'Audit gagal.';

                if (in_array($code, self::TRANSIENT_CODES, true) && ($current !== null && $current->attempts < 2)) {
                    $this->store->retry($job->id, ['code' => $code, 'message' => $message], $job->leaseToken);
                } else {
                    $this->store->fail($job->id, ['code' => $code, 'message' => $message], $job->leaseToken);
                    $this->deleteArtifactDir($job->artifactDir);
                }
            }
        } finally {
            $this->activeJobId = null;
            $this->activeJobCancelled = false;
        }
    }

    private function deleteArtifactDir(string $dir): void
    {
        if (!is_dir($dir)) {
            return;
        }

        $items = scandir($dir);
        if ($items === false) {
            return;
        }

        foreach ($items as $item) {
            if ($item === '.' || $item === '..') {
                continue;
            }
            $path = $dir . DIRECTORY_SEPARATOR . $item;
            if (is_dir($path)) {
                $this->deleteArtifactDir($path);
            } else {
                @unlink($path);
            }
        }

        @rmdir($dir);
    }
}
