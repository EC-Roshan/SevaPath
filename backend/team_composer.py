from typing import Dict, Any, List, Optional, Set, Tuple
from matching import calculate_match_score, missions_time_overlap
from reliability_service import apply_reliability_ranking


def _volunteer_to_dict(v) -> Dict[str, Any]:
    return {
        "id": v.id,
        "name": v.name,
        "skills": v.skills or [],
        "interests": v.interests or [],
        "experience_level": v.experience_level or "beginner",
        "availability": v.availability or {},
        "location_lat": v.location_lat,
        "location_lng": v.location_lng,
        "neighbourhood_name": v.neighbourhood_name,
        "max_distance_km": v.max_distance_km,
        "willingness_to_learn": bool(v.willingness_to_learn),
    }


def _mission_to_dict(m) -> Dict[str, Any]:
    return {
        "id": m.id,
        "title": m.title,
        "cause": m.cause,
        "date": m.date,
        "time_slot": m.time_slot,
        "start_time": getattr(m, "start_time", None),
        "end_time": getattr(m, "end_time", None),
        "location_lat": m.location_lat,
        "location_lng": m.location_lng,
        "neighbourhood_name": m.neighbourhood_name,
        "city": m.city,
    }


def _build_reason(
    vol_dict: Dict[str, Any],
    role_dict: Dict[str, Any],
    score_data: Dict[str, Any],
    assignment_type: str,
    app_status: Optional[str],
    is_leader: bool = False,
    mentor_name: Optional[str] = None,
) -> str:
    parts = [f"Match {score_data['total_score']}/100 ({score_data['distance_km']}km away)"]
    req_skills = [s.lower() for s in role_dict.get("required_skills", [])]
    matched_skills = [
        s for s in vol_dict.get("skills", [])
        if any(rs in s.lower() or s.lower() in rs for rs in req_skills)
    ]
    if matched_skills:
        parts.append(f"skills: {', '.join(matched_skills[:2])}")
    exp = vol_dict.get("experience_level", "beginner")
    if exp == "experienced":
        parts.append("experienced contributor")
    elif exp == "beginner" and role_dict.get("beginner_friendly"):
        parts.append("beginner-friendly fit with eagerness to learn")
    if app_status in ("applied", "selected_primary", "selected_backup"):
        parts.append(f"existing applicant ({app_status.replace('_', ' ')})")
    if is_leader:
        parts.append("recommended as Team Leader")
    if mentor_name:
        parts.append(f"paired with mentor {mentor_name}")
    if assignment_type == "backup":
        parts.append("standby backup")
    return "; ".join(parts).capitalize() + "."


def compose_smart_team(
    mission,
    volunteers: List[Any],
    existing_applications_by_vol: Dict[int, List[Any]],
    mission_applications_by_role_vol: Dict[Tuple[int, int], Any],
    reliability_by_vol: Optional[Dict[int, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Deterministic, explainable Smart Team Composer.
    Selects primary volunteers, backup volunteers, team leader, and beginner-mentor pairings
    without fabricating candidates or violating capacity/conflict rules.
    """
    m_dict = _mission_to_dict(mission)
    roles = list(mission.roles or [])

    # Determine which volunteers have scheduling conflicts on OTHER missions
    conflicted_vol_ids: Dict[int, str] = {}
    for v in volunteers:
        if not getattr(v.user, "is_active", True):
            conflicted_vol_ids[v.id] = "Account suspended"
            continue
        for app in existing_applications_by_vol.get(v.id, []):
            if app.status not in ("selected_primary", "selected_backup"):
                continue
            other_mission = app.role.mission
            if other_mission.id == mission.id:
                continue
            if other_mission.status in ("cancelled", "completed"):
                continue
            if missions_time_overlap(m_dict, _mission_to_dict(other_mission)):
                conflicted_vol_ids[v.id] = (
                    f"Already assigned ({app.status.replace('_', ' ')}) to '{other_mission.title}' "
                    f"on {other_mission.date} ({other_mission.time_slot})"
                )
                break

    # Score every eligible, non-conflicted volunteer for every role
    role_candidates: Dict[int, List[Dict[str, Any]]] = {}
    for role in roles:
        r_dict = {
            "id": role.id,
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "beginner_friendly": bool(role.beginner_friendly),
            "people_needed": int(role.people_needed or 1),
        }
        candidates = []
        for v in volunteers:
            if v.id in conflicted_vol_ids:
                continue
            v_dict = _volunteer_to_dict(v)
            score_data = calculate_match_score(v_dict, m_dict, r_dict)
            if not score_data["is_eligible"]:
                continue

            app = mission_applications_by_role_vol.get((role.id, v.id))
            app_status = app.status if app else None
            if app_status == "not_selected":
                continue

            # Small deterministic priority boost for volunteers who already applied/selected
            priority_bonus = 0.0
            if app_status == "selected_primary":
                priority_bonus = 15.0
            elif app_status == "applied":
                priority_bonus = 5.0
            elif app_status == "invited":
                priority_bonus = 2.0

            rel_info = (reliability_by_vol or {}).get(v.id, {
                "reliability_score": None,
                "confidence": "new_volunteer",
                "confidence_label": "New Volunteer (Not Yet Established)",
                "reliability_adjustment": 0.0,
            })
            rel_ranked_score = apply_reliability_ranking(score_data["total_score"], rel_info)

            candidates.append({
                "volunteer": v,
                "vol_dict": v_dict,
                "role": role,
                "role_dict": r_dict,
                "score_data": score_data,
                "match_score": score_data["total_score"],
                "reliability": rel_info,
                "ranking_score": rel_ranked_score,
                "rank_score": rel_ranked_score + priority_bonus,
                "app_status": app_status,
            })

        candidates.sort(key=lambda c: (c["rank_score"], c["match_score"], -c["volunteer"].id), reverse=True)
        role_candidates[role.id] = candidates

    # Track assigned volunteers across the whole mission (no simultaneous multi-role assignment)
    assigned_vol_ids: Set[int] = set()
    primary_members: List[Dict[str, Any]] = []
    backup_members: List[Dict[str, Any]] = []
    role_coverage: List[Dict[str, Any]] = []
    unfilled_positions: List[Dict[str, Any]] = []

    # Process non-beginner-friendly roles first so specialized experienced volunteers aren't consumed by general roles
    ordered_roles = sorted(roles, key=lambda r: (bool(r.beginner_friendly), -(r.people_needed or 1)))

    # 1. Select Primary Volunteers per role (balancing experienced + beginner where beginner_friendly)
    for role in ordered_roles:
        needed = max(1, int(role.people_needed or 1))
        pool = [c for c in role_candidates.get(role.id, []) if c["volunteer"].id not in assigned_vol_ids]

        chosen: List[Dict[str, Any]] = []
        if role.beginner_friendly and needed >= 2 and pool:
            # Balance: try to include at least 1 experienced/some mentor-capable volunteer and beginners
            exp_pool = [c for c in pool if c["vol_dict"]["experience_level"] in ("experienced", "some")]
            beg_pool = [c for c in pool if c["vol_dict"]["experience_level"] == "beginner"]

            if exp_pool and beg_pool:
                # Pick top experienced first, then top beginner, then remaining by rank_score
                chosen.append(exp_pool[0])
                assigned_vol_ids.add(exp_pool[0]["volunteer"].id)
                if len(chosen) < needed:
                    chosen.append(beg_pool[0])
                    assigned_vol_ids.add(beg_pool[0]["volunteer"].id)

        for c in pool:
            if len(chosen) >= needed:
                break
            if c["volunteer"].id in assigned_vol_ids:
                continue
            chosen.append(c)
            assigned_vol_ids.add(c["volunteer"].id)

        for c in chosen:
            primary_members.append({
                "mission_role_id": role.id,
                "role_name": role.role_name,
                "volunteer_id": c["volunteer"].id,
                "volunteer_name": c["vol_dict"]["name"],
                "experience_level": c["vol_dict"]["experience_level"],
                "skills": c["vol_dict"]["skills"],
                "neighbourhood_name": c["vol_dict"]["neighbourhood_name"],
                "distance_km": c["score_data"]["distance_km"],
                "assignment_type": "primary",
                "is_leader": False,
                "mentor_volunteer_id": None,
                "mentor_name": None,
                "match_score": c["match_score"],
                "ranking_score": c["ranking_score"],
                "reliability": c["reliability"],
                "breakdown": c["score_data"]["breakdown"],
                "application_status": c["app_status"],
                "role_dict": c["role_dict"],
                "vol_dict": c["vol_dict"],
                "score_data": c["score_data"],
            })

        filled = len(chosen)
        unfilled = max(0, needed - filled)
        if unfilled > 0:
            unfilled_positions.append({
                "role_id": role.id,
                "role_name": role.role_name,
                "needed": needed,
                "filled": filled,
                "unfilled": unfilled,
                "reason": "Insufficient eligible, non-conflicted volunteers available in the pool.",
            })

        role_coverage.append({
            "role_id": role.id,
            "role_name": role.role_name,
            "beginner_friendly": bool(role.beginner_friendly),
            "people_needed": needed,
            "primary_assigned": filled,
            "backup_assigned": 0,  # updated after backup selection
            "unfilled": unfilled,
        })

    # 2. Select Backup Volunteers per role (up to max(1, min(2, needed)))
    for role in ordered_roles:
        needed = max(1, int(role.people_needed or 1))
        backup_cap = min(2, needed)
        pool = [c for c in role_candidates.get(role.id, []) if c["volunteer"].id not in assigned_vol_ids]
        backups_chosen = pool[:backup_cap]
        for c in backups_chosen:
            assigned_vol_ids.add(c["volunteer"].id)
            backup_members.append({
                "mission_role_id": role.id,
                "role_name": role.role_name,
                "volunteer_id": c["volunteer"].id,
                "volunteer_name": c["vol_dict"]["name"],
                "experience_level": c["vol_dict"]["experience_level"],
                "skills": c["vol_dict"]["skills"],
                "neighbourhood_name": c["vol_dict"]["neighbourhood_name"],
                "distance_km": c["score_data"]["distance_km"],
                "assignment_type": "backup",
                "is_leader": False,
                "mentor_volunteer_id": None,
                "mentor_name": None,
                "match_score": c["match_score"],
                "ranking_score": c["ranking_score"],
                "reliability": c["reliability"],
                "breakdown": c["score_data"]["breakdown"],
                "application_status": c["app_status"],
                "role_dict": c["role_dict"],
                "vol_dict": c["vol_dict"],
                "score_data": c["score_data"],
            })
        for cov in role_coverage:
            if cov["role_id"] == role.id:
                cov["backup_assigned"] = len(backups_chosen)

    # 3. Assign Team Leader (prefer experienced primary volunteer with highest score)
    leader_volunteer_id = None
    if primary_members:
        exp_order = {"experienced": 3, "some": 2, "beginner": 1}
        leader_candidate = max(
            primary_members,
            key=lambda m: (exp_order.get(m["experience_level"], 0), m["match_score"])
        )
        leader_candidate["is_leader"] = True
        leader_volunteer_id = leader_candidate["volunteer_id"]

    # 4. Pair Beginner Volunteers with Suitable Experienced Mentors (within primary team)
    mentors_pool = [
        m for m in primary_members if m["experience_level"] in ("experienced", "some")
    ]
    # Sort experienced before 'some'
    mentors_pool.sort(
        key=lambda m: (1 if m["experience_level"] == "experienced" else 0, m["match_score"]),
        reverse=True,
    )
    mentor_load: Dict[int, int] = {m["volunteer_id"]: 0 for m in mentors_pool}
    pairings: List[Dict[str, Any]] = []

    for member in primary_members:
        if member["experience_level"] != "beginner" or not mentors_pool:
            continue
        # Prefer mentor in the same role, otherwise least-loaded mentor on the team
        same_role_mentors = [m for m in mentors_pool if m["mission_role_id"] == member["mission_role_id"]]
        candidate_mentors = same_role_mentors if same_role_mentors else mentors_pool
        chosen_mentor = min(
            candidate_mentors,
            key=lambda m: (mentor_load[m["volunteer_id"]], -m["match_score"])
        )
        mentor_load[chosen_mentor["volunteer_id"]] += 1
        member["mentor_volunteer_id"] = chosen_mentor["volunteer_id"]
        member["mentor_name"] = chosen_mentor["volunteer_name"]
        pairings.append({
            "beginner_volunteer_id": member["volunteer_id"],
            "beginner_name": member["volunteer_name"],
            "mentor_volunteer_id": chosen_mentor["volunteer_id"],
            "mentor_name": chosen_mentor["volunteer_name"],
            "role_name": member["role_name"],
            "reason": (
                f"{chosen_mentor['volunteer_name']} ({chosen_mentor['experience_level']}) "
                f"mentors {member['volunteer_name']} in {member['role_name']}"
                if chosen_mentor["mission_role_id"] == member["mission_role_id"]
                else f"{chosen_mentor['volunteer_name']} ({chosen_mentor['experience_level']}) "
                     f"provides cross-role mentorship to {member['volunteer_name']}"
            ),
        })

    # 5. Build human-readable recommendation reasons and strip internal dicts
    all_members = primary_members + backup_members
    for m in all_members:
        m["recommendation_reason"] = _build_reason(
            m.pop("vol_dict"),
            m.pop("role_dict"),
            m.pop("score_data"),
            m["assignment_type"],
            m["application_status"],
            is_leader=m["is_leader"],
            mentor_name=m["mentor_name"],
        )

    total_required = sum(max(1, int(r.people_needed or 1)) for r in roles)
    total_primary = len(primary_members)
    total_backup = len(backup_members)
    total_unfilled = max(0, total_required - total_primary)

    return {
        "mission_id": mission.id,
        "mission_title": mission.title,
        "mission_date": mission.date,
        "mission_time_slot": mission.time_slot,
        "required_count": total_required,
        "assigned_primary_count": total_primary,
        "assigned_backup_count": total_backup,
        "unfilled_count": total_unfilled,
        "leader_volunteer_id": leader_volunteer_id,
        "role_coverage": role_coverage,
        "unfilled_positions": unfilled_positions,
        "primary_team": primary_members,
        "backup_team": backup_members,
        "mentor_pairings": pairings,
        "excluded_due_to_conflict": [
            {"volunteer_id": vid, "reason": reason}
            for vid, reason in conflicted_vol_ids.items()
        ],
    }
