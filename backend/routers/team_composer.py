import datetime
from typing import Dict, Any, List, Set
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user
from models import (
    User,
    VolunteerProfile,
    Mission,
    MissionRole,
    Application,
    MissionTeam,
    TeamMember,
)
import schemas
from matching import calculate_match_score
from validators import check_volunteer_schedule_conflict
from team_composer import compose_smart_team, _volunteer_to_dict, _mission_to_dict
from reliability_service import calculate_volunteer_reliability

router = APIRouter(prefix="/api/missions", tags=["Smart Team Composer"])


def _get_owned_mission(mission_id: int, current_user: User, db: Session) -> Mission:
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to manage this mission.")
    return mission


def _eligible_candidates_by_role(mission: Mission, db: Session) -> Dict[int, List[Dict[str, Any]]]:
    volunteers = db.query(VolunteerProfile).all()
    m_dict = _mission_to_dict(mission)
    result: Dict[int, List[Dict[str, Any]]] = {}

    for role in mission.roles:
        r_dict = {
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "beginner_friendly": bool(role.beginner_friendly),
        }
        eligible_list = []
        for v in volunteers:
            if not getattr(v.user, "is_active", True):
                continue
            v_dict = _volunteer_to_dict(v)
            score_data = calculate_match_score(v_dict, m_dict, r_dict)
            if not score_data["is_eligible"]:
                continue
            conflict = check_volunteer_schedule_conflict(db, v.id, mission, target_role_id=role.id)
            if conflict:
                continue
            eligible_list.append({
                "volunteer_id": v.id,
                "volunteer_name": v.name,
                "experience_level": v.experience_level,
                "skills": v.skills or [],
                "neighbourhood_name": v.neighbourhood_name,
                "distance_km": score_data["distance_km"],
                "match_score": score_data["total_score"],
                "breakdown": score_data["breakdown"],
            })
        eligible_list.sort(key=lambda x: x["match_score"], reverse=True)
        result[role.id] = eligible_list
    return result


@router.post("/{mission_id}/team/suggest")
def suggest_mission_team(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_owned_mission(mission_id, current_user, db)
    if mission.status in ("cancelled", "completed"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot compose a team for a '{mission.status}' mission.",
        )

    volunteers = db.query(VolunteerProfile).all()
    all_apps = db.query(Application).all()

    apps_by_vol: Dict[int, List[Application]] = {}
    mission_apps_by_role_vol = {}
    role_ids = {r.id for r in mission.roles}

    for app in all_apps:
        apps_by_vol.setdefault(app.volunteer_id, []).append(app)
        if app.mission_role_id in role_ids:
            mission_apps_by_role_vol[(app.mission_role_id, app.volunteer_id)] = app

    reliability_by_vol = {v.id: calculate_volunteer_reliability(db, v.id) for v in volunteers}
    suggestion = compose_smart_team(mission, volunteers, apps_by_vol, mission_apps_by_role_vol, reliability_by_vol)
    suggestion["eligible_candidates_by_role"] = _eligible_candidates_by_role(mission, db)
    return suggestion


@router.get("/{mission_id}/team")
def get_saved_mission_team(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_owned_mission(mission_id, current_user, db)
    team = db.query(MissionTeam).filter(MissionTeam.mission_id == mission.id).first()
    eligible_by_role = _eligible_candidates_by_role(mission, db)

    if not team:
        return {
            "exists": False,
            "mission_id": mission.id,
            "mission_title": mission.title,
            "mission_date": mission.date,
            "mission_time_slot": mission.time_slot,
            "status": None,
            "leader_volunteer_id": None,
            "notes": "",
            "required_count": sum(max(1, r.people_needed or 1) for r in mission.roles),
            "assigned_primary_count": 0,
            "assigned_backup_count": 0,
            "unfilled_count": sum(max(1, r.people_needed or 1) for r in mission.roles),
            "role_coverage": [
                {
                    "role_id": r.id,
                    "role_name": r.role_name,
                    "beginner_friendly": bool(r.beginner_friendly),
                    "people_needed": max(1, r.people_needed or 1),
                    "primary_assigned": 0,
                    "backup_assigned": 0,
                    "unfilled": max(1, r.people_needed or 1),
                }
                for r in mission.roles
            ],
            "unfilled_positions": [],
            "primary_team": [],
            "backup_team": [],
            "mentor_pairings": [],
            "eligible_candidates_by_role": eligible_by_role,
        }

    primary_team = []
    backup_team = []
    pairings = []
    primary_counts: Dict[int, int] = {r.id: 0 for r in mission.roles}
    backup_counts: Dict[int, int] = {r.id: 0 for r in mission.roles}

    for tm in team.members:
        v = tm.volunteer
        r = tm.role
        mentor_name = tm.mentor.name if tm.mentor else None
        item = {
            "id": tm.id,
            "mission_role_id": tm.mission_role_id,
            "role_name": r.role_name,
            "volunteer_id": tm.volunteer_id,
            "volunteer_name": v.name,
            "experience_level": v.experience_level,
            "skills": v.skills or [],
            "neighbourhood_name": v.neighbourhood_name,
            "assignment_type": tm.assignment_type,
            "is_leader": tm.is_leader,
            "mentor_volunteer_id": tm.mentor_volunteer_id,
            "mentor_name": mentor_name,
            "match_score": tm.match_score,
            "recommendation_reason": tm.recommendation_reason or "",
        }
        if tm.assignment_type == "primary":
            primary_team.append(item)
            primary_counts[r.id] = primary_counts.get(r.id, 0) + 1
            if tm.mentor_volunteer_id and mentor_name:
                pairings.append({
                    "beginner_volunteer_id": v.id,
                    "beginner_name": v.name,
                    "mentor_volunteer_id": tm.mentor_volunteer_id,
                    "mentor_name": mentor_name,
                    "role_name": r.role_name,
                    "reason": f"{mentor_name} mentors {v.name} in {r.role_name}",
                })
        else:
            backup_team.append(item)
            backup_counts[r.id] = backup_counts.get(r.id, 0) + 1

    role_coverage = []
    unfilled_positions = []
    for r in mission.roles:
        needed = max(1, r.people_needed or 1)
        p_cnt = primary_counts.get(r.id, 0)
        b_cnt = backup_counts.get(r.id, 0)
        unfilled = max(0, needed - p_cnt)
        role_coverage.append({
            "role_id": r.id,
            "role_name": r.role_name,
            "beginner_friendly": bool(r.beginner_friendly),
            "people_needed": needed,
            "primary_assigned": p_cnt,
            "backup_assigned": b_cnt,
            "unfilled": unfilled,
        })
        if unfilled > 0:
            unfilled_positions.append({
                "role_id": r.id,
                "role_name": r.role_name,
                "needed": needed,
                "filled": p_cnt,
                "unfilled": unfilled,
                "reason": "Additional primary volunteers needed for this role.",
            })

    total_required = sum(max(1, r.people_needed or 1) for r in mission.roles)
    return {
        "exists": True,
        "id": team.id,
        "mission_id": mission.id,
        "mission_title": mission.title,
        "mission_date": mission.date,
        "mission_time_slot": mission.time_slot,
        "status": team.status,
        "leader_volunteer_id": team.leader_volunteer_id,
        "notes": team.notes or "",
        "updated_at": team.updated_at,
        "required_count": total_required,
        "assigned_primary_count": len(primary_team),
        "assigned_backup_count": len(backup_team),
        "unfilled_count": max(0, total_required - len(primary_team)),
        "role_coverage": role_coverage,
        "unfilled_positions": unfilled_positions,
        "primary_team": primary_team,
        "backup_team": backup_team,
        "mentor_pairings": pairings,
        "eligible_candidates_by_role": eligible_by_role,
    }


@router.put("/{mission_id}/team")
def save_mission_team(
    mission_id: int,
    data: schemas.TeamSaveSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_owned_mission(mission_id, current_user, db)
    if mission.status in ("cancelled", "completed"):
        raise HTTPException(status_code=400, detail=f"Cannot save team for a '{mission.status}' mission.")

    role_map = {r.id: r for r in mission.roles}
    m_dict = _mission_to_dict(mission)

    seen_volunteers: Set[int] = set()
    primary_counts: Dict[int, int] = {r_id: 0 for r_id in role_map}
    primary_vol_ids: Set[int] = set()
    validated_rows: List[Dict[str, Any]] = []

    for item in data.members:
        if item.mission_role_id not in role_map:
            raise HTTPException(status_code=400, detail=f"Role ID {item.mission_role_id} does not belong to this mission.")
        if item.assignment_type not in ("primary", "backup"):
            raise HTTPException(status_code=400, detail="assignment_type must be 'primary' or 'backup'.")
        if item.volunteer_id in seen_volunteers:
            raise HTTPException(
                status_code=400,
                detail=f"Volunteer ID {item.volunteer_id} cannot be assigned to multiple simultaneous roles or positions in this mission.",
            )
        seen_volunteers.add(item.volunteer_id)

        vol = db.query(VolunteerProfile).filter(VolunteerProfile.id == item.volunteer_id).first()
        if not vol:
            raise HTTPException(status_code=404, detail=f"Volunteer ID {item.volunteer_id} not found.")
        if not getattr(vol.user, "is_active", True):
            raise HTTPException(status_code=400, detail=f"Volunteer '{vol.name}' account is suspended.")

        role = role_map[item.mission_role_id]
        r_dict = {
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "beginner_friendly": bool(role.beginner_friendly),
        }
        score_data = calculate_match_score(_volunteer_to_dict(vol), m_dict, r_dict)
        if not score_data["is_eligible"]:
            raise HTTPException(
                status_code=400,
                detail=f"Volunteer '{vol.name}' is not eligible for '{role.role_name}': {score_data['ineligibility_reason']}",
            )

        conflict = check_volunteer_schedule_conflict(db, vol.id, mission, target_role_id=role.id)
        if conflict:
            raise HTTPException(status_code=400, detail=f"{vol.name}: {conflict}")

        if item.assignment_type == "primary":
            primary_counts[role.id] += 1
            if primary_counts[role.id] > (role.people_needed or 1):
                raise HTTPException(
                    status_code=400,
                    detail=f"Role '{role.role_name}' exceeds primary headcount capacity ({role.people_needed}).",
                )
            primary_vol_ids.add(vol.id)

        validated_rows.append({
            "mission_role_id": role.id,
            "volunteer_id": vol.id,
            "assignment_type": item.assignment_type,
            "is_leader": bool(item.is_leader or (data.leader_volunteer_id == vol.id)),
            "mentor_volunteer_id": item.mentor_volunteer_id,
            "match_score": item.match_score if item.match_score is not None else score_data["total_score"],
            "recommendation_reason": item.recommendation_reason or f"Selected by organisation (Match {score_data['total_score']}/100).",
        })

    if data.leader_volunteer_id is not None and data.leader_volunteer_id not in primary_vol_ids:
        raise HTTPException(status_code=400, detail="Team leader must be an assigned primary volunteer on the team.")

    for row in validated_rows:
        if row["mentor_volunteer_id"] is not None:
            if row["mentor_volunteer_id"] not in primary_vol_ids:
                raise HTTPException(status_code=400, detail="Assigned mentor must be a primary volunteer on the team.")
            if row["mentor_volunteer_id"] == row["volunteer_id"]:
                raise HTTPException(status_code=400, detail="A volunteer cannot mentor themselves.")

    team = db.query(MissionTeam).filter(MissionTeam.mission_id == mission.id).first()
    if not team:
        team = MissionTeam(mission_id=mission.id)
        db.add(team)
        db.flush()

    team.leader_volunteer_id = data.leader_volunteer_id
    team.status = "saved"
    team.notes = data.notes
    team.updated_at = datetime.datetime.utcnow()

    # Replace members
    db.query(TeamMember).filter(TeamMember.team_id == team.id).delete()
    for row in validated_rows:
        db.add(TeamMember(
            team_id=team.id,
            mission_role_id=row["mission_role_id"],
            volunteer_id=row["volunteer_id"],
            assignment_type=row["assignment_type"],
            is_leader=row["is_leader"],
            mentor_volunteer_id=row["mentor_volunteer_id"],
            match_score=row["match_score"],
            recommendation_reason=row["recommendation_reason"],
        ))

    db.commit()
    return {
        "message": "Proposed team saved successfully. (Volunteer confirmation will occur in Batch 2.)",
        "team_id": team.id,
        "status": team.status,
        "primary_count": len(primary_vol_ids),
        "backup_count": len(validated_rows) - len(primary_vol_ids),
    }
