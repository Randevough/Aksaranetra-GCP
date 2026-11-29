<?php

declare(strict_types=1);

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class AksaraResponseHeadersMiddleware
{
    /**
     * @return array{instance: string, zone: string}
     */
    public static function nodeIdentity(): array
    {
        $rawInstance = getenv('AKSARA_INSTANCE_NAME');
        if ($rawInstance === false || $rawInstance === '') {
            $rawInstance = $_ENV['AKSARA_INSTANCE_NAME'] ?? $_SERVER['AKSARA_INSTANCE_NAME'] ?? '';
        }
        $instance = trim(str_replace(["\r", "\n"], '', (string) $rawInstance));
        if ($instance === '') {
            $host = gethostname();
            $instance = ($host !== false && $host !== '') ? $host : 'local';
        }

        $rawZone = getenv('AKSARA_INSTANCE_ZONE');
        if ($rawZone === false || $rawZone === '') {
            $rawZone = $_ENV['AKSARA_INSTANCE_ZONE'] ?? $_SERVER['AKSARA_INSTANCE_ZONE'] ?? '';
        }
        $zone = trim(str_replace(["\r", "\n"], '', (string) $rawZone));
        if ($zone === '') {
            $zone = 'local';
        }

        return [
            'instance' => $instance,
            'zone' => $zone,
        ];
    }

    public function handle(Request $request, Closure $next): Response
    {
        $response = $next($request);

        if ($response->getStatusCode() === 204) {
            return $response;
        }

        $response->headers->set('x-content-type-options', 'nosniff');

        $node = self::nodeIdentity();
        $response->headers->set('X-Aksara-Instance', $node['instance']);
        $response->headers->set('X-Aksara-Zone', $node['zone']);

        $contentType = (string) $response->headers->get('content-type', '');
        if (str_starts_with(strtolower($contentType), 'application/json')) {
            $response->headers->set('content-type', 'application/json; charset=utf-8');
        }

        $cacheControl = (string) $response->headers->get('cache-control', '');
        if ($cacheControl === '' || str_contains($cacheControl, 'no-cache') || str_contains($cacheControl, 'no-store')) {
            $response->headers->set('Cache-Control', 'no-store');
        }

        return $response;
    }
}
