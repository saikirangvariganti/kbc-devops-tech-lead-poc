"""Tests for DevOps Team Platform — team management, mentoring, skills, capacity."""
import os
import pytest
from datetime import datetime, timedelta

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.devops_team_platform import (
    DevOpsTeamPlatform, TeamMember, Role, SkillLevel, SkillAssessment,
    MentoringSession,
)

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "team_config.yaml")


@pytest.fixture
def platform():
    p = DevOpsTeamPlatform(config_path=CONFIG_PATH)
    return p


@pytest.fixture
def sample_member():
    return TeamMember(member_id="eng-001", name="Alice", role=Role.SENIOR_DEVOPS_ENGINEER)


@pytest.fixture
def populated_platform(platform):
    m1 = TeamMember(member_id="eng-001", name="Alice", role=Role.SENIOR_DEVOPS_ENGINEER)
    m1.assess_skill("openshift", SkillLevel.EXPERT)
    m1.assess_skill("ansible", SkillLevel.ADVANCED)
    m1.assess_skill("python", SkillLevel.ADVANCED)

    m2 = TeamMember(member_id="eng-002", name="Bob", role=Role.DEVOPS_ENGINEER)
    m2.assess_skill("openshift", SkillLevel.INTERMEDIATE)
    m2.assess_skill("linux", SkillLevel.ADVANCED)

    m3 = TeamMember(member_id="eng-003", name="Charlie", role=Role.JUNIOR_DEVOPS_ENGINEER)
    m3.assess_skill("linux", SkillLevel.BEGINNER)

    platform.add_member(m1)
    platform.add_member(m2)
    platform.add_member(m3)
    return platform


# --- Config loading ---
def test_load_config(platform):
    assert "team" in platform.config
    assert platform.config["team"]["name"] == "KBC DevOps Engineering"


def test_config_has_skill_domains(platform):
    domains = platform.config["team"]["skill_domains"]
    assert "openshift" in domains
    assert "ansible" in domains
    assert "python" in domains


# --- Member management ---
def test_add_member(platform, sample_member):
    platform.add_member(sample_member)
    assert "eng-001" in platform.members


def test_add_duplicate_member_raises(platform, sample_member):
    platform.add_member(sample_member)
    with pytest.raises(ValueError, match="already exists"):
        platform.add_member(sample_member)


def test_remove_member(platform, sample_member):
    platform.add_member(sample_member)
    platform.remove_member("eng-001")
    assert not platform.members["eng-001"].active


def test_remove_nonexistent_raises(platform):
    with pytest.raises(KeyError):
        platform.remove_member("no-such-id")


def test_get_member(platform, sample_member):
    platform.add_member(sample_member)
    m = platform.get_member("eng-001")
    assert m.name == "Alice"


def test_get_active_members(populated_platform):
    active = populated_platform.get_active_members()
    assert len(active) == 3


def test_max_capacity_enforced(platform):
    for i in range(10):
        platform.add_member(TeamMember(member_id=f"m-{i}", name=f"M{i}", role=Role.DEVOPS_ENGINEER))
    with pytest.raises(ValueError, match="max capacity"):
        platform.add_member(TeamMember(member_id="m-extra", name="Extra", role=Role.DEVOPS_ENGINEER))


# --- Skill assessments ---
def test_assess_skill(sample_member):
    a = sample_member.assess_skill("openshift", SkillLevel.EXPERT, "Strong")
    assert a.level == SkillLevel.EXPERT
    assert sample_member.get_skill_level("openshift") == SkillLevel.EXPERT


def test_get_skill_level_none(sample_member):
    assert sample_member.get_skill_level("unknown") is None


def test_skill_gaps(sample_member):
    sample_member.assess_skill("openshift", SkillLevel.EXPERT)
    gaps = sample_member.get_skill_gaps(["openshift", "ansible", "python"])
    assert "ansible" in gaps
    assert "python" in gaps
    assert "openshift" not in gaps


def test_stale_assessment():
    a = SkillAssessment(domain="linux", level=SkillLevel.INTERMEDIATE,
                        assessed_date=datetime.now() - timedelta(days=100))
    assert a.is_stale(max_age_days=90)


def test_fresh_assessment():
    a = SkillAssessment(domain="linux", level=SkillLevel.INTERMEDIATE,
                        assessed_date=datetime.now())
    assert not a.is_stale(max_age_days=90)


# --- Skill matrix ---
def test_team_skill_matrix(populated_platform):
    matrix = populated_platform.get_team_skill_matrix()
    assert "eng-001" in matrix
    assert matrix["eng-001"]["openshift"] == SkillLevel.EXPERT


def test_identify_skill_gaps(populated_platform):
    gaps = populated_platform.identify_skill_gaps()
    assert "eng-003" in gaps
    assert "linux" in gaps["eng-003"]  # beginner level


# --- Mentoring ---
def test_schedule_mentoring(populated_platform):
    session = populated_platform.schedule_mentoring(
        mentor_id="eng-001", mentee_id="eng-003", topic="openshift",
        scheduled_date=datetime.now() + timedelta(days=1),
    )
    assert session.mentor_id == "eng-001"
    assert not session.completed


def test_mentoring_unqualified_mentor_raises(populated_platform):
    with pytest.raises(ValueError, match="not qualified"):
        populated_platform.schedule_mentoring(
            mentor_id="eng-003", mentee_id="eng-002", topic="openshift",
            scheduled_date=datetime.now() + timedelta(days=1),
        )


def test_mentoring_max_sessions_per_week(populated_platform):
    # Pick a known Monday far in the future to avoid week-boundary issues
    monday = datetime(2030, 1, 7, 9, 0, 0)  # 2030-01-07 is a Monday
    for i in range(3):
        populated_platform.schedule_mentoring(
            "eng-001", "eng-003", "openshift",
            scheduled_date=monday + timedelta(hours=i),
        )
    with pytest.raises(ValueError, match="max sessions"):
        populated_platform.schedule_mentoring(
            "eng-001", "eng-003", "openshift",
            scheduled_date=monday + timedelta(hours=4),
        )


def test_mark_session_completed():
    s = MentoringSession(mentor_id="a", mentee_id="b", topic="ansible",
                         scheduled_date=datetime.now())
    s.mark_completed("Good session")
    assert s.completed
    assert s.feedback == "Good session"


def test_mentoring_stats(populated_platform):
    populated_platform.schedule_mentoring(
        "eng-001", "eng-003", "openshift",
        scheduled_date=datetime.now() + timedelta(days=1),
    )
    stats = populated_platform.get_mentoring_stats("eng-001")
    assert stats["sessions_as_mentor"] == 1


# --- Capacity ---
def test_sprint_capacity(populated_platform):
    cap = populated_platform.calculate_sprint_capacity()
    assert "eng-001" in cap
    assert cap["eng-001"] > 0


def test_capacity_reduced_by_mentoring(populated_platform):
    base_cap = populated_platform.calculate_sprint_capacity()["eng-001"]
    populated_platform.schedule_mentoring(
        "eng-001", "eng-003", "openshift",
        scheduled_date=datetime.now() + timedelta(days=1),
    )
    new_cap = populated_platform.calculate_sprint_capacity()["eng-001"]
    assert new_cap < base_cap


# --- Summary and reports ---
def test_team_summary(populated_platform):
    summary = populated_platform.get_team_summary()
    assert summary["team_size"] == 3
    assert summary["mentoring_sessions_total"] == 0


def test_skill_report(populated_platform):
    report = populated_platform.generate_skill_report()
    assert "skill_matrix" in report
    assert "domain_coverage" in report
    assert "gaps" in report
    assert report["domain_coverage"]["openshift"]["members_qualified"] == 2
