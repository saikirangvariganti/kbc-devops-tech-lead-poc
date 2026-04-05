"""
Platform Governance — OpenShift/OCPV environment management, Ansible playbook
orchestration, compliance auditing, and infrastructure standards.

Demonstrates Tech Lead platform responsibilities: managing container platforms,
automating with Ansible, enforcing compliance, and documenting standards.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional
import yaml


class ClusterStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    MAINTENANCE = "maintenance"


class PlaybookStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ComplianceStatus(Enum):
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PENDING_SCAN = "pending_scan"
    REMEDIATION_IN_PROGRESS = "remediation_in_progress"


class ComplianceStandard(Enum):
    CIS_BENCHMARK = "cis_benchmark"
    SOC2 = "soc2"
    ISO27001 = "iso27001"


@dataclass
class OCPVEnvironment:
    cluster_name: str
    environment: str
    nodes: int
    ocpv_enabled: bool = True
    status: ClusterStatus = ClusterStatus.HEALTHY
    version: str = "4.14"
    workloads: List[str] = field(default_factory=list)
    last_health_check: Optional[datetime] = None

    def add_workload(self, workload_name: str) -> None:
        if workload_name in self.workloads:
            raise ValueError(f"Workload {workload_name} already deployed")
        self.workloads.append(workload_name)

    def remove_workload(self, workload_name: str) -> None:
        if workload_name not in self.workloads:
            raise KeyError(f"Workload {workload_name} not found")
        self.workloads.remove(workload_name)

    def set_maintenance(self) -> None:
        self.status = ClusterStatus.MAINTENANCE

    def set_healthy(self) -> None:
        self.status = ClusterStatus.HEALTHY
        self.last_health_check = datetime.now()

    def needs_health_check(self, max_age_hours: int = 24) -> bool:
        if self.last_health_check is None:
            return True
        return (datetime.now() - self.last_health_check) > timedelta(hours=max_age_hours)


@dataclass
class AnsiblePlaybook:
    playbook_id: str
    name: str
    category: str
    target_hosts: List[str] = field(default_factory=list)
    variables: Dict = field(default_factory=dict)
    status: PlaybookStatus = PlaybookStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result_summary: str = ""
    tasks_total: int = 0
    tasks_ok: int = 0
    tasks_changed: int = 0
    tasks_failed: int = 0

    def start(self) -> None:
        self.status = PlaybookStatus.RUNNING
        self.started_at = datetime.now()

    def complete(self, ok: int, changed: int, failed: int) -> None:
        self.tasks_ok = ok
        self.tasks_changed = changed
        self.tasks_failed = failed
        self.tasks_total = ok + changed + failed
        self.completed_at = datetime.now()
        self.status = PlaybookStatus.COMPLETED if failed == 0 else PlaybookStatus.FAILED
        self.result_summary = f"ok={ok} changed={changed} failed={failed}"

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None


@dataclass
class ComplianceScan:
    scan_id: str
    cluster_name: str
    standard: ComplianceStandard
    scanned_at: datetime
    total_checks: int
    passed_checks: int
    failed_checks: int
    status: ComplianceStatus = ComplianceStatus.PENDING_SCAN

    @property
    def compliance_pct(self) -> float:
        if self.total_checks == 0:
            return 0.0
        return round(self.passed_checks / self.total_checks * 100, 1)

    @property
    def is_compliant(self) -> bool:
        return self.failed_checks == 0


class PlatformGovernance:
    def __init__(self, config_path: Optional[str] = None):
        self.clusters: Dict[str, OCPVEnvironment] = {}
        self.playbooks: Dict[str, AnsiblePlaybook] = {}
        self.compliance_scans: List[ComplianceScan] = []
        self.config: dict = {}
        if config_path:
            self.load_config(config_path)

    def load_config(self, config_path: str) -> dict:
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        return self.config

    def initialize_clusters(self) -> List[OCPVEnvironment]:
        clusters_cfg = self.config.get("platform", {}).get("clusters", [])
        created = []
        for cfg in clusters_cfg:
            cluster = OCPVEnvironment(
                cluster_name=cfg["name"],
                environment=cfg["environment"],
                nodes=cfg["nodes"],
                ocpv_enabled=cfg.get("ocpv_enabled", True),
                version=self.config.get("platform", {}).get("version", "4.14"),
            )
            self.clusters[cluster.cluster_name] = cluster
            created.append(cluster)
        return created

    def add_cluster(self, cluster: OCPVEnvironment) -> OCPVEnvironment:
        if cluster.cluster_name in self.clusters:
            raise ValueError(f"Cluster {cluster.cluster_name} already exists")
        self.clusters[cluster.cluster_name] = cluster
        return cluster

    def get_cluster(self, cluster_name: str) -> OCPVEnvironment:
        if cluster_name not in self.clusters:
            raise KeyError(f"Cluster {cluster_name} not found")
        return self.clusters[cluster_name]

    def deploy_workload(self, cluster_name: str, workload_name: str) -> None:
        cluster = self.get_cluster(cluster_name)
        if cluster.status == ClusterStatus.MAINTENANCE:
            raise ValueError(f"Cluster {cluster_name} is in maintenance mode")
        if cluster.status == ClusterStatus.DOWN:
            raise ValueError(f"Cluster {cluster_name} is down")
        cluster.add_workload(workload_name)

    def migrate_workload(
        self, workload_name: str, source_cluster: str, target_cluster: str
    ) -> None:
        src = self.get_cluster(source_cluster)
        tgt = self.get_cluster(target_cluster)
        if workload_name not in src.workloads:
            raise KeyError(f"Workload {workload_name} not on {source_cluster}")
        if tgt.status in (ClusterStatus.MAINTENANCE, ClusterStatus.DOWN):
            raise ValueError(f"Target cluster {target_cluster} not available")
        src.remove_workload(workload_name)
        tgt.add_workload(workload_name)

    def create_playbook(
        self, playbook_id: str, name: str, category: str,
        target_hosts: List[str] = None, variables: Dict = None
    ) -> AnsiblePlaybook:
        if playbook_id in self.playbooks:
            raise ValueError(f"Playbook {playbook_id} already exists")
        valid_categories = (
            self.config.get("platform", {})
            .get("ansible", {})
            .get("playbook_categories", [])
        )
        if valid_categories and category not in valid_categories:
            raise ValueError(f"Invalid category {category}. Valid: {valid_categories}")
        playbook = AnsiblePlaybook(
            playbook_id=playbook_id,
            name=name,
            category=category,
            target_hosts=target_hosts or [],
            variables=variables or {},
        )
        self.playbooks[playbook_id] = playbook
        return playbook

    def execute_playbook(
        self, playbook_id: str, ok: int = 0, changed: int = 0, failed: int = 0
    ) -> AnsiblePlaybook:
        if playbook_id not in self.playbooks:
            raise KeyError(f"Playbook {playbook_id} not found")
        playbook = self.playbooks[playbook_id]
        playbook.start()
        playbook.complete(ok, changed, failed)
        return playbook

    def run_compliance_scan(
        self, scan_id: str, cluster_name: str, standard: ComplianceStandard,
        total_checks: int, passed_checks: int
    ) -> ComplianceScan:
        if cluster_name not in self.clusters:
            raise KeyError(f"Cluster {cluster_name} not found")
        failed = total_checks - passed_checks
        scan = ComplianceScan(
            scan_id=scan_id,
            cluster_name=cluster_name,
            standard=standard,
            scanned_at=datetime.now(),
            total_checks=total_checks,
            passed_checks=passed_checks,
            failed_checks=failed,
            status=ComplianceStatus.COMPLIANT if failed == 0 else ComplianceStatus.NON_COMPLIANT,
        )
        self.compliance_scans.append(scan)
        return scan

    def get_cluster_compliance(self, cluster_name: str) -> Dict[str, ComplianceScan]:
        latest = {}
        for scan in self.compliance_scans:
            if scan.cluster_name == cluster_name:
                key = scan.standard.value
                if key not in latest or scan.scanned_at > latest[key].scanned_at:
                    latest[key] = scan
        return latest

    def get_non_compliant_clusters(self) -> List[str]:
        non_compliant = set()
        for cluster_name in self.clusters:
            compliance = self.get_cluster_compliance(cluster_name)
            for scan in compliance.values():
                if not scan.is_compliant:
                    non_compliant.add(cluster_name)
                    break
        return sorted(non_compliant)

    def get_platform_health(self) -> Dict:
        clusters_by_status = {}
        for c in self.clusters.values():
            status = c.status.value
            clusters_by_status[status] = clusters_by_status.get(status, 0) + 1

        need_check = [
            c.cluster_name for c in self.clusters.values()
            if c.needs_health_check()
        ]

        total_workloads = sum(len(c.workloads) for c in self.clusters.values())

        return {
            "total_clusters": len(self.clusters),
            "clusters_by_status": clusters_by_status,
            "clusters_needing_health_check": need_check,
            "total_workloads": total_workloads,
            "ocpv_enabled_clusters": sum(
                1 for c in self.clusters.values() if c.ocpv_enabled
            ),
        }

    def get_ansible_stats(self) -> Dict:
        total = len(self.playbooks)
        completed = sum(1 for p in self.playbooks.values() if p.status == PlaybookStatus.COMPLETED)
        failed = sum(1 for p in self.playbooks.values() if p.status == PlaybookStatus.FAILED)
        by_category = {}
        for p in self.playbooks.values():
            by_category[p.category] = by_category.get(p.category, 0) + 1
        return {
            "total_playbooks": total,
            "completed": completed,
            "failed": failed,
            "success_rate": round(completed / (completed + failed) * 100, 1) if (completed + failed) > 0 else 0,
            "by_category": by_category,
        }

    def get_governance_report(self) -> Dict:
        return {
            "platform_health": self.get_platform_health(),
            "ansible_stats": self.get_ansible_stats(),
            "compliance": {
                "non_compliant_clusters": self.get_non_compliant_clusters(),
                "total_scans": len(self.compliance_scans),
                "compliant_scans": sum(1 for s in self.compliance_scans if s.is_compliant),
            },
        }
