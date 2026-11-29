<?php

declare(strict_types=1);

namespace App\Models;

use JsonSerializable;

class AuditJob implements JsonSerializable
{
    public function __construct(
        public readonly string $id,
        public readonly string $tokenHash,
        public readonly string $shareTokenHash,
        public readonly string $ipHash,
        public readonly string $targetUrl,
        public readonly string $status,
        public readonly string $stage,
        public readonly int $progress,
        public readonly int $attempts,
        public readonly bool $cancelRequested,
        public readonly ?array $result,
        public readonly ?string $errorCode,
        public readonly ?string $errorMessage,
        public readonly int $createdAt,
        public readonly int $updatedAt,
        public readonly ?int $startedAt,
        public readonly ?int $finishedAt,
        public readonly int $expiresAt,
        public readonly string $artifactDir,
        public readonly ?string $leaseToken = null,
        public readonly ?array $telemetry = null,
        public readonly ?string $targetHost = null,
        public readonly string $mode = 'single',
        public readonly int $maxPages = 1,
        public readonly ?int $leaseExpiresAt = null,
    ) {}

    public static function fromRow(object|array|null $row): ?self
    {
        if (!$row) {
            return null;
        }

        if (is_object($row)) {
            $row = (array) $row;
        }

        $options = !empty($row['audit_options_json']) ? json_decode((string) $row['audit_options_json'], true) : null;
        $mode = is_array($options) && ($options['mode'] ?? null) === 'multi' ? 'multi' : 'single';
        $maxPages = $mode === 'multi'
            ? (isset($options['maxPages']) && is_numeric($options['maxPages']) ? max(1, min(5, (int) $options['maxPages'])) : 3)
            : 1;
        $targetHost = isset($row['target_host']) && $row['target_host'] !== '' ? (string) $row['target_host'] : null;

        return new self(
            id: (string) $row['id'],
            tokenHash: (string) $row['token_hash'],
            shareTokenHash: (string) $row['share_token_hash'],
            ipHash: (string) $row['ip_hash'],
            targetUrl: (string) $row['target_url'],
            status: (string) $row['status'],
            stage: (string) $row['stage'],
            progress: (int) $row['progress'],
            attempts: (int) $row['attempts'],
            cancelRequested: (int) $row['cancel_requested'] === 1,
            result: !empty($row['result_json']) ? json_decode((string) $row['result_json'], true) : null,
            errorCode: $row['error_code'] ?? null,
            errorMessage: $row['error_message'] ?? null,
            createdAt: (int) $row['created_at'],
            updatedAt: (int) $row['updated_at'],
            startedAt: isset($row['started_at']) && $row['started_at'] !== null ? (int) $row['started_at'] : null,
            finishedAt: isset($row['finished_at']) && $row['finished_at'] !== null ? (int) $row['finished_at'] : null,
            expiresAt: (int) $row['expires_at'],
            artifactDir: (string) $row['artifact_dir'],
            leaseToken: $row['lease_token'] ?? null,
            telemetry: !empty($row['telemetry_json']) ? json_decode((string) $row['telemetry_json'], true) : null,
            targetHost: $targetHost,
            mode: $mode,
            maxPages: $maxPages,
            leaseExpiresAt: isset($row['lease_expires_at']) && $row['lease_expires_at'] !== null ? (int) $row['lease_expires_at'] : null,
        );
    }

    public function toArray(): array
    {
        return [
            'id' => $this->id,
            'tokenHash' => $this->tokenHash,
            'shareTokenHash' => $this->shareTokenHash,
            'ipHash' => $this->ipHash,
            'targetUrl' => $this->targetUrl,
            'targetHost' => $this->targetHost,
            'mode' => $this->mode,
            'maxPages' => $this->maxPages,
            'status' => $this->status,
            'stage' => $this->stage,
            'progress' => $this->progress,
            'attempts' => $this->attempts,
            'cancelRequested' => $this->cancelRequested,
            'result' => $this->result,
            'telemetry' => $this->telemetry,
            'errorCode' => $this->errorCode,
            'errorMessage' => $this->errorMessage,
            'createdAt' => $this->createdAt,
            'updatedAt' => $this->updatedAt,
            'startedAt' => $this->startedAt,
            'finishedAt' => $this->finishedAt,
            'expiresAt' => $this->expiresAt,
            'artifactDir' => $this->artifactDir,
        ];
    }

    public static function formatIsoMilliseconds(?int $ms): ?string
    {
        if ($ms === null) {
            return null;
        }

        $seconds = (int) floor($ms / 1000);
        $remainder = $ms % 1000;
        if ($remainder < 0) {
            $remainder += 1000;
        }

        return gmdate('Y-m-d\TH:i:s', $seconds) . sprintf('.%03dZ', $remainder);
    }

    public function toPublic(?int $queuePosition = null, ?string $previewUrl = null): array
    {
        $earlyPreviewReady = is_array($this->telemetry) && (($this->telemetry['earlyPreviewReady'] ?? false) === true);

        return [
            'jobId' => $this->id,
            'url' => $this->targetUrl,
            'mode' => $this->mode,
            'maxPages' => $this->maxPages,
            'status' => $this->status,
            'stage' => $this->stage,
            'progress' => $this->progress,
            'queuePosition' => $queuePosition,
            'attempts' => $this->attempts,
            'canCancel' => $this->status === 'queued' || $this->status === 'running',
            'createdAt' => self::formatIsoMilliseconds($this->createdAt),
            'startedAt' => self::formatIsoMilliseconds($this->startedAt),
            'finishedAt' => self::formatIsoMilliseconds($this->finishedAt),
            'expiresAt' => self::formatIsoMilliseconds($this->expiresAt),
            'leaseExpiresAt' => self::formatIsoMilliseconds($this->leaseExpiresAt),
            'telemetry' => $this->telemetry,
            'previewUrl' => $earlyPreviewReady ? $previewUrl : null,
            'error' => $this->errorCode ? [
                'code' => $this->errorCode,
                'message' => $this->errorMessage,
            ] : null,
        ];
    }


    public function jsonSerialize(): array
    {
        return $this->toArray();
    }
}
