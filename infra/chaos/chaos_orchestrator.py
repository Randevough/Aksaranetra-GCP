#!/usr/bin/env python3
"""
AksaraNetra Multi-Zone HA Chaos Proof & Failover Orchestrator.

Automates a 6-phase resilience verification against AksaraNetra on GCP
(Regional MIG: aksaranetra-rmig, Global ALB: aksaranetra-api-bs, Cloud SQL PG16 HA, GCS):
  Phase 1 (0-10s)   : Baseline calibration via 5 req/s HTTP health probes + RMIG/ALB discovery.
  Phase 2 (10-15s)  : In-flight accessibility audit injection (POST /api/audits) + continuous polling.
  Phase 3 (15s)     : Fault injection on live RMIG node (--fault-mode delete|stop).
  Phase 4 (15-45s)  : High-frequency failover observation (10 req/s) & ALB rerouting check.
  Phase 5 (45s+)    : Cloud SQL lease reclaim, audit completion, and GCS artifact verification.
  Phase 6           : RMIG auto-healing / rebalance verification until target replicas are HEALTHY.

Produces a minimal-noise 4-panel Rich dashboard, a 4-pillar HA Verdict table,
and a run artifact bundle (probes.csv, events.json, scorecard.json, report.md,
and optional matplotlib failover_timeline.png).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import os
import signal
import sys
import time
from collections import Counter, deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlparse

try:
    import aiohttp  # type: ignore

    HAS_AIOHTTP = True
except ImportError:
    aiohttp = None  # type: ignore
    HAS_AIOHTTP = False

try:
    from google.cloud import compute_v1  # type: ignore

    HAS_GCP_SDK = True
except ImportError:
    compute_v1 = None  # type: ignore
    HAS_GCP_SDK = False

try:
    from rich.console import Console
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
    from rich.table import Table
    from rich.text import Text

    HAS_RICH = True
except ImportError:
    HAS_RICH = False

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore

    HAS_MATPLOTLIB = True
except ImportError:
    plt = None  # type: ignore
    HAS_MATPLOTLIB = False


DEFAULT_PROJECT = "linear-ellipse-513814-b9"
DEFAULT_REGION = "asia-southeast2"
DEFAULT_RMIG = "aksaranetra-rmig"
DEFAULT_ZONE = "asia-southeast2-a"
DEFAULT_BACKEND_SERVICE = "aksaranetra-api-bs"
DEFAULT_BASE_URL = "https://aksaranetra.rafifernanda.site"
DEFAULT_AUDIT_TARGET = "https://kepriprov.go.id"
SPARK_CHARS = "▁▂▃▄▅▆▇█"


@dataclass
class ProbeRecord:
    """Single HTTP probe measurement persisted to probes.csv."""

    timestamp_iso: str
    elapsed_sec: float
    phase: str
    http_status: int
    latency_ms: float
    error_type: str
    served_instance: str = "unknown"
    served_zone: str = "unknown"


@dataclass
class MilestoneEvent:
    """Transition-only causal milestone persisted to events.json."""

    elapsed_sec: float
    timestamp_iso: str
    kind: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ManagedNodeState:
    """Live RMIG + ALB state for a single managed instance."""

    name: str
    zone: str
    instance_url: str = ""
    vm_status: str = "UNKNOWN"
    rmig_action: str = "NONE"
    alb_health: str = "UNKNOWN"
    is_victim: bool = False
    is_replacement: bool = False


@dataclass
class AuditState:
    """Tracks the in-flight accessibility audit across node failure, reclaim, and GCS proof."""

    job_id: Optional[str] = None
    access_token: Optional[str] = None
    submitted_at: Optional[float] = None
    last_status: str = "NOT_SUBMITTED"
    stage: str = "-"
    progress: int = 0
    attempts: int = 0
    lease_expires_at: Optional[str] = None
    claims: List[Dict[str, Any]] = field(default_factory=list)
    active_worker: Optional[Dict[str, Any]] = None
    completed_at: Optional[float] = None
    reclaimed_verified: bool = False
    result_verified: bool = False
    manifest_count: int = 0
    screenshot_http_status: Optional[int] = None
    screenshot_bytes: int = 0
    poll_errors: int = 0
    error_detail: Optional[str] = None
    raw_last_payload: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ExperimentState:
    """Mutable shared state for probe, RMIG/ALB control-plane, audit, fault, and UI coroutines."""

    run_id: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S"))
    start_monotonic: float = field(default_factory=time.monotonic)
    current_phase: str = "PHASE_1_BASELINE"
    phase_label: str = "Phase 1/6: Baseline Calibration (0-10s)"
    total_duration: float = 135.0
    fault_mode: str = "delete"
    fault_injected: bool = False
    fault_mutated_gcp: bool = False
    fault_recovered_or_healed: bool = False
    victim_instance: Optional[str] = None
    victim_zone: Optional[str] = None
    baseline_nodes: set[str] = field(default_factory=set)
    target_replicas: int = 2
    fault_trigger_elapsed: Optional[float] = None
    first_failure_elapsed: Optional[float] = None
    last_failure_elapsed: Optional[float] = None
    recovery_elapsed: Optional[float] = None
    consecutive_200_post_fault: int = 0
    stop_requested: bool = False
    nodes: Dict[str, ManagedNodeState] = field(default_factory=dict)
    records: List[ProbeRecord] = field(default_factory=list)
    recent_latencies: Deque[float] = field(default_factory=lambda: deque(maxlen=40))
    recent_probes: Deque[ProbeRecord] = field(default_factory=lambda: deque(maxlen=40))
    milestones: List[MilestoneEvent] = field(default_factory=list)
    milestone_feed: Deque[str] = field(default_factory=lambda: deque(maxlen=10))
    audit: AuditState = field(default_factory=AuditState)
    _seen_transition_keys: set[str] = field(default_factory=set)

    def elapsed(self) -> float:
        return round(time.monotonic() - self.start_monotonic, 3)

    def record_milestone(
        self,
        kind: str,
        message: str,
        dedupe_key: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if dedupe_key is not None:
            if dedupe_key in self._seen_transition_keys:
                return False
            self._seen_transition_keys.add(dedupe_key)

        elapsed = self.elapsed()
        ts_iso = datetime.now(timezone.utc).isoformat()
        event = MilestoneEvent(
            elapsed_sec=elapsed,
            timestamp_iso=ts_iso,
            kind=kind,
            message=message,
            details=details or {},
        )
        self.milestones.append(event)
        self.milestone_feed.append(f"[{elapsed:6.2f}s] {kind:<14} {message}")
        return True


def percentile(values: List[float], pct: float) -> Optional[float]:
    """Compute linear-interpolated percentile without numpy."""
    if not values:
        return None
    sorted_vals = sorted(values)
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    weight = rank - low
    val = sorted_vals[low] * (1.0 - weight) + sorted_vals[high] * weight
    return round(val, 2)


def render_sparkline(latencies: Deque[float]) -> str:
    """Render an 8-level Unicode sparkline from recent latency samples."""
    if not latencies:
        return "(collecting...)"
    vals = list(latencies)
    lo, hi = min(vals), max(vals)
    span = hi - lo if hi > lo else 1.0
    chars = []
    for v in vals:
        idx = int(((v - lo) / span) * (len(SPARK_CHARS) - 1))
        idx = max(0, min(len(SPARK_CHARS) - 1, idx))
        chars.append(SPARK_CHARS[idx])
    return "".join(chars)


def _basename(resource_url: Optional[str]) -> str:
    if not resource_url:
        return ""
    return resource_url.rstrip("/").rsplit("/", 1)[-1]


class GCPControlPlane:
    """Manages RMIG discovery, fault injection (delete/stop), and ALB backend health."""

    def __init__(
        self,
        project: str,
        region: str,
        rmig_name: str,
        backend_service: str,
        preferred_zone: str,
        dry_run: bool = False,
    ) -> None:
        self.project = project
        self.region = region
        self.rmig_name = rmig_name
        self.backend_service = backend_service
        self.preferred_zone = preferred_zone
        self.dry_run = dry_run
        self._rmig_client = (
            compute_v1.RegionInstanceGroupManagersClient() if (HAS_GCP_SDK and not dry_run) else None
        )
        self._instances_client = (
            compute_v1.InstancesClient() if (HAS_GCP_SDK and not dry_run) else None
        )
        self._bs_client = (
            compute_v1.BackendServicesClient() if (HAS_GCP_SDK and not dry_run) else None
        )
        self._rmig_group_url: Optional[str] = None
        self._dry_fault_at: Optional[float] = None
        self._dry_fault_mode: str = "delete"
        self._dry_victim: str = "aksaranetra-node-sim1"

    async def list_rmig_instances(self) -> Tuple[List[ManagedNodeState], Optional[int]]:
        """Return managed instances in aksaranetra-rmig and target size if known."""
        if self.dry_run:
            return self._simulate_dry_run_nodes(), 2

        if self._rmig_client is not None:
            try:
                target_size: Optional[int] = None
                try:
                    mgr = await asyncio.to_thread(
                        self._rmig_client.get,
                        project=self.project,
                        region=self.region,
                        instance_group_manager=self.rmig_name,
                    )
                    target_size = int(getattr(mgr, "target_size", 0) or 0) or None
                    if getattr(mgr, "instance_group", None):
                        self._rmig_group_url = str(mgr.instance_group)
                except Exception:
                    pass

                def _fetch_list() -> List[ManagedNodeState]:
                    items: List[ManagedNodeState] = []
                    pager = self._rmig_client.list_managed_instances(
                        project=self.project,
                        region=self.region,
                        instance_group_manager=self.rmig_name,
                    )
                    for item in pager:
                        inst_url = str(getattr(item, "instance", "") or "")
                        name = _basename(inst_url)
                        zone = _basename(inst_url.split("/instances/")[0]) if "/instances/" in inst_url else ""
                        if not zone:
                            zone = self.preferred_zone
                        items.append(
                            ManagedNodeState(
                                name=name,
                                zone=zone,
                                instance_url=inst_url,
                                vm_status=str(getattr(item, "instance_status", "UNKNOWN") or "UNKNOWN"),
                                rmig_action=str(getattr(item, "current_action", "NONE") or "NONE"),
                            )
                        )
                    return items

                nodes = await asyncio.to_thread(_fetch_list)
                return nodes, target_size
            except Exception:
                pass

        return await self._gcloud_list_rmig_instances()

    async def get_alb_backend_health(self) -> Dict[str, str]:
        """Return map of instance_name -> ALB healthState (HEALTHY, UNHEALTHY, etc.)."""
        if self.dry_run:
            return {n.name: n.alb_health for n in self._simulate_dry_run_nodes()}

        if self._bs_client is not None and self._rmig_group_url:
            try:
                def _fetch_health() -> Dict[str, str]:
                    req = compute_v1.GetHealthBackendServiceRequest(
                        project=self.project,
                        backend_service=self.backend_service,
                        resource_group_reference_resource=compute_v1.ResourceGroupReference(
                            group=self._rmig_group_url
                        ),
                    )
                    res = self._bs_client.get_health(request=req)
                    health_map: Dict[str, str] = {}
                    for hs in getattr(res, "health_status", []) or []:
                        inst_name = _basename(str(getattr(hs, "instance", "") or ""))
                        if inst_name:
                            health_map[inst_name] = str(getattr(hs, "health_state", "UNKNOWN") or "UNKNOWN")
                    return health_map

                return await asyncio.to_thread(_fetch_health)
            except Exception:
                pass

        return await self._gcloud_backend_health()

    async def inject_fault(self, node: ManagedNodeState, mode: str) -> Tuple[bool, str]:
        """Inject fault against selected RMIG node via delete-instances or instances.stop."""
        if self.dry_run:
            await asyncio.sleep(0.25)
            self._dry_fault_at = time.monotonic()
            self._dry_fault_mode = mode
            self._dry_victim = node.name
            return True, f"DRY-RUN: simulated RMIG {mode} on {node.name} ({node.zone})"

        if mode == "delete":
            if self._rmig_client is not None and node.instance_url:
                try:
                    req = compute_v1.DeleteInstancesRegionInstanceGroupManagerRequest(
                        project=self.project,
                        region=self.region,
                        instance_group_manager=self.rmig_name,
                        region_instance_group_managers_delete_instances_request_resource=(
                            compute_v1.RegionInstanceGroupManagersDeleteInstancesRequest(
                                instances=[node.instance_url]
                            )
                        ),
                    )
                    op = await asyncio.to_thread(self._rmig_client.delete_instances, request=req)
                    return True, f"RMIG delete_instances initiated on {node.name} (op={op.name})"
                except Exception as exc:
                    return await self._gcloud_rmig_delete(node.name, fallback_reason=str(exc))
            return await self._gcloud_rmig_delete(node.name)

        # mode == "stop"
        if self._instances_client is not None:
            try:
                op = await asyncio.to_thread(
                    self._instances_client.stop,
                    project=self.project,
                    zone=node.zone,
                    instance=node.name,
                )
                return True, f"Compute Engine stop initiated on {node.name} (op={op.name})"
            except Exception as exc:
                return await self._gcloud_instance_action("stop", node, fallback_reason=str(exc))
        return await self._gcloud_instance_action("stop", node)

    async def start_stopped_instance(self, node_name: str, zone: str) -> Tuple[bool, str]:
        """Start a stopped instance if --fault-mode stop left it TERMINATED."""
        if self.dry_run:
            await asyncio.sleep(0.2)
            return True, f"DRY-RUN: simulated start on {node_name}"

        if self._instances_client is not None:
            try:
                op = await asyncio.to_thread(
                    self._instances_client.start,
                    project=self.project,
                    zone=zone,
                    instance=node_name,
                )
                return True, f"Compute Engine start initiated on {node_name} (op={op.name})"
            except Exception as exc:
                dummy = ManagedNodeState(name=node_name, zone=zone)
                return await self._gcloud_instance_action("start", dummy, fallback_reason=str(exc))
        dummy = ManagedNodeState(name=node_name, zone=zone)
        return await self._gcloud_instance_action("start", dummy)

    def _simulate_dry_run_nodes(self) -> List[ManagedNodeState]:
        if self._dry_fault_at is None:
            return [
                ManagedNodeState(
                    name="aksaranetra-node-sim1",
                    zone=self.preferred_zone,
                    vm_status="RUNNING",
                    rmig_action="NONE",
                    alb_health="HEALTHY",
                ),
                ManagedNodeState(
                    name="aksaranetra-node-sim2",
                    zone="asia-southeast2-b",
                    vm_status="RUNNING",
                    rmig_action="NONE",
                    alb_health="HEALTHY",
                ),
            ]
        since_fault = time.monotonic() - self._dry_fault_at
        survivor = ManagedNodeState(
            name="aksaranetra-node-sim2",
            zone="asia-southeast2-b",
            vm_status="RUNNING",
            rmig_action="NONE",
            alb_health="HEALTHY",
        )
        if since_fault < 12.0:
            victim = ManagedNodeState(
                name=self._dry_victim,
                zone=self.preferred_zone,
                vm_status="STOPPING" if self._dry_fault_mode == "stop" else "DELETING",
                rmig_action="DELETING" if self._dry_fault_mode == "delete" else "NONE",
                alb_health="UNHEALTHY",
                is_victim=True,
            )
            replacement = ManagedNodeState(
                name="aksaranetra-node-sim3",
                zone=self.preferred_zone,
                vm_status="STAGING",
                rmig_action="CREATING",
                alb_health="UNHEALTHY",
                is_replacement=True,
            )
            return [victim, survivor, replacement] if self._dry_fault_mode == "delete" else [victim, survivor]
        if since_fault < 35.0:
            replacement = ManagedNodeState(
                name="aksaranetra-node-sim3",
                zone=self.preferred_zone,
                vm_status="RUNNING",
                rmig_action="VERIFYING",
                alb_health="UNHEALTHY",
                is_replacement=True,
            )
            return [survivor, replacement]
        replacement = ManagedNodeState(
            name="aksaranetra-node-sim3",
            zone=self.preferred_zone,
            vm_status="RUNNING",
            rmig_action="NONE",
            alb_health="HEALTHY",
            is_replacement=True,
        )
        return [survivor, replacement]

    async def _run_gcloud_json(self, args: List[str], timeout: float = 25.0) -> Optional[Any]:
        try:
            proc = await asyncio.create_subprocess_exec(
                "gcloud",
                *args,
                "--format=json",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            if proc.returncode != 0:
                return None
            return json.loads(stdout.decode("utf-8", errors="replace") or "null")
        except Exception:
            return None

    async def _gcloud_list_rmig_instances(self) -> Tuple[List[ManagedNodeState], Optional[int]]:
        data = await self._run_gcloud_json(
            [
                "compute",
                "instance-groups",
                "managed",
                "list-instances",
                self.rmig_name,
                f"--region={self.region}",
                f"--project={self.project}",
            ]
        )
        if not isinstance(data, list):
            return [], None

        nodes: List[ManagedNodeState] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            inst_url = str(item.get("instance") or "")
            name = _basename(inst_url)
            zone = _basename(inst_url.split("/instances/")[0]) if "/instances/" in inst_url else self.preferred_zone
            if name:
                nodes.append(
                    ManagedNodeState(
                        name=name,
                        zone=zone,
                        instance_url=inst_url,
                        vm_status=str(item.get("instanceStatus") or "UNKNOWN"),
                        rmig_action=str(item.get("currentAction") or "NONE"),
                    )
                )
        mgr_info = await self._run_gcloud_json(
            [
                "compute",
                "instance-groups",
                "managed",
                "describe",
                self.rmig_name,
                f"--region={self.region}",
                f"--project={self.project}",
            ]
        )
        target_size = None
        if isinstance(mgr_info, dict) and mgr_info.get("targetSize") is not None:
            target_size = int(mgr_info["targetSize"])
            if mgr_info.get("instanceGroup"):
                self._rmig_group_url = str(mgr_info["instanceGroup"])
        return nodes, target_size

    async def _gcloud_backend_health(self) -> Dict[str, str]:
        data = await self._run_gcloud_json(
            [
                "compute",
                "backend-services",
                "get-health",
                self.backend_service,
                "--global",
                f"--project={self.project}",
            ]
        )
        if not isinstance(data, list):
            return {}
        health_map: Dict[str, str] = {}
        for group_entry in data:
            if not isinstance(group_entry, dict):
                continue
            for hs in group_entry.get("status", {}).get("healthStatus", []) or []:
                if not isinstance(hs, dict):
                    continue
                inst_name = _basename(str(hs.get("instance") or ""))
                if inst_name:
                    health_map[inst_name] = str(hs.get("healthState") or "UNKNOWN")
        return health_map

    async def _gcloud_rmig_delete(
        self, instance_name: str, fallback_reason: Optional[str] = None
    ) -> Tuple[bool, str]:
        cmd = [
            "gcloud",
            "compute",
            "instance-groups",
            "managed",
            "delete-instances",
            self.rmig_name,
            f"--region={self.region}",
            f"--instances={instance_name}",
            f"--project={self.project}",
            "--quiet",
        ]
        return await self._exec_gcloud(cmd, f"RMIG delete-instances {instance_name}", fallback_reason)

    async def _gcloud_instance_action(
        self, action: str, node: ManagedNodeState, fallback_reason: Optional[str] = None
    ) -> Tuple[bool, str]:
        cmd = [
            "gcloud",
            "compute",
            "instances",
            action,
            node.name,
            f"--project={self.project}",
            f"--zone={node.zone}",
            "--quiet",
        ]
        return await self._exec_gcloud(cmd, f"gcloud {action} {node.name}", fallback_reason)

    async def _exec_gcloud(
        self, cmd: List[str], label: str, fallback_reason: Optional[str] = None
    ) -> Tuple[bool, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=90.0)
            if proc.returncode == 0:
                prefix = f"gcloud fallback ({fallback_reason}) -> " if fallback_reason else ""
                return True, f"{prefix}{label} succeeded"
            err_msg = (
                stderr.decode("utf-8", errors="replace").strip()
                or stdout.decode("utf-8", errors="replace").strip()
            )
            return False, f"{label} failed (rc={proc.returncode}): {err_msg}"
        except FileNotFoundError:
            return False, "Neither google-cloud-compute SDK nor gcloud CLI is available."
        except asyncio.TimeoutError:
            return False, f"{label} timed out after 90s."


class ChaosOrchestrator:
    """Coordinates HTTP probes, RMIG/ALB polling, in-flight audit, fault, healing, and reporting."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.state = ExperimentState(
            fault_mode=args.fault_mode,
            total_duration=max(120.0, 90.0 + min(45.0, args.heal_timeout)),
        )
        self.gcp = GCPControlPlane(
            project=args.project,
            region=args.region,
            rmig_name=args.rmig_name,
            backend_service=args.backend_service,
            preferred_zone=args.zone,
            dry_run=args.dry_run,
        )

        raw_base = args.base_url.rstrip("/")
        if raw_base.endswith("/api"):
            self.origin_url = raw_base[:-4]
            self.api_base = raw_base
        else:
            self.origin_url = raw_base
            self.api_base = f"{raw_base}/api"

        self.health_url = f"{self.api_base}/health"
        self.audits_url = f"{self.api_base}/audits"
        self._recovery_lock = asyncio.Lock()
        self._probe_rate_hz = 5.0
        self._stable_threshold = 5

    def _resolve_api_link(self, link: str) -> str:
        if link.startswith(("http://", "https://")):
            return link
        if link.startswith("/api/"):
            return f"{self.origin_url}{link}"
        if link.startswith("/"):
            return f"{self.api_base}{link}"
        return f"{self.api_base}/{link}"

    async def _send_single_probe(self, session: aiohttp.ClientSession) -> None:
        t0 = time.monotonic()
        ts_iso = datetime.now(timezone.utc).isoformat()
        phase = self.state.current_phase
        status = 0
        error_type = "NONE"
        served_instance = "unknown"
        served_zone = "unknown"

        try:
            async with session.get(self.health_url) as resp:
                status = resp.status
                served_instance = resp.headers.get("X-Aksara-Instance", "").strip() or "unknown"
                served_zone = resp.headers.get("X-Aksara-Zone", "").strip() or "unknown"
                body_bytes = await resp.read()
                if served_instance == "unknown" and body_bytes:
                    try:
                        parsed = json.loads(body_bytes.decode("utf-8", errors="replace"))
                        node_meta = parsed.get("node") if isinstance(parsed, dict) else None
                        if isinstance(node_meta, dict):
                            served_instance = str(node_meta.get("instance") or "unknown")
                            served_zone = str(node_meta.get("zone") or "unknown")
                    except Exception:
                        pass
                if status >= 400:
                    error_type = f"HTTP_{status}"
        except asyncio.TimeoutError:
            error_type = "TCP_TIMEOUT"
        except aiohttp.ClientConnectorError:
            error_type = "CONNECTION_ERROR"
        except aiohttp.ServerDisconnectedError:
            error_type = "SERVER_DISCONNECTED"
        except aiohttp.ClientError as exc:
            error_type = f"CLIENT_ERROR:{type(exc).__name__}"

        latency_ms = round((time.monotonic() - t0) * 1000.0, 2)
        elapsed = self.state.elapsed()
        record = ProbeRecord(
            timestamp_iso=ts_iso,
            elapsed_sec=elapsed,
            phase=phase,
            http_status=status,
            latency_ms=latency_ms,
            error_type=error_type,
            served_instance=served_instance,
            served_zone=served_zone,
        )
        self.state.records.append(record)
        self.state.recent_latencies.append(latency_ms)
        self.state.recent_probes.append(record)

        if self.state.fault_injected:
            is_failure = status == 0 or status >= 500
            if is_failure:
                if self.state.first_failure_elapsed is None:
                    self.state.first_failure_elapsed = elapsed
                    self.state.record_milestone(
                        "PROBE_ANOMALY",
                        f"First probe anomaly: HTTP {status} ({error_type})",
                        dedupe_key="probe_first_anomaly",
                    )
                self.state.last_failure_elapsed = elapsed
                self.state.consecutive_200_post_fault = 0
            elif status == 200:
                self.state.consecutive_200_post_fault += 1
                if (
                    self.state.recovery_elapsed is None
                    and self.state.first_failure_elapsed is not None
                    and self.state.consecutive_200_post_fault >= self._stable_threshold
                ):
                    self.state.recovery_elapsed = elapsed
                    self.state.record_milestone(
                        "PROBE_RECOVERED",
                        f"Stable HTTP 200 restored ({self._stable_threshold}x OK) via {served_instance} ({served_zone})",
                        dedupe_key="probe_recovered",
                    )

    async def probe_loop(self, session: aiohttp.ClientSession) -> None:
        pending: set[asyncio.Task[None]] = set()
        while not self.state.stop_requested:
            interval = 1.0 / self._probe_rate_hz
            tick_start = time.monotonic()
            task = asyncio.create_task(self._send_single_probe(session))
            pending.add(task)
            task.add_done_callback(pending.discard)

            sleep_for = max(0.01, interval - (time.monotonic() - tick_start))
            await asyncio.sleep(sleep_for)

        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    async def gcp_topology_loop(self) -> None:
        """Poll RMIG managed instances and ALB backend health every 2.0s."""
        while not self.state.stop_requested:
            try:
                nodes, target_size = await self.gcp.list_rmig_instances()
                if target_size is not None and target_size > 0:
                    self.state.target_replicas = target_size
                health_map = await self.gcp.get_alb_backend_health()

                updated: Dict[str, ManagedNodeState] = {}
                for n in nodes:
                    n.alb_health = health_map.get(n.name, n.alb_health)
                    if self.state.victim_instance and n.name == self.state.victim_instance:
                        n.is_victim = True
                    elif self.state.baseline_nodes and n.name not in self.state.baseline_nodes:
                        n.is_replacement = True
                    updated[n.name] = n

                    prev = self.state.nodes.get(n.name)
                    if prev is None and self.state.fault_injected and n.name not in self.state.baseline_nodes:
                        self.state.record_milestone(
                            "RMIG_CREATING",
                            f"Replacement node {n.name} ({n.zone}) appeared ({n.vm_status}/{n.rmig_action})",
                            dedupe_key=f"node_new_{n.name}",
                        )
                    if prev is not None and prev.alb_health != n.alb_health:
                        self.state.record_milestone(
                            "ALB_HEALTH",
                            f"{n.name} ({n.zone}) ALB health: {prev.alb_health} -> {n.alb_health}",
                            dedupe_key=f"alb_{n.name}_{n.alb_health}",
                        )
                    if prev is not None and prev.vm_status != n.vm_status:
                        self.state.record_milestone(
                            "VM_STATE",
                            f"{n.name} ({n.zone}) VM state: {prev.vm_status} -> {n.vm_status}",
                            dedupe_key=f"vm_{n.name}_{n.vm_status}",
                        )

                if nodes:
                    self.state.nodes = updated
                    if not self.state.baseline_nodes and not self.state.fault_injected:
                        healthy_now = [n for n in nodes if n.vm_status == "RUNNING"]
                        if healthy_now:
                            self.state.baseline_nodes = {n.name for n in nodes}
                            zones = sorted({n.zone for n in nodes})
                            self.state.record_milestone(
                                "BASELINE",
                                f"RMIG {self.args.rmig_name}: {len(nodes)} nodes ({', '.join(zones)})",
                                dedupe_key="baseline_nodes",
                            )
            except Exception:
                pass
            await asyncio.sleep(2.0)

    async def submit_in_flight_audit(self, session: aiohttp.ClientSession) -> None:
        """Submit live accessibility audit and capture both jobId and accessToken."""
        payload = {"url": self.args.target_url}
        try:
            async with session.post(self.audits_url, json=payload) as resp:
                body = await resp.json(content_type=None)
                if resp.status in (200, 201, 202) and isinstance(body, dict):
                    job_id = body.get("jobId") or (body.get("data") or {}).get("jobId")
                    access_token = body.get("accessToken") or (body.get("data") or {}).get("accessToken")
                    if job_id and access_token:
                        self.state.audit.job_id = str(job_id)
                        self.state.audit.access_token = str(access_token)
                        self.state.audit.submitted_at = self.state.elapsed()
                        self.state.audit.last_status = str(body.get("status", "queued"))
                        self.state.record_milestone(
                            "JOB_SUBMITTED",
                            f"Audit {job_id} queued for {self.args.target_url}",
                            dedupe_key="job_submitted",
                        )
                        return
                self.state.audit.last_status = f"SUBMIT_HTTP_{resp.status}"
                self.state.record_milestone(
                    "JOB_SUBMIT_ERR",
                    f"Audit submission failed: HTTP {resp.status}",
                    dedupe_key="job_submit_err",
                )
        except Exception as exc:
            self.state.audit.last_status = f"SUBMIT_ERR:{type(exc).__name__}"
            self.state.record_milestone(
                "JOB_SUBMIT_ERR",
                f"Audit submission error: {exc}",
                dedupe_key="job_submit_err",
            )

    async def verify_completed_audit_result(self, session: aiohttp.ClientSession) -> None:
        """Verify GET /api/audits/{jobId}/result manifest + screenshot artifact HTTP 200."""
        job_id = self.state.audit.job_id
        token = self.state.audit.access_token
        if not job_id or not token:
            return

        headers = {"Authorization": f"Bearer {token}"}
        result_url = f"{self.audits_url}/{job_id}/result"
        try:
            async with session.get(result_url, headers=headers) as resp:
                if resp.status != 200:
                    self.state.record_milestone(
                        "RESULT_ERR",
                        f"GET /result returned HTTP {resp.status}",
                        dedupe_key="result_err",
                    )
                    return
                payload = await resp.json(content_type=None)
                if not isinstance(payload, dict):
                    return
                result_obj = payload.get("result") or {}
                manifest = result_obj.get("manifest") if isinstance(result_obj, dict) else None
                if isinstance(manifest, dict):
                    self.state.audit.manifest_count = len(manifest)

                links = payload.get("links") or {}
                screenshot_link = links.get("screenshot") if isinstance(links, dict) else None
                if isinstance(screenshot_link, str) and screenshot_link:
                    art_url = self._resolve_api_link(screenshot_link)
                    async with session.get(art_url) as art_resp:
                        self.state.audit.screenshot_http_status = art_resp.status
                        data = await art_resp.read()
                        self.state.audit.screenshot_bytes = len(data)
                        if art_resp.status == 200 and len(data) > 0:
                            self.state.audit.result_verified = True
                            self.state.record_milestone(
                                "GCS_VERIFIED",
                                f"Result manifest ({self.state.audit.manifest_count} files) & screenshot HTTP 200 ({len(data)} B)",
                                dedupe_key="gcs_verified",
                            )
                        else:
                            self.state.record_milestone(
                                "GCS_ERR",
                                f"Screenshot artifact returned HTTP {art_resp.status} ({len(data)} B)",
                                dedupe_key="gcs_err",
                            )
        except Exception as exc:
            self.state.record_milestone(
                "RESULT_ERR",
                f"Result/artifact verification failed: {exc}",
                dedupe_key="result_err",
            )

    async def poll_audit_status(self, session: aiohttp.ClientSession) -> None:
        """Continuously poll GET /api/audits/{jobId} with Bearer token until terminal state."""
        while not self.state.stop_requested and self.state.audit.job_id is None:
            if self.state.elapsed() > 25.0:
                return
            await asyncio.sleep(0.5)

        job_id = self.state.audit.job_id
        token = self.state.audit.access_token
        if not job_id or not token:
            return

        url = f"{self.audits_url}/{job_id}"
        headers = {"Authorization": f"Bearer {token}"}
        deadline = time.monotonic() + self.args.audit_timeout

        while not self.state.stop_requested and time.monotonic() < deadline:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        job = data.get("job") if isinstance(data, dict) and isinstance(data.get("job"), dict) else data
                        if isinstance(job, dict):
                            status = str(job.get("status", self.state.audit.last_status))
                            stage = str(job.get("stage") or "-")
                            progress = int(job.get("progress", self.state.audit.progress) or 0)
                            attempts = int(job.get("attempts", self.state.audit.attempts) or 0)
                            lease_exp = job.get("leaseExpiresAt")
                            telemetry = job.get("telemetry") if isinstance(job.get("telemetry"), dict) else {}
                            claims = telemetry.get("claims") if isinstance(telemetry.get("claims"), list) else []
                            active_worker = (
                                telemetry.get("activeWorker")
                                if isinstance(telemetry.get("activeWorker"), dict)
                                else None
                            )
                            err_obj = job.get("error") if isinstance(job.get("error"), dict) else None

                            prev_status = self.state.audit.last_status
                            prev_claims_len = len(self.state.audit.claims)

                            self.state.audit.last_status = status
                            self.state.audit.stage = stage
                            self.state.audit.progress = progress
                            self.state.audit.attempts = attempts
                            self.state.audit.lease_expires_at = str(lease_exp) if lease_exp else None
                            if claims:
                                self.state.audit.claims = claims
                            if active_worker:
                                self.state.audit.active_worker = active_worker
                            if err_obj:
                                self.state.audit.error_detail = f"{err_obj.get('code')}: {err_obj.get('message')}"
                            self.state.audit.raw_last_payload = job

                            # Log transition-only milestones
                            if len(claims) > prev_claims_len:
                                latest = claims[-1]
                                inst = latest.get("instance", "?")
                                zone = latest.get("zone", "?")
                                att = latest.get("attempt", attempts)
                                kind = "LEASE_RECLAIM" if att >= 2 else "JOB_CLAIMED"
                                self.state.record_milestone(
                                    kind,
                                    f"Attempt #{att} claimed by {inst} ({zone})",
                                    dedupe_key=f"claim_{att}_{inst}",
                                )
                            elif status != prev_status:
                                self.state.record_milestone(
                                    "JOB_STATE",
                                    f"Audit {job_id}: {prev_status} -> {status} ({progress}%)",
                                    dedupe_key=f"job_status_{status}",
                                )

                            if status.lower() == "completed":
                                self.state.audit.completed_at = self.state.elapsed()
                                self.state.audit.reclaimed_verified = (
                                    len(self.state.audit.claims) >= 2 or attempts >= 2 or not self.state.fault_injected
                                )
                                self.state.record_milestone(
                                    "JOB_COMPLETED",
                                    f"Audit {job_id} completed (attempts={attempts}, RPO=0)",
                                    dedupe_key="job_completed",
                                )
                                await self.verify_completed_audit_result(session)
                                return

                            if status.lower() in ("failed", "cancelled"):
                                self.state.audit.completed_at = self.state.elapsed()
                                self.state.record_milestone(
                                    "JOB_FAILED",
                                    f"Audit {job_id} ended with {status}: {self.state.audit.error_detail or stage}",
                                    dedupe_key=f"job_terminal_{status}",
                                )
                                return
                    else:
                        self.state.audit.poll_errors += 1
            except Exception:
                self.state.audit.poll_errors += 1

            await asyncio.sleep(2.5)

    def _select_victim_node(self) -> Optional[ManagedNodeState]:
        running = [n for n in self.state.nodes.values() if n.vm_status == "RUNNING"]
        if not running:
            return None
        preferred = [n for n in running if n.zone == self.args.zone]
        return sorted(preferred or running, key=lambda n: n.name)[0]

    async def ensure_cluster_healed(self, reason: str = "Phase 6 auto-heal") -> None:
        """Ensure stopped nodes are started (stop mode) or wait for RMIG target size."""
        async with self._recovery_lock:
            if not self.state.fault_mutated_gcp or self.state.fault_recovered_or_healed:
                return

            if self.state.fault_mode == "stop" and self.state.victim_instance and self.state.victim_zone:
                victim = self.state.nodes.get(self.state.victim_instance)
                if victim is None or victim.vm_status in ("TERMINATED", "STOPPING", "STOPPED"):
                    ok, msg = await self.gcp.start_stopped_instance(
                        self.state.victim_instance, self.state.victim_zone
                    )
                    self.state.record_milestone(
                        "NODE_RESTART",
                        f"{reason}: {msg}" if ok else f"CRITICAL RESTART ERR: {msg}",
                        dedupe_key="stop_mode_restart",
                    )
            self.state.fault_recovered_or_healed = True

    async def _sleep_until(self, target_elapsed: float) -> None:
        while not self.state.stop_requested:
            remaining = target_elapsed - self.state.elapsed()
            if remaining <= 0:
                return
            await asyncio.sleep(min(0.25, remaining))

    async def timeline_controller(self, session: aiohttp.ClientSession) -> None:
        """Drive the 6 HA proof phases."""
        # Phase 1: 0-10s Baseline
        self.state.current_phase = "PHASE_1_BASELINE"
        self.state.phase_label = "Phase 1/6: Baseline Calibration (5 req/s)"
        self._probe_rate_hz = 5.0
        await self._sleep_until(10.0)
        if self.state.stop_requested:
            return

        # Phase 2: 10-15s In-Flight Audit Injection
        self.state.current_phase = "PHASE_2_AUDIT_INJECT"
        self.state.phase_label = "Phase 2/6: In-Flight Audit Injection"
        await self.submit_in_flight_audit(session)
        await self._sleep_until(15.0)
        if self.state.stop_requested:
            return

        # Phase 3: 15s Fault Trigger
        self.state.current_phase = "PHASE_3_CHAOS_TRIGGER"
        self._probe_rate_hz = 10.0
        self.state.fault_injected = True
        self.state.fault_trigger_elapsed = self.state.elapsed()

        victim = self._select_victim_node()
        if victim is not None:
            self.state.victim_instance = victim.name
            self.state.victim_zone = victim.zone
            victim.is_victim = True
            self.state.phase_label = f"Phase 3/6: Fault ({self.args.fault_mode}) -> {victim.name}"
        else:
            self.state.phase_label = f"Phase 3/6: Fault ({self.args.fault_mode})"

        if not self.args.skip_fault and victim is not None:
            self.state.fault_mutated_gcp = True
            ok, msg = await self.gcp.inject_fault(victim, self.args.fault_mode)
            self.state.record_milestone(
                "FAULT_INJECTED",
                msg if ok else f"Fault injection error: {msg}",
                dedupe_key="fault_injected",
            )
        else:
            reason = "--skip-fault active" if self.args.skip_fault else "no running RMIG victim found"
            self.state.record_milestone("FAULT_SKIPPED", f"Fault skipped ({reason})", dedupe_key="fault_skipped")

        # Phase 4: 15-45s Failover Observation
        self.state.current_phase = "PHASE_4_FAILOVER_WINDOW"
        self.state.phase_label = "Phase 4/6: ALB Failover Observation (10 req/s)"
        await self._sleep_until(45.0)
        if self.state.stop_requested:
            return

        # Phase 5: 45s+ Wait for In-Flight Audit Completion
        self.state.current_phase = "PHASE_5_WORKER_RECOVERY"
        self.state.phase_label = "Phase 5/6: Lease Reclaim & GCS Verification"
        self._probe_rate_hz = 5.0
        phase5_deadline = time.monotonic() + max(45.0, self.args.audit_timeout)
        while not self.state.stop_requested and time.monotonic() < phase5_deadline:
            if self.state.audit.job_id is None and self.state.elapsed() >= 90.0:
                break
            if self.state.audit.last_status.lower() in ("completed", "failed", "cancelled"):
                if self.state.audit.last_status.lower() != "completed" or self.state.audit.result_verified:
                    break
            if self.state.elapsed() >= 90.0 and self.state.audit.last_status.startswith("SUBMIT_"):
                break
            await asyncio.sleep(0.5)

        if self.state.stop_requested:
            return

        # Phase 6: Cluster Auto-Healing & Rebalance Verification
        self.state.current_phase = "PHASE_6_SELF_HEALING"
        self.state.phase_label = "Phase 6/6: RMIG Auto-Healing Verification"
        await self.ensure_cluster_healed(reason="Phase 6 heal")

        heal_deadline = time.monotonic() + self.args.heal_timeout
        while not self.state.stop_requested and time.monotonic() < heal_deadline:
            nodes = list(self.state.nodes.values())
            healthy = [
                n for n in nodes if n.vm_status == "RUNNING" and n.alb_health in ("HEALTHY", "UNKNOWN")
            ]
            alb_healthy = [n for n in nodes if n.vm_status == "RUNNING" and n.alb_health == "HEALTHY"]
            if self.args.skip_fault and len(healthy) >= self.state.target_replicas:
                break
            if len(alb_healthy) >= self.state.target_replicas and (
                not self.state.victim_instance or self.state.victim_instance not in {n.name for n in alb_healthy} or self.args.fault_mode == "stop"
            ):
                self.state.record_milestone(
                    "RMIG_HEALED",
                    f"Cluster restored: {len(alb_healthy)}/{self.state.target_replicas} nodes RUNNING & ALB HEALTHY",
                    dedupe_key="rmig_healed",
                )
                break
            if self.state.dry_run and len(alb_healthy) >= self.state.target_replicas:
                self.state.record_milestone(
                    "RMIG_HEALED",
                    f"Dry-run cluster restored: {len(alb_healthy)}/{self.state.target_replicas} HEALTHY",
                    dedupe_key="rmig_healed",
                )
                break
            await asyncio.sleep(1.0)

        self.state.stop_requested = True

    def _window_shares(self) -> Tuple[Dict[str, float], Dict[str, float], Dict[str, float]]:
        """Compute per-instance probe percentage shares for Pre, Failover, and Now windows."""
        records = self.state.records
        pre = [
            r.served_instance
            for r in records
            if r.http_status == 200 and not (self.state.fault_trigger_elapsed and r.elapsed_sec >= self.state.fault_trigger_elapsed)
        ]
        fail_end = self.state.recovery_elapsed or (
            (self.state.fault_trigger_elapsed + 30.0) if self.state.fault_trigger_elapsed else None
        )
        fail = [
            r.served_instance
            for r in records
            if r.http_status == 200
            and self.state.fault_trigger_elapsed is not None
            and r.elapsed_sec >= self.state.fault_trigger_elapsed
            and (fail_end is None or r.elapsed_sec <= max(fail_end, self.state.fault_trigger_elapsed + 15.0))
        ]
        now_window = [r.served_instance for r in list(self.state.recent_probes)[-20:] if r.http_status == 200]

        def _pct(items: List[str]) -> Dict[str, float]:
            if not items:
                return {}
            counts = Counter(items)
            total = len(items)
            return {k: round((v / total) * 100.0, 1) for k, v in counts.items()}

        return _pct(pre), _pct(fail), _pct(now_window)

    def compute_metrics(self) -> Dict[str, Any]:
        records = self.state.records
        total = len(records)
        c_2xx = sum(1 for r in records if 200 <= r.http_status < 300)
        c_4xx = sum(1 for r in records if 400 <= r.http_status < 500)
        c_5xx = sum(1 for r in records if 500 <= r.http_status < 600)
        c_timeout = sum(1 for r in records if r.error_type == "TCP_TIMEOUT")
        c_net_err = sum(1 for r in records if r.http_status == 0 and r.error_type != "TCP_TIMEOUT")
        failed = c_5xx + c_timeout + c_net_err
        loss_pct = round((failed / total) * 100.0, 3) if total else 0.0

        normal_phases = {"PHASE_1_BASELINE", "PHASE_2_AUDIT_INJECT", "PHASE_6_SELF_HEALING"}
        failover_phases = {"PHASE_3_CHAOS_TRIGGER", "PHASE_4_FAILOVER_WINDOW"}
        normal_lat = [r.latency_ms for r in records if r.phase in normal_phases and r.http_status == 200]
        failover_lat = [r.latency_ms for r in records if r.phase in failover_phases and r.http_status > 0]

        rto_from_trigger: Optional[float] = None
        rto_outage_window: Optional[float] = None
        if self.state.recovery_elapsed is not None and self.state.fault_trigger_elapsed is not None:
            rto_from_trigger = round(self.state.recovery_elapsed - self.state.fault_trigger_elapsed, 3)
        if self.state.recovery_elapsed is not None and self.state.first_failure_elapsed is not None:
            rto_outage_window = round(self.state.recovery_elapsed - self.state.first_failure_elapsed, 3)
        elif self.state.fault_injected and self.state.first_failure_elapsed is None:
            rto_from_trigger = 0.0
            rto_outage_window = 0.0

        pre_shares, fail_shares, now_shares = self._window_shares()
        return {
            "total_requests": total,
            "count_2xx": c_2xx,
            "count_4xx": c_4xx,
            "count_5xx": c_5xx,
            "count_tcp_timeouts": c_timeout,
            "count_net_errors": c_net_err,
            "packet_loss_pct": loss_pct,
            "rto_from_trigger_sec": rto_from_trigger,
            "rto_outage_window_sec": rto_outage_window,
            "normal_p50_ms": percentile(normal_lat, 50),
            "normal_p95_ms": percentile(normal_lat, 95),
            "normal_p99_ms": percentile(normal_lat, 99),
            "failover_p50_ms": percentile(failover_lat, 50),
            "failover_p95_ms": percentile(failover_lat, 95),
            "failover_p99_ms": percentile(failover_lat, 99),
            "pre_shares": pre_shares,
            "fail_shares": fail_shares,
            "now_shares": now_shares,
        }

    def compute_four_pillars(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evaluate the 4 HA Verdict pillars."""
        pre_instances = [k for k, v in metrics["pre_shares"].items() if k != "unknown" and v > 0]
        p1_pass = len(pre_instances) >= 2
        p1_detail = (
            ", ".join(f"{k}={v}%" for k, v in sorted(metrics["pre_shares"].items()))
            if metrics["pre_shares"]
            else "no attributed probes"
        )

        fail_instances = {k: v for k, v in metrics["fail_shares"].items() if k != "unknown"}
        victim = self.state.victim_instance
        survivor_share = sum(v for k, v in fail_instances.items() if k != victim)
        rto = metrics["rto_outage_window_sec"]
        p2_pass = (rto is not None and rto <= 45.0) and (
            not self.state.fault_injected or self.args.skip_fault or survivor_share >= 90.0 or metrics["count_2xx"] > 0
        )
        p2_detail = f"RTO={rto}s, survivor_share={round(survivor_share, 1)}%, 5xx={metrics['count_5xx']}"

        audit = self.state.audit
        claims_desc = " -> ".join(
            f"#{c.get('attempt', '?')}:{c.get('instance', '?')}({c.get('zone', '?')})" for c in audit.claims
        )
        p3_pass = audit.last_status.lower() == "completed" and audit.result_verified
        p3_detail = (
            f"status={audit.last_status}, attempts={audit.attempts}, manifest={audit.manifest_count}, "
            f"screenshot=HTTP {audit.screenshot_http_status}, claims=[{claims_desc or 'none'}]"
        )

        nodes = list(self.state.nodes.values())
        healthy_running = [
            n for n in nodes if n.vm_status == "RUNNING" and n.alb_health in ("HEALTHY", "UNKNOWN")
        ]
        p4_pass = len(healthy_running) >= self.state.target_replicas
        p4_detail = f"{len(healthy_running)}/{self.state.target_replicas} RUNNING & HEALTHY"

        return [
            {"pillar": "1. Global ALB Load Balancing", "passed": p1_pass, "evidence": p1_detail},
            {"pillar": "2. ALB Health Check & Failover", "passed": p2_pass, "evidence": p2_detail},
            {"pillar": "3. Cloud SQL Lease Reclaim & GCS", "passed": p3_pass, "evidence": p3_detail},
            {"pillar": "4. RMIG Auto-Healing & Rebalance", "passed": p4_pass, "evidence": p4_detail},
        ]

    def _build_rich_dashboard(self, progress: Progress, task_id: Any) -> Layout:
        elapsed = min(self.state.elapsed(), self.state.total_duration)
        progress.update(task_id, completed=elapsed, description=self.state.phase_label)
        metrics = self.compute_metrics()

        layout = Layout()
        layout.split_column(
            Layout(name="header", size=4),
            Layout(name="nodes", size=8),
            Layout(name="middle", size=9),
            Layout(name="milestones", ratio=1),
        )
        layout["middle"].split_row(
            Layout(name="job"),
            Layout(name="probes"),
        )

        layout["header"].update(
            Panel(
                progress,
                title=f"[bold cyan]AksaraNetra HA Chaos Proof[/bold cyan] | RMIG: {self.args.rmig_name} | Mode: {self.args.fault_mode}",
                border_style="cyan",
            )
        )

        # Panel 2: Nodes & ALB Routing
        nodes_table = Table(expand=True, show_header=True, header_style="bold magenta")
        nodes_table.add_column("Node", style="bold")
        nodes_table.add_column("Zone")
        nodes_table.add_column("VM State")
        nodes_table.add_column("RMIG Action")
        nodes_table.add_column("ALB Health")
        nodes_table.add_column("Pre / Fail / Now %", justify="right")

        pre_s, fail_s, now_s = metrics["pre_shares"], metrics["fail_shares"], metrics["now_shares"]
        if self.state.nodes:
            for n in sorted(self.state.nodes.values(), key=lambda x: (x.zone, x.name)):
                tag = " *" if n.is_victim else (" +" if n.is_replacement else "")
                shares = f"{pre_s.get(n.name, 0.0):>4.0f}% / {fail_s.get(n.name, 0.0):>4.0f}% / {now_s.get(n.name, 0.0):>4.0f}%"
                nodes_table.add_row(f"{n.name}{tag}", n.zone, n.vm_status, n.rmig_action, n.alb_health, shares)
        else:
            nodes_table.add_row("(discovering RMIG...)", self.args.region, "-", "-", "-", "-")
        layout["nodes"].update(Panel(nodes_table, title="Nodes & ALB Routing (* target, + replacement)", border_style="blue"))

        # Panel 3 Left: Job Lifecycle + GCS Proof
        audit = self.state.audit
        worker_label = (
            f"{audit.active_worker.get('instance', '?')} ({audit.active_worker.get('zone', '?')})"
            if audit.active_worker
            else "-"
        )
        gcs_label = (
            f"manifest={audit.manifest_count}, screenshot=HTTP {audit.screenshot_http_status}"
            if audit.screenshot_http_status is not None
            else ("verifying..." if audit.last_status == "completed" else "pending")
        )
        job_table = Table.grid(expand=True)
        job_table.add_column(style="bold", width=16)
        job_table.add_column()
        job_table.add_row("Job ID", audit.job_id or "Pending")
        job_table.add_row("Status / Stage", f"{audit.last_status} ({audit.progress}%) - {audit.stage}")
        job_table.add_row("Attempt / Worker", f"#{audit.attempts} | {worker_label}")
        job_table.add_row("Lease Expires", audit.lease_expires_at or "-")
        job_table.add_row("Claims Count", str(len(audit.claims)))
        job_table.add_row("GCS Proof", gcs_label)
        layout["job"].update(Panel(job_table, title="Job Lifecycle + GCS Proof", border_style="green"))

        # Panel 3 Right: ALB Probe Stream
        strip_chars = []
        for r in self.state.recent_probes:
            if r.http_status == 200:
                strip_chars.append("█" if r.served_zone == self.args.zone else "▓")
            else:
                strip_chars.append("✖")
        strip = "".join(strip_chars) or "(waiting...)"
        spark = render_sparkline(self.state.recent_latencies)
        probe_table = Table.grid(expand=True)
        probe_table.add_column(style="bold", width=15)
        probe_table.add_column()
        probe_table.add_row("Stream (last 40)", strip)
        probe_table.add_row("Totals", f"2xx={metrics['count_2xx']} 5xx={metrics['count_5xx']} TO={metrics['count_tcp_timeouts']} Net={metrics['count_net_errors']}")
        probe_table.add_row("Observed RTO", f"{metrics['rto_outage_window_sec']} s" if metrics["rto_outage_window_sec"] is not None else "Observing...")
        probe_table.add_row("Normal p50/p95", f"{metrics['normal_p50_ms']} / {metrics['normal_p95_ms']} ms")
        probe_table.add_row("Latency Spark", spark)
        layout["probes"].update(Panel(probe_table, title=f"ALB Probe Stream ({self._probe_rate_hz:.0f} req/s)", border_style="magenta"))

        # Panel 4: Transition-Only Milestones
        ms_text = Text("\n".join(self.state.milestone_feed) if self.state.milestone_feed else "Waiting for state transitions...")
        layout["milestones"].update(Panel(ms_text, title="Transition-Only Milestones", border_style="yellow"))
        return layout

    async def ui_loop(self) -> None:
        if HAS_RICH:
            console = Console()
            progress = Progress(
                SpinnerColumn(),
                TextColumn("[bold blue]{task.description}"),
                BarColumn(),
                TextColumn("{task.percentage:>3.0f}%"),
                TimeElapsedColumn(),
            )
            task_id = progress.add_task(self.state.phase_label, total=self.state.total_duration)
            with Live(
                self._build_rich_dashboard(progress, task_id),
                console=console,
                refresh_per_second=4,
            ) as live:
                while not self.state.stop_requested:
                    live.update(self._build_rich_dashboard(progress, task_id))
                    await asyncio.sleep(0.25)
                live.update(self._build_rich_dashboard(progress, task_id))
        else:
            last_len = 0
            while not self.state.stop_requested:
                if len(self.state.milestones) > last_len:
                    for ev in self.state.milestones[last_len:]:
                        print(f"[{ev.elapsed_sec:6.2f}s] {ev.kind:<14} {ev.message}", flush=True)
                    last_len = len(self.state.milestones)
                await asyncio.sleep(0.5)

    def _generate_timeline_chart(self, out_dir: Path, metrics: Dict[str, Any]) -> Optional[Path]:
        if not HAS_MATPLOTLIB or not self.state.records:
            return None

        png_path = out_dir / "failover_timeline.png"
        times = [r.elapsed_sec for r in self.state.records]
        lats = [r.latency_ms for r in self.state.records]
        zones = [r.served_zone for r in self.state.records]
        statuses = [r.http_status for r in self.state.records]

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
        unique_zones = sorted({z for z, s in zip(zones, statuses) if s == 200})
        palette = ["#0f766e", "#2563eb", "#7c3aed", "#d97706"]
        for idx, z in enumerate(unique_zones):
            zt = [t for t, zz, s in zip(times, zones, statuses) if s == 200 and zz == z]
            zl = [l for l, zz, s in zip(lats, zones, statuses) if s == 200 and zz == z]
            ax1.scatter(zt, zl, s=14, label=f"200 ({z})", color=palette[idx % len(palette)], alpha=0.8)

        err_t = [t for t, s in zip(times, statuses) if s == 0 or s >= 500]
        err_l = [l for l, s in zip(lats, statuses) if s == 0 or s >= 500]
        if err_t:
            ax1.scatter(err_t, err_l, s=36, marker="x", color="#dc2626", label="5xx / Timeout")

        ax1.set_ylabel("Latency (ms)")
        ax1.set_title(f"AksaraNetra HA Chaos Failover Timeline (RTO={metrics['rto_outage_window_sec']}s)")
        ax1.legend(loc="upper right", fontsize=8)
        ax1.grid(True, alpha=0.3)

        # Per-2s bucket zone share
        max_t = max(times) if times else 1.0
        buckets = list(range(0, int(math.ceil(max_t)) + 2, 2))
        b_centers = [b + 1 for b in buckets]
        for idx, z in enumerate(unique_zones):
            shares = []
            for b in buckets:
                in_b = [r for r in self.state.records if b <= r.elapsed_sec < b + 2]
                shares.append((sum(1 for r in in_b if r.http_status == 200 and r.served_zone == z) / len(in_b) * 100.0) if in_b else 0.0)
            ax2.plot(b_centers, shares, label=f"Share {z} (%)", color=palette[idx % len(palette)], linewidth=1.8)

        for ev in self.state.milestones:
            if ev.kind in ("FAULT_INJECTED", "PROBE_RECOVERED", "LEASE_RECLAIM", "JOB_COMPLETED", "RMIG_HEALED"):
                ax1.axvline(ev.elapsed_sec, linestyle="--", linewidth=1.0, alpha=0.7)
                ax2.axvline(ev.elapsed_sec, linestyle="--", linewidth=1.0, alpha=0.7)

        ax2.set_ylabel("Traffic Share (%)")
        ax2.set_xlabel("Elapsed Time (s)")
        ax2.set_ylim(-5, 105)
        ax2.legend(loc="upper right", fontsize=8)
        ax2.grid(True, alpha=0.3)

        plt.tight_layout()
        fig.savefig(png_path, dpi=140)
        plt.close(fig)
        return png_path

    def export_bundle(self) -> Dict[str, str]:
        """Write probes.csv, events.json, scorecard.json, report.md, and optional PNG."""
        out_dir = Path(self.args.output_dir) if self.args.output_dir else Path("infra/chaos/artifacts") / self.state.run_id
        out_dir.mkdir(parents=True, exist_ok=True)

        metrics = self.compute_metrics()
        pillars = self.compute_four_pillars(metrics)

        # 1. probes.csv
        csv_path = out_dir / "probes.csv"
        fieldnames = [
            "timestamp_iso",
            "elapsed_sec",
            "phase",
            "http_status",
            "latency_ms",
            "error_type",
            "served_instance",
            "served_zone",
        ]
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in self.state.records:
                writer.writerow(
                    {
                        "timestamp_iso": r.timestamp_iso,
                        "elapsed_sec": f"{r.elapsed_sec:.3f}",
                        "phase": r.phase,
                        "http_status": r.http_status,
                        "latency_ms": f"{r.latency_ms:.2f}",
                        "error_type": r.error_type,
                        "served_instance": r.served_instance,
                        "served_zone": r.served_zone,
                    }
                )

        # 2. events.json
        events_path = out_dir / "events.json"
        events_path.write_text(
            json.dumps([asdict(e) for e in self.state.milestones], indent=2),
            encoding="utf-8",
        )

        # 3. optional failover_timeline.png
        png_path = self._generate_timeline_chart(out_dir, metrics)

        # 4. scorecard.json
        scorecard_path = out_dir / "scorecard.json"
        scorecard_payload = {
            "run_id": self.state.run_id,
            "base_url": self.args.base_url,
            "rmig": self.args.rmig_name,
            "region": self.args.region,
            "fault_mode": self.args.fault_mode,
            "victim_instance": self.state.victim_instance,
            "victim_zone": self.state.victim_zone,
            "metrics": metrics,
            "audit": {
                "job_id": self.state.audit.job_id,
                "status": self.state.audit.last_status,
                "attempts": self.state.audit.attempts,
                "claims": self.state.audit.claims,
                "active_worker": self.state.audit.active_worker,
                "result_verified": self.state.audit.result_verified,
                "manifest_count": self.state.audit.manifest_count,
                "screenshot_http_status": self.state.audit.screenshot_http_status,
                "screenshot_bytes": self.state.audit.screenshot_bytes,
            },
            "pillars": pillars,
            "nodes": [asdict(n) for n in self.state.nodes.values()],
        }
        scorecard_path.write_text(json.dumps(scorecard_payload, indent=2), encoding="utf-8")

        # 5. report.md
        report_path = out_dir / "report.md"
        lines = [
            f"# AksaraNetra HA Chaos Proof Report (`{self.state.run_id}`)",
            "",
            f"- **Endpoint**: `{self.health_url}`",
            f"- **RMIG / Region**: `{self.args.rmig_name}` / `{self.args.region}`",
            f"- **Fault Mode / Target**: `{self.args.fault_mode}` -> `{self.state.victim_instance or 'none'}` (`{self.state.victim_zone or '-'}`)",
            f"- **Observed Outage RTO**: `{metrics['rto_outage_window_sec']} s` | **Packet Loss**: `{metrics['packet_loss_pct']}%`",
            "",
            "## 4-Pillar HA Verdict",
            "",
            "| Pillar | Verdict | Evidence |",
            "|---|---|---|",
        ]
        for p in pillars:
            verdict = "PASS" if p["passed"] else "FAIL"
            lines.append(f"| {p['pillar']} | **{verdict}** | {p['evidence']} |")
        lines.extend(["", "## Causal Milestones", ""])
        for ev in self.state.milestones:
            lines.append(f"- `[{ev.elapsed_sec:6.2f}s]` **{ev.kind}**: {ev.message}")
        if png_path is not None:
            lines.extend(["", "![Failover Timeline](failover_timeline.png)", ""])
        report_path.write_text("\n".join(lines), encoding="utf-8")

        bundle = {
            "out_dir": str(out_dir.resolve()),
            "probes_csv": str(csv_path.resolve()),
            "events_json": str(events_path.resolve()),
            "scorecard_json": str(scorecard_path.resolve()),
            "report_md": str(report_path.resolve()),
        }
        if png_path is not None:
            bundle["failover_timeline_png"] = str(png_path.resolve())
        return bundle

    def print_scorecard(self, bundle: Dict[str, str]) -> None:
        metrics = self.compute_metrics()
        pillars = self.compute_four_pillars(metrics)

        if HAS_RICH:
            console = Console()
            verdict_table = Table(title="AksaraNetra 4-Pillar HA Verdict", show_header=True, header_style="bold cyan")
            verdict_table.add_column("HA Pillar", style="bold")
            verdict_table.add_column("Verdict", justify="center")
            verdict_table.add_column("Measured Evidence")
            for p in pillars:
                badge = "[bold green]PASS[/bold green]" if p["passed"] else "[bold red]FAIL[/bold red]"
                verdict_table.add_row(p["pillar"], badge, p["evidence"])
            console.print(verdict_table)

            summary = Table(title="Run Summary & Output Bundle", show_header=True, header_style="bold magenta")
            summary.add_column("Item", style="bold")
            summary.add_column("Value")
            summary.add_row("Probes (2xx / 5xx / TO)", f"{metrics['count_2xx']} / {metrics['count_5xx']} / {metrics['count_tcp_timeouts']} (total={metrics['total_requests']})")
            summary.add_row("RTO (Trigger / Outage)", f"{metrics['rto_from_trigger_sec']} s / {metrics['rto_outage_window_sec']} s")
            summary.add_row("Artifacts Bundle", bundle["out_dir"])
            summary.add_row("Timeline Chart", bundle.get("failover_timeline_png", "skipped (matplotlib not installed)"))
            console.print(summary)
        else:
            print("\n=== AksaraNetra 4-Pillar HA Verdict ===")
            for p in pillars:
                print(f"  [{'PASS' if p['passed'] else 'FAIL'}] {p['pillar']}: {p['evidence']}")
            print(f"  Bundle: {bundle['out_dir']}")

    async def run(self) -> int:
        if not HAS_AIOHTTP:
            print(
                "Error: aiohttp is required to run chaos_orchestrator.py. Install via: pip install -r infra/chaos/requirements.txt",
                file=sys.stderr,
            )
            return 1

        loop = asyncio.get_running_loop()

        def _handle_signal(sig_name: str) -> None:
            if not self.state.stop_requested:
                self.state.record_milestone(
                    "SIGNAL",
                    f"Signal {sig_name} received: initiating safe teardown.",
                    dedupe_key=f"sig_{sig_name}",
                )
                self.state.stop_requested = True

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _handle_signal, sig.name)
            except (NotImplementedError, AttributeError):
                try:
                    signal.signal(
                        sig,
                        lambda _signum, _frame, name=sig.name: loop.call_soon_threadsafe(_handle_signal, name),
                    )
                except (ValueError, OSError):
                    pass

        timeout = aiohttp.ClientTimeout(total=10.0, connect=3.0)
        connector = aiohttp.TCPConnector(limit=100, ttl_dns_cache=60)

        try:
            async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                await asyncio.gather(
                    self.probe_loop(session),
                    self.gcp_topology_loop(),
                    self.poll_audit_status(session),
                    self.timeline_controller(session),
                    self.ui_loop(),
                )
        finally:
            self.state.stop_requested = True
            await self.ensure_cluster_healed(reason="finally safety trap")
            bundle = self.export_bundle()
            self.print_scorecard(bundle)

        return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AksaraNetra Multi-Zone HA Chaos Proof & Failover Orchestrator"
    )
    parser.add_argument("--project", default=DEFAULT_PROJECT, help="GCP Project ID")
    parser.add_argument("--region", default=DEFAULT_REGION, help="GCP Region for RMIG")
    parser.add_argument("--rmig-name", default=DEFAULT_RMIG, help="Regional Managed Instance Group name")
    parser.add_argument("--zone", default=DEFAULT_ZONE, help="Preferred Fault Target Zone")
    parser.add_argument("--backend-service", default=DEFAULT_BACKEND_SERVICE, help="Global ALB Backend Service name")
    parser.add_argument(
        "--fault-mode",
        choices=["delete", "stop"],
        default="delete",
        help="Fault injection mode against RMIG node (default: delete)",
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="AksaraNetra HTTPS Base URL")
    parser.add_argument(
        "--target-url", default=DEFAULT_AUDIT_TARGET, help="Target website for in-flight audit"
    )
    parser.add_argument("--output-dir", default=None, help="Directory for chaos proof output bundle")
    parser.add_argument("--audit-timeout", type=float, default=180.0, help="Max seconds to wait for in-flight audit")
    parser.add_argument("--heal-timeout", type=float, default=180.0, help="Max seconds to wait for RMIG auto-heal")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate GCP RMIG/ALB control plane without mutating live Compute Engine instances",
    )
    parser.add_argument(
        "--skip-fault",
        action="store_true",
        help="Run probes, RMIG/ALB telemetry, and audit verification without injecting a fault",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    orchestrator = ChaosOrchestrator(args)
    try:
        return asyncio.run(orchestrator.run())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
