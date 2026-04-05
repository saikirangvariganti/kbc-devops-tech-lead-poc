"""
CI/CD Strategy Engine — pipeline governance, security gates, deployment strategy,
release management, and rollback orchestration.

Demonstrates Tech Lead CI/CD responsibilities: designing pipeline architectures,
enforcing security and quality gates, managing deployment strategies.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
import yaml


class Environment(Enum):
    DEV = "dev"
    STAGING = "staging"
    UAT = "uat"
    PRODUCTION = "production"


class GateType(Enum):
    SECURITY = "security"
    QUALITY = "quality"


class GateStatus(Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class DeploymentStrategy(Enum):
    ROLLING = "rolling"
    BLUE_GREEN = "blue_green"
    CANARY = "canary"


class PipelineStatus(Enum):
    CREATED = "created"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class Gate:
    name: str
    gate_type: GateType
    status: GateStatus = GateStatus.PENDING
    result_details: str = ""
    executed_at: Optional[datetime] = None

    def execute(self, passed: bool, details: str = "") -> None:
        self.status = GateStatus.PASSED if passed else GateStatus.FAILED
        self.result_details = details
        self.executed_at = datetime.now()

    def skip(self, reason: str = "") -> None:
        self.status = GateStatus.SKIPPED
        self.result_details = reason
        self.executed_at = datetime.now()


@dataclass
class DeploymentRecord:
    deployment_id: str
    pipeline_id: str
    environment: Environment
    strategy: DeploymentStrategy
    version: str
    deployed_at: datetime
    success: bool = True
    rollback_of: Optional[str] = None

    @property
    def is_rollback(self) -> bool:
        return self.rollback_of is not None


@dataclass
class Pipeline:
    pipeline_id: str
    service_name: str
    version: str
    target_environment: Environment
    strategy: DeploymentStrategy = DeploymentStrategy.ROLLING
    status: PipelineStatus = PipelineStatus.CREATED
    gates: List[Gate] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None

    def all_gates_passed(self) -> bool:
        return all(
            g.status in (GateStatus.PASSED, GateStatus.SKIPPED)
            for g in self.gates
        )

    def any_gate_failed(self) -> bool:
        return any(g.status == GateStatus.FAILED for g in self.gates)

    def get_failed_gates(self) -> List[Gate]:
        return [g for g in self.gates if g.status == GateStatus.FAILED]

    def get_pending_gates(self) -> List[Gate]:
        return [g for g in self.gates if g.status == GateStatus.PENDING]


class CICDStrategyEngine:
    def __init__(self, config_path: Optional[str] = None):
        self.pipelines: Dict[str, Pipeline] = {}
        self.deployments: List[DeploymentRecord] = []
        self.config: dict = {}
        if config_path:
            self.load_config(config_path)

    def load_config(self, config_path: str) -> dict:
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        return self.config

    def create_pipeline(
        self, pipeline_id: str, service_name: str, version: str,
        target_env: Environment,
        strategy: DeploymentStrategy = DeploymentStrategy.ROLLING,
    ) -> Pipeline:
        if pipeline_id in self.pipelines:
            raise ValueError(f"Pipeline {pipeline_id} already exists")

        pipeline = Pipeline(
            pipeline_id=pipeline_id,
            service_name=service_name,
            version=version,
            target_environment=target_env,
            strategy=strategy,
        )

        security_gates = self.config.get("pipelines", {}).get("security_gates", [])
        quality_gates = self.config.get("pipelines", {}).get("quality_gates", [])

        for gate_name in security_gates:
            pipeline.gates.append(Gate(name=gate_name, gate_type=GateType.SECURITY))
        for gate_name in quality_gates:
            pipeline.gates.append(Gate(name=gate_name, gate_type=GateType.QUALITY))

        self.pipelines[pipeline_id] = pipeline
        return pipeline

    def run_gate(self, pipeline_id: str, gate_name: str, passed: bool, details: str = "") -> Gate:
        pipeline = self._get_pipeline(pipeline_id)
        gate = self._find_gate(pipeline, gate_name)
        gate.execute(passed, details)

        if gate.status == GateStatus.FAILED:
            pipeline.status = PipelineStatus.FAILED
            pipeline.completed_at = datetime.now()

        return gate

    def skip_gate(self, pipeline_id: str, gate_name: str, reason: str = "") -> Gate:
        pipeline = self._get_pipeline(pipeline_id)
        gate = self._find_gate(pipeline, gate_name)
        gate.skip(reason)
        return gate

    def run_all_gates(self, pipeline_id: str, results: Dict[str, bool]) -> Pipeline:
        pipeline = self._get_pipeline(pipeline_id)
        pipeline.status = PipelineStatus.RUNNING

        for gate in pipeline.gates:
            if gate.name in results:
                gate.execute(results[gate.name])
                if gate.status == GateStatus.FAILED:
                    pipeline.status = PipelineStatus.FAILED
                    pipeline.completed_at = datetime.now()
                    return pipeline

        if pipeline.all_gates_passed():
            pipeline.status = PipelineStatus.PASSED
        return pipeline

    def check_approval_required(self, environment: Environment) -> bool:
        approvals = self.config.get("pipelines", {}).get("approval_required", {})
        return approvals.get(environment.value, False)

    def deploy(self, pipeline_id: str, deployment_id: str) -> DeploymentRecord:
        pipeline = self._get_pipeline(pipeline_id)

        if not pipeline.all_gates_passed():
            raise ValueError(f"Pipeline {pipeline_id} has pending or failed gates")

        if self.check_approval_required(pipeline.target_environment):
            if pipeline.status != PipelineStatus.PASSED:
                raise ValueError(
                    f"Approval required for {pipeline.target_environment.value} "
                    f"but pipeline not fully passed"
                )

        record = DeploymentRecord(
            deployment_id=deployment_id,
            pipeline_id=pipeline_id,
            environment=pipeline.target_environment,
            strategy=pipeline.strategy,
            version=pipeline.version,
            deployed_at=datetime.now(),
            success=True,
        )
        self.deployments.append(record)
        pipeline.completed_at = datetime.now()
        return record

    def rollback(self, deployment_id: str, rollback_id: str, target_version: str) -> DeploymentRecord:
        original = self._find_deployment(deployment_id)
        rollback_config = self.config.get("pipelines", {}).get("rollback", {})

        if not rollback_config.get("enabled", True):
            raise ValueError("Rollback is disabled")

        max_versions = rollback_config.get("max_rollback_versions", 3)
        env_deployments = [
            d for d in self.deployments
            if d.environment == original.environment and d.success and not d.is_rollback
        ]
        available_versions = list({d.version for d in env_deployments})[-max_versions:]
        if target_version not in available_versions and len(available_versions) >= max_versions:
            raise ValueError(
                f"Target version {target_version} not in rollback window "
                f"(last {max_versions} versions)"
            )

        record = DeploymentRecord(
            deployment_id=rollback_id,
            pipeline_id=original.pipeline_id,
            environment=original.environment,
            strategy=original.strategy,
            version=target_version,
            deployed_at=datetime.now(),
            success=True,
            rollback_of=deployment_id,
        )
        self.deployments.append(record)
        return record

    def get_deployment_history(
        self, environment: Optional[Environment] = None
    ) -> List[DeploymentRecord]:
        if environment:
            return [d for d in self.deployments if d.environment == environment]
        return list(self.deployments)

    def get_deployment_metrics(self) -> Dict:
        if not self.deployments:
            return {
                "total_deployments": 0,
                "successful": 0,
                "failed": 0,
                "rollbacks": 0,
                "success_rate": 0,
            }
        total = len(self.deployments)
        successful = sum(1 for d in self.deployments if d.success and not d.is_rollback)
        failed = sum(1 for d in self.deployments if not d.success)
        rollbacks = sum(1 for d in self.deployments if d.is_rollback)
        non_rollback = total - rollbacks
        return {
            "total_deployments": total,
            "successful": successful,
            "failed": failed,
            "rollbacks": rollbacks,
            "success_rate": round(successful / non_rollback * 100, 1) if non_rollback > 0 else 0,
        }

    def get_pipeline_summary(self) -> Dict:
        total = len(self.pipelines)
        by_status = {}
        for p in self.pipelines.values():
            status = p.status.value
            by_status[status] = by_status.get(status, 0) + 1
        return {
            "total_pipelines": total,
            "by_status": by_status,
            "by_environment": {
                env.value: sum(
                    1 for p in self.pipelines.values()
                    if p.target_environment == env
                )
                for env in Environment
            },
        }

    def validate_pipeline_config(self) -> Dict[str, bool]:
        cfg = self.config.get("pipelines", {})
        return {
            "has_environments": bool(cfg.get("environments")),
            "has_security_gates": bool(cfg.get("security_gates")),
            "has_quality_gates": bool(cfg.get("quality_gates")),
            "has_deployment_strategies": bool(cfg.get("deployment_strategies")),
            "has_approval_config": bool(cfg.get("approval_required")),
            "has_rollback_config": bool(cfg.get("rollback")),
            "production_approval_enabled": cfg.get("approval_required", {}).get("production", False),
            "rollback_enabled": cfg.get("rollback", {}).get("enabled", False),
        }

    def _get_pipeline(self, pipeline_id: str) -> Pipeline:
        if pipeline_id not in self.pipelines:
            raise KeyError(f"Pipeline {pipeline_id} not found")
        return self.pipelines[pipeline_id]

    def _find_gate(self, pipeline: Pipeline, gate_name: str) -> Gate:
        for gate in pipeline.gates:
            if gate.name == gate_name:
                return gate
        raise KeyError(f"Gate {gate_name} not found in pipeline {pipeline.pipeline_id}")

    def _find_deployment(self, deployment_id: str) -> DeploymentRecord:
        for d in self.deployments:
            if d.deployment_id == deployment_id:
                return d
        raise KeyError(f"Deployment {deployment_id} not found")
