<?php

declare(strict_types=1);

namespace App\Http\Controllers;

use App\Http\Middleware\AksaraResponseHeadersMiddleware;
use App\Services\AksaraConfig;
use App\Services\GceAccessTokenProvider;
use GuzzleHttp\Client;
use App\Services\JobStore;
use Illuminate\Http\JsonResponse;
use Throwable;

class HealthController
{
    private const GCS_CACHE_TTL_SECONDS = 5.0;

    public function __construct(
        private readonly AksaraConfig $config
    ) {}

    public function show(): JsonResponse
    {
        $database = false;
        $artifacts = false;
        try {
            // Resolve here so connection failures become readiness failures, not HTTP 500.
            $pdo = app(JobStore::class)->getPdo();
            $database = $pdo !== null && $pdo->query('SELECT lease_token, lease_expires_at FROM audit_jobs WHERE 1 = 0') !== false;
        } catch (Throwable) {
            // Never expose connection details or credentials.
        }

        if ($this->config->artifactStore === 'local') {
            try {
                $dir = $this->config->artifactsDir;
                $artifacts = is_dir($dir) && is_readable($dir) && is_writable($dir);
            } catch (Throwable) {
                // Fail closed.
            }
        } elseif ($this->config->artifactStore === 'gcs' && $this->config->gcsBucket !== '') {
            $artifacts = $this->checkGcsPermissions();
        }

        $ok = $database && $artifacts;
        return response()->json([
            'ok' => $ok,
            // ponytail: no worker heartbeat registry; do not infer liveness from API health.
            'worker' => 'unknown',
            'concurrency' => $this->config->concurrency,
            'dependencies' => ['database' => $database, 'artifacts' => $artifacts],
            'node' => AksaraResponseHeadersMiddleware::nodeIdentity(),
        ], $ok ? 200 : 503);
    }

    private function checkGcsPermissions(): bool
    {
        $appEnv = getenv('APP_ENV') ?: ($_ENV['APP_ENV'] ?? $_SERVER['APP_ENV'] ?? '');
        $useCache = $appEnv === 'production';
        $cacheFile = null;

        if ($useCache) {
            $cacheKey = hash('sha256', $this->config->gcsBucket . '|' . $this->config->googleCloudProject);
            $cacheFile = sys_get_temp_dir() . DIRECTORY_SEPARATOR . 'aksara-gcs-health-' . $cacheKey . '.json';
            if (is_file($cacheFile)) {
                $raw = @file_get_contents($cacheFile);
                $cached = is_string($raw) ? json_decode($raw, true) : null;
                if (
                    is_array($cached)
                    && isset($cached['ok'], $cached['expiresAt'])
                    && is_bool($cached['ok'])
                    && microtime(true) < (float) $cached['expiresAt']
                ) {
                    return $cached['ok'];
                }
            }
        }

        $artifacts = false;
        try {
            $token = (app(GceAccessTokenProvider::class))();
            $response = app(Client::class)->request('GET',
                'https://storage.googleapis.com/storage/v1/b/' . rawurlencode($this->config->gcsBucket) . '/iam/testPermissions', [
                    'headers' => ['Authorization' => 'Bearer ' . $token],
                    'query' => 'permissions=storage.objects.create&permissions=storage.objects.get',
                    'timeout' => 3,
                ]);
            $permissions = json_decode((string) $response->getBody(), true)['permissions'] ?? [];
            $artifacts = count(array_intersect(['storage.objects.create', 'storage.objects.get'], $permissions)) === 2;
        } catch (Throwable) {
            // Missing capability or unavailable storage must fail closed.
        }

        if ($useCache && $cacheFile !== null) {
            @file_put_contents($cacheFile, json_encode([
                'ok' => $artifacts,
                'expiresAt' => microtime(true) + self::GCS_CACHE_TTL_SECONDS,
            ]), LOCK_EX);
        }

        return $artifacts;
    }
}
