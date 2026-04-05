"""Tests for Platform Governance — clusters, Ansible, compliance."""
import os
import pytest
from datetime import datetime, timedelta

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.platform_governance import (
    PlatformGovernance, OCPVEnvironment, ClusterStatus,
    AnsiblePlaybook, PlaybookStatus,
    ComplianceScan, ComplianceStatus, ComplianceStandard,
)

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "platform_config.yaml")


@pytest.fixture
def governance():
    g = PlatformGovernance(config_path=CONFIG_PATH)
    g.initialize_clusters()
    return g


# --- Config & init ---
def test_load_config():
    g = PlatformGovernance(config_path=CONFIG_PATH)
    assert "platform" in g.config


def test_initialize_clusters(governance):
    assert len(governance.clusters) == 3
    assert "dev-cluster" in governance.clusters


def test_cluster_ocpv_enabled(governance):
    c = governance.get_cluster("prod-cluster")
    assert c.ocpv_enabled is True


# --- Cluster management ---
def test_add_cluster(governance):
    c = OCPVEnvironment(cluster_name="test-cluster", environment="test", nodes=2)
    governance.add_cluster(c)
    assert "test-cluster" in governance.clusters


def test_add_duplicate_cluster_raises(governance):
    c = OCPVEnvironment(cluster_name="dev-cluster", environment="dev", nodes=3)
    with pytest.raises(ValueError, match="already exists"):
        governance.add_cluster(c)


def test_get_nonexistent_cluster_raises(governance):
    with pytest.raises(KeyError):
        governance.get_cluster("no-cluster")


# --- Workloads ---
def test_deploy_workload(governance):
    governance.deploy_workload("dev-cluster", "app-frontend")
    c = governance.get_cluster("dev-cluster")
    assert "app-frontend" in c.workloads


def test_deploy_duplicate_workload_raises(governance):
    governance.deploy_workload("dev-cluster", "app-api")
    with pytest.raises(ValueError, match="already deployed"):
        governance.deploy_workload("dev-cluster", "app-api")


def test_deploy_to_maintenance_cluster_raises(governance):
    governance.get_cluster("dev-cluster").set_maintenance()
    with pytest.raises(ValueError, match="maintenance"):
        governance.deploy_workload("dev-cluster", "new-app")


def test_deploy_to_down_cluster_raises(governance):
    governance.get_cluster("dev-cluster").status = ClusterStatus.DOWN
    with pytest.raises(ValueError, match="down"):
        governance.deploy_workload("dev-cluster", "new-app")


def test_migrate_workload(governance):
    governance.deploy_workload("dev-cluster", "migrate-app")
    governance.migrate_workload("migrate-app", "dev-cluster", "staging-cluster")
    assert "migrate-app" not in governance.get_cluster("dev-cluster").workloads
    assert "migrate-app" in governance.get_cluster("staging-cluster").workloads


def test_migrate_nonexistent_workload_raises(governance):
    with pytest.raises(KeyError, match="not on"):
        governance.migrate_workload("ghost-app", "dev-cluster", "staging-cluster")


# --- Health checks ---
def test_needs_health_check_new_cluster(governance):
    assert governance.get_cluster("dev-cluster").needs_health_check()


def test_health_check_after_set_healthy(governance):
    c = governance.get_cluster("dev-cluster")
    c.set_healthy()
    assert not c.needs_health_check(max_age_hours=24)


def test_stale_health_check():
    c = OCPVEnvironment(cluster_name="old", environment="dev", nodes=3)
    c.last_health_check = datetime.now() - timedelta(hours=25)
    assert c.needs_health_check(max_age_hours=24)


# --- Ansible playbooks ---
def test_create_playbook(governance):
    pb = governance.create_playbook("pb-001", "Setup Monitoring", "monitoring_setup",
                                    target_hosts=["dev-cluster"])
    assert pb.playbook_id == "pb-001"
    assert pb.status == PlaybookStatus.PENDING


def test_invalid_playbook_category_raises(governance):
    with pytest.raises(ValueError, match="Invalid category"):
        governance.create_playbook("pb-bad", "Bad Cat", "nonexistent_category")


def test_execute_playbook_success(governance):
    governance.create_playbook("pb-exec", "Patching", "patching")
    pb = governance.execute_playbook("pb-exec", ok=10, changed=3, failed=0)
    assert pb.status == PlaybookStatus.COMPLETED
    assert pb.result_summary == "ok=10 changed=3 failed=0"


def test_execute_playbook_failure(governance):
    governance.create_playbook("pb-fail", "Security", "security_hardening")
    pb = governance.execute_playbook("pb-fail", ok=8, changed=1, failed=2)
    assert pb.status == PlaybookStatus.FAILED


def test_playbook_duration():
    pb = AnsiblePlaybook(playbook_id="t", name="t", category="provisioning")
    pb.start()
    pb.complete(5, 2, 0)
    assert pb.duration_seconds is not None
    assert pb.duration_seconds >= 0


# --- Compliance ---
def test_run_compliance_scan(governance):
    scan = governance.run_compliance_scan(
        "scan-001", "prod-cluster", ComplianceStandard.CIS_BENCHMARK, 100, 95
    )
    assert scan.compliance_pct == 95.0
    assert not scan.is_compliant


def test_compliant_scan(governance):
    scan = governance.run_compliance_scan(
        "scan-ok", "dev-cluster", ComplianceStandard.SOC2, 50, 50
    )
    assert scan.is_compliant
    assert scan.status == ComplianceStatus.COMPLIANT


def test_non_compliant_clusters(governance):
    governance.run_compliance_scan("s1", "prod-cluster", ComplianceStandard.CIS_BENCHMARK, 100, 90)
    governance.run_compliance_scan("s2", "dev-cluster", ComplianceStandard.SOC2, 50, 50)
    nc = governance.get_non_compliant_clusters()
    assert "prod-cluster" in nc
    assert "dev-cluster" not in nc


def test_cluster_compliance_latest(governance):
    governance.run_compliance_scan("s-old", "dev-cluster", ComplianceStandard.CIS_BENCHMARK, 100, 80)
    governance.run_compliance_scan("s-new", "dev-cluster", ComplianceStandard.CIS_BENCHMARK, 100, 100)
    compliance = governance.get_cluster_compliance("dev-cluster")
    assert compliance["cis_benchmark"].scan_id == "s-new"


# --- Reports ---
def test_platform_health(governance):
    h = governance.get_platform_health()
    assert h["total_clusters"] == 3
    assert h["ocpv_enabled_clusters"] == 3


def test_ansible_stats(governance):
    governance.create_playbook("pb-s1", "P1", "provisioning")
    governance.execute_playbook("pb-s1", ok=5, changed=1, failed=0)
    stats = governance.get_ansible_stats()
    assert stats["total_playbooks"] == 1
    assert stats["success_rate"] == 100.0


def test_governance_report(governance):
    r = governance.get_governance_report()
    assert "platform_health" in r
    assert "ansible_stats" in r
    assert "compliance" in r
