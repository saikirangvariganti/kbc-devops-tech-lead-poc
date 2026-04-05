"""
DevOps Team Platform — team management, mentoring, skill assessment, capacity planning.

Demonstrates Tech Lead responsibilities: building teams, tracking skill growth,
managing mentoring programmes, and planning sprint capacity.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional
import yaml


class SkillLevel(Enum):
    BEGINNER = 1
    INTERMEDIATE = 2
    ADVANCED = 3
    EXPERT = 4


class Role(Enum):
    JUNIOR_DEVOPS_ENGINEER = "junior_devops_engineer"
    DEVOPS_ENGINEER = "devops_engineer"
    SENIOR_DEVOPS_ENGINEER = "senior_devops_engineer"
    PLATFORM_ENGINEER = "platform_engineer"
    SRE_ENGINEER = "sre_engineer"


@dataclass
class SkillAssessment:
    domain: str
    level: SkillLevel
    assessed_date: datetime
    notes: str = ""

    def is_stale(self, max_age_days: int = 90) -> bool:
        return (datetime.now() - self.assessed_date).days > max_age_days


@dataclass
class MentoringSession:
    mentor_id: str
    mentee_id: str
    topic: str
    scheduled_date: datetime
    duration_minutes: int = 60
    completed: bool = False
    feedback: str = ""

    def mark_completed(self, feedback: str = "") -> None:
        self.completed = True
        self.feedback = feedback


@dataclass
class TeamMember:
    member_id: str
    name: str
    role: Role
    skills: Dict[str, SkillAssessment] = field(default_factory=dict)
    capacity_hours_per_sprint: float = 80.0
    active: bool = True

    def assess_skill(self, domain: str, level: SkillLevel, notes: str = "") -> SkillAssessment:
        assessment = SkillAssessment(
            domain=domain,
            level=level,
            assessed_date=datetime.now(),
            notes=notes,
        )
        self.skills[domain] = assessment
        return assessment

    def get_skill_level(self, domain: str) -> Optional[SkillLevel]:
        if domain in self.skills:
            return self.skills[domain].level
        return None

    def get_skill_gaps(self, required_domains: List[str]) -> List[str]:
        return [d for d in required_domains if d not in self.skills or
                self.skills[d].level.value < SkillLevel.INTERMEDIATE.value]

    def get_stale_assessments(self, max_age_days: int = 90) -> List[str]:
        return [d for d, a in self.skills.items() if a.is_stale(max_age_days)]


class DevOpsTeamPlatform:
    def __init__(self, config_path: Optional[str] = None):
        self.members: Dict[str, TeamMember] = {}
        self.mentoring_sessions: List[MentoringSession] = []
        self.config: dict = {}
        if config_path:
            self.load_config(config_path)

    def load_config(self, config_path: str) -> dict:
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        return self.config

    def add_member(self, member: TeamMember) -> TeamMember:
        max_size = self.config.get("team", {}).get("max_size", 10)
        active_count = sum(1 for m in self.members.values() if m.active)
        if active_count >= max_size:
            raise ValueError(f"Team at max capacity ({max_size})")
        if member.member_id in self.members:
            raise ValueError(f"Member {member.member_id} already exists")
        self.members[member.member_id] = member
        return member

    def remove_member(self, member_id: str) -> None:
        if member_id not in self.members:
            raise KeyError(f"Member {member_id} not found")
        self.members[member_id].active = False

    def get_member(self, member_id: str) -> TeamMember:
        if member_id not in self.members:
            raise KeyError(f"Member {member_id} not found")
        return self.members[member_id]

    def get_active_members(self) -> List[TeamMember]:
        return [m for m in self.members.values() if m.active]

    def get_team_skill_matrix(self) -> Dict[str, Dict[str, Optional[SkillLevel]]]:
        domains = self.config.get("team", {}).get("skill_domains", [])
        matrix = {}
        for member in self.get_active_members():
            matrix[member.member_id] = {
                d: member.get_skill_level(d) for d in domains
            }
        return matrix

    def identify_skill_gaps(self) -> Dict[str, List[str]]:
        domains = self.config.get("team", {}).get("skill_domains", [])
        gaps = {}
        for member in self.get_active_members():
            member_gaps = member.get_skill_gaps(domains)
            if member_gaps:
                gaps[member.member_id] = member_gaps
        return gaps

    def schedule_mentoring(
        self, mentor_id: str, mentee_id: str, topic: str,
        scheduled_date: datetime, duration_minutes: int = 60
    ) -> MentoringSession:
        if mentor_id not in self.members:
            raise KeyError(f"Mentor {mentor_id} not found")
        if mentee_id not in self.members:
            raise KeyError(f"Mentee {mentee_id} not found")
        mentor = self.members[mentor_id]
        if mentor.get_skill_level(topic) is None or \
           mentor.get_skill_level(topic).value < SkillLevel.ADVANCED.value:
            raise ValueError(f"Mentor {mentor_id} not qualified for {topic}")

        max_per_week = self.config.get("team", {}).get("mentoring", {}).get("max_sessions_per_week", 3)
        week_start = (scheduled_date - timedelta(days=scheduled_date.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        week_end = week_start + timedelta(days=7)
        week_sessions = [
            s for s in self.mentoring_sessions
            if s.mentor_id == mentor_id
            and week_start <= s.scheduled_date < week_end
        ]
        if len(week_sessions) >= max_per_week:
            raise ValueError(f"Mentor {mentor_id} at max sessions for that week ({max_per_week})")

        session = MentoringSession(
            mentor_id=mentor_id,
            mentee_id=mentee_id,
            topic=topic,
            scheduled_date=scheduled_date,
            duration_minutes=duration_minutes,
        )
        self.mentoring_sessions.append(session)
        return session

    def get_mentoring_stats(self, member_id: str) -> Dict[str, int]:
        as_mentor = [s for s in self.mentoring_sessions if s.mentor_id == member_id]
        as_mentee = [s for s in self.mentoring_sessions if s.mentee_id == member_id]
        return {
            "sessions_as_mentor": len(as_mentor),
            "sessions_as_mentee": len(as_mentee),
            "completed_as_mentor": sum(1 for s in as_mentor if s.completed),
            "completed_as_mentee": sum(1 for s in as_mentee if s.completed),
        }

    def calculate_sprint_capacity(self) -> Dict[str, float]:
        buffer_pct = self.config.get("team", {}).get("capacity", {}).get("buffer_pct", 20)
        result = {}
        for member in self.get_active_members():
            mentoring_hours = sum(
                s.duration_minutes / 60
                for s in self.mentoring_sessions
                if (s.mentor_id == member.member_id or s.mentee_id == member.member_id)
                and not s.completed
            )
            available = member.capacity_hours_per_sprint - mentoring_hours
            buffered = available * (1 - buffer_pct / 100)
            result[member.member_id] = max(0, round(buffered, 1))
        return result

    def get_team_summary(self) -> Dict:
        active = self.get_active_members()
        total_sessions = len(self.mentoring_sessions)
        completed_sessions = sum(1 for s in self.mentoring_sessions if s.completed)
        return {
            "team_size": len(active),
            "total_members": len(self.members),
            "roles": {r.value: sum(1 for m in active if m.role == r) for r in Role},
            "mentoring_sessions_total": total_sessions,
            "mentoring_sessions_completed": completed_sessions,
            "mentoring_completion_rate": (
                round(completed_sessions / total_sessions * 100, 1)
                if total_sessions > 0 else 0
            ),
        }

    def generate_skill_report(self) -> Dict:
        matrix = self.get_team_skill_matrix()
        domains = self.config.get("team", {}).get("skill_domains", [])
        domain_coverage = {}
        for domain in domains:
            members_with_skill = sum(
                1 for mid, skills in matrix.items()
                if skills.get(domain) is not None
                and skills[domain].value >= SkillLevel.INTERMEDIATE.value
            )
            total = len(matrix)
            domain_coverage[domain] = {
                "coverage_pct": round(members_with_skill / total * 100, 1) if total > 0 else 0,
                "members_qualified": members_with_skill,
                "total_members": total,
            }
        return {
            "skill_matrix": {
                mid: {d: (l.name if l else "NOT_ASSESSED") for d, l in skills.items()}
                for mid, skills in matrix.items()
            },
            "domain_coverage": domain_coverage,
            "gaps": self.identify_skill_gaps(),
        }
