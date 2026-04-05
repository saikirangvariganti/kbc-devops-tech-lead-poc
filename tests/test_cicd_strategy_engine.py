"""Tests for CI/CD Strategy Engine — pipelines, gates, deployments, rollbacks."""
import os
import pytest

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.cicd_strategy_engine import (
    CICDStrategyEngine, Pipeline, Gate, GateType, GateStatus,
    Environment, DeploymentStrategy, PipelineStatus,
)

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "pipeline_config.yaml")


@pytest.fixture
def engine():
    return CICDStrategyEngine(config_path=CONFIG_PATH)


@pytest.fixture
def pipeline_with_gates(engine):
    p = engine.create_pipeline("p-001", "auth-service", "1.0.0", Environment.DEV)
    return p


@pytest.fixture
def passed_pipeline(engine):
    p = engine.create_pipeline("p-pass", "api-svc", "2.0.0", Environment.DEV)
    results = {g.name: True for g in p.gates}
    engine.run_all_gates("p-pass", results)
    return p


# --- Config ---
def test_load_config(engine):
    assert "pipelines" in engine.config


def test_validate_config(engine):
    v = engine.validate_pipeline_config()
    assert v["has_security_gates"]
    assert v["has_quality_gates"]
    assert v["production_approval_enabled"]
    assert v["rollback_enabled"]


# --- Pipeline creation ---
def test_create_pipeline(engine):
    p = engine.create_pipeline("p-001", "svc-a", "1.0.0", Environment.DEV)
    assert p.pipeline_id == "p-001"
    assert p.status == PipelineStatus.CREATED


def test_pipeline_has_gates(pipeline_with_gates):
    assert len(pipeline_with_gates.gates) > 0
    gate_types = {g.gate_type for g in pipeline_with_gates.gates}
    assert GateType.SECURITY in gate_types
    assert GateType.QUALITY in gate_types


def test_duplicate_pipeline_raises(engine):
    engine.create_pipeline("p-dup", "svc", "1.0.0", Environment.DEV)
    with pytest.raises(ValueError, match="already exists"):
        engine.create_pipeline("p-dup", "svc", "1.0.0", Environment.DEV)


# --- Gate execution ---
def test_run_gate_pass(engine, pipeline_with_gates):
    gate = engine.run_gate("p-001", "sast", True, "No issues")
    assert gate.status == GateStatus.PASSED


def test_run_gate_fail(engine, pipeline_with_gates):
    gate = engine.run_gate("p-001", "sast", False, "Critical vuln found")
    assert gate.status == GateStatus.FAILED
    p = engine.pipelines["p-001"]
    assert p.status == PipelineStatus.FAILED


def test_skip_gate(engine, pipeline_with_gates):
    gate = engine.skip_gate("p-001", "dast", "Not applicable for dev")
    assert gate.status == GateStatus.SKIPPED


def test_run_all_gates_pass(engine):
    p = engine.create_pipeline("p-all", "svc", "1.0.0", Environment.DEV)
    results = {g.name: True for g in p.gates}
    engine.run_all_gates("p-all", results)
    assert p.all_gates_passed()
    assert p.status == PipelineStatus.PASSED


def test_run_all_gates_partial_fail(engine):
    p = engine.create_pipeline("p-fail", "svc", "1.0.0", Environment.DEV)
    results = {g.name: True for g in p.gates}
    first_gate = p.gates[0].name
    results[first_gate] = False
    engine.run_all_gates("p-fail", results)
    assert p.any_gate_failed()
    assert p.status == PipelineStatus.FAILED


def test_get_failed_gates(engine):
    p = engine.create_pipeline("p-fg", "svc", "1.0.0", Environment.DEV)
    engine.run_gate("p-fg", "sast", False)
    failed = p.get_failed_gates()
    assert len(failed) == 1
    assert failed[0].name == "sast"


def test_get_pending_gates(pipeline_with_gates):
    pending = pipeline_with_gates.get_pending_gates()
    assert len(pending) == len(pipeline_with_gates.gates)


# --- Approval ---
def test_approval_required_production(engine):
    assert engine.check_approval_required(Environment.PRODUCTION) is True


def test_approval_not_required_dev(engine):
    assert engine.check_approval_required(Environment.DEV) is False


# --- Deployment ---
def test_deploy_success(engine, passed_pipeline):
    record = engine.deploy("p-pass", "d-001")
    assert record.success
    assert record.version == "2.0.0"


def test_deploy_fails_without_gates(engine):
    engine.create_pipeline("p-ng", "svc", "1.0.0", Environment.DEV)
    with pytest.raises(ValueError, match="pending or failed"):
        engine.deploy("p-ng", "d-err")


def test_deployment_history(engine, passed_pipeline):
    engine.deploy("p-pass", "d-hist")
    history = engine.get_deployment_history(Environment.DEV)
    assert len(history) == 1


# --- Rollback ---
def test_rollback(engine, passed_pipeline):
    engine.deploy("p-pass", "d-rb1")
    rb = engine.rollback("d-rb1", "rb-001", "2.0.0")
    assert rb.is_rollback
    assert rb.rollback_of == "d-rb1"


def test_rollback_disabled(engine, passed_pipeline):
    engine.deploy("p-pass", "d-rd")
    engine.config["pipelines"]["rollback"]["enabled"] = False
    with pytest.raises(ValueError, match="disabled"):
        engine.rollback("d-rd", "rb-dis", "2.0.0")


# --- Metrics ---
def test_deployment_metrics_empty(engine):
    m = engine.get_deployment_metrics()
    assert m["total_deployments"] == 0


def test_deployment_metrics_with_data(engine, passed_pipeline):
    engine.deploy("p-pass", "d-m1")
    m = engine.get_deployment_metrics()
    assert m["total_deployments"] == 1
    assert m["success_rate"] == 100.0


def test_pipeline_summary(engine, passed_pipeline):
    s = engine.get_pipeline_summary()
    assert s["total_pipelines"] == 1
    assert s["by_environment"]["dev"] == 1


# --- Edge cases ---
def test_nonexistent_pipeline_raises(engine):
    with pytest.raises(KeyError):
        engine.run_gate("no-pipeline", "sast", True)


def test_nonexistent_gate_raises(engine, pipeline_with_gates):
    with pytest.raises(KeyError, match="not found"):
        engine.run_gate("p-001", "nonexistent-gate", True)
