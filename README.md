# KBC DevOps Tech Lead POC

A proof-of-concept demonstrating DevOps Engineering Tech Lead capabilities for KBC Technologies UK LTD.

## Overview

This project showcases three core pillars of a DevOps Tech Lead role:

1. **DevOps Team Platform** — Team management, mentoring tracking, skill assessments, and capacity planning
2. **CI/CD Strategy Engine** — Pipeline governance, security gate enforcement, release management, and deployment strategy
3. **Platform Governance** — OpenShift/OCPV environment management, Ansible playbook orchestration, compliance auditing, and infrastructure standards

## Project Structure

```
kbc-devops-tech-lead-poc/
├── README.md
├── requirements.txt
├── config/
│   ├── team_config.yaml
│   ├── pipeline_config.yaml
│   └── platform_config.yaml
├── src/
│   ├── __init__.py
│   ├── devops_team_platform.py
│   ├── cicd_strategy_engine.py
│   └── platform_governance.py
└── tests/
    ├── __init__.py
    ├── test_devops_team_platform.py
    ├── test_cicd_strategy_engine.py
    └── test_platform_governance.py
```

## Key Technologies

- **Container Platforms:** OpenShift, OCPV, Kubernetes, Docker, Helm
- **Automation:** Ansible, Ansible Tower, Python, Bash
- **CI/CD:** Jenkins, GitLab CI, GitHub Actions, ArgoCD
- **IaC:** Terraform, Infrastructure as Code
- **Monitoring:** Prometheus, Grafana, ELK Stack
- **OS:** Linux (RHEL, CentOS, Ubuntu)

## Running Tests

```bash
pip install -r requirements.txt
pytest tests/ -v -p no:asyncio
```

## Author

Sai Kiran Goud Variganti — [GitHub](https://github.com/saikirangvariganti)
