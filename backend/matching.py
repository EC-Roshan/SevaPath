import math
import re
import datetime
from typing import Dict, Any, Tuple, List, Optional

SLOT_WINDOWS = {
    "morning": (6 * 60, 13 * 60),     # 06:00 - 13:00
    "afternoon": (12 * 60, 17 * 60),  # 12:00 - 17:00
    "evening": (17 * 60, 21 * 60),    # 17:00 - 21:00
    "night": (21 * 60, 24 * 60),      # 21:00 - 24:00
}


def parse_time_to_minutes(time_str: Optional[str]) -> Optional[int]:
    """Parse '09:00', '13:30', '9:00 AM', '1:30 PM' into minutes since midnight."""
    if not time_str:
        return None
    s = str(time_str).strip().upper()
    m = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)?$", s)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = m.group(3)
    if ampm == "PM" and hour < 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    if not (0 <= hour <= 24 and 0 <= minute < 60):
        return None
    if hour == 24 and minute > 0:
        return None
    return hour * 60 + minute


def extract_mission_time_window(mission: Dict[str, Any]) -> Tuple[Optional[int], Optional[int], List[str]]:
    """
    Extract (start_minutes, end_minutes, slot_keywords) for a mission.
    Prioritizes explicit start_time/end_time, then HH:MM - HH:MM inside time_slot,
    then standard slot keywords (morning/afternoon/evening/night).
    """
    time_slot = str(mission.get("time_slot") or "").strip()
    keywords = [kw for kw in SLOT_WINDOWS if kw in time_slot.lower()]

    s_min = parse_time_to_minutes(mission.get("start_time"))
    e_min = parse_time_to_minutes(mission.get("end_time"))

    if s_min is None or e_min is None:
        range_match = re.search(
            r"(\d{1,2}:\d{2}(?:\s*(?:AM|PM))?)\s*[-–to]+\s*(\d{1,2}:\d{2}(?:\s*(?:AM|PM))?)",
            time_slot,
            re.IGNORECASE,
        )
        if range_match:
            s_min = parse_time_to_minutes(range_match.group(1))
            e_min = parse_time_to_minutes(range_match.group(2))

    if (s_min is None or e_min is None) and keywords:
        starts = [SLOT_WINDOWS[kw][0] for kw in keywords]
        ends = [SLOT_WINDOWS[kw][1] for kw in keywords]
        s_min = min(starts)
        e_min = max(ends)

    return s_min, e_min, keywords


def _merge_intervals(intervals: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    if not intervals:
        return []
    sorted_iv = sorted(intervals, key=lambda x: (x[0], x[1]))
    merged = [sorted_iv[0]]
    for start, end in sorted_iv[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _volunteer_time_intervals(vol_hours: List[str]) -> Tuple[bool, List[Tuple[int, int]]]:
    """
    Convert volunteer availability hours list into (is_any, merged_intervals).
    """
    if not vol_hours:
        return False, []
    normalized = [str(h).strip().lower() for h in vol_hours if str(h).strip()]
    if any(h in ("any", "all", "flexible") for h in normalized):
        return True, [(0, 24 * 60)]

    intervals: List[Tuple[int, int]] = []
    for h in normalized:
        matched_kw = False
        for kw, window in SLOT_WINDOWS.items():
            if kw in h:
                intervals.append(window)
                matched_kw = True
        if not matched_kw:
            range_match = re.search(
                r"(\d{1,2}:\d{2}(?:\s*(?:AM|PM))?)\s*[-–to]+\s*(\d{1,2}:\d{2}(?:\s*(?:AM|PM))?)",
                h,
                re.IGNORECASE,
            )
            if range_match:
                s = parse_time_to_minutes(range_match.group(1))
                e = parse_time_to_minutes(range_match.group(2))
                if s is not None and e is not None and e > s:
                    intervals.append((s, e))

    return False, _merge_intervals(intervals)


def is_volunteer_time_available(vol_hours: List[str], mission: Dict[str, Any]) -> bool:
    """
    Validates that the volunteer's available time slots cover the ENTIRE mission duration
    when start and end times are available, or match the mission's time slot keyword.
    """
    is_any, vol_intervals = _volunteer_time_intervals(vol_hours)
    if is_any:
        return True
    if not vol_intervals:
        return False

    m_start, m_end, m_keywords = extract_mission_time_window(mission)
    if m_start is not None and m_end is not None and m_end > m_start:
        return any(vs <= m_start and m_end <= ve for vs, ve in vol_intervals)

    if m_keywords:
        vol_text = " ".join(str(h).lower() for h in vol_hours)
        return all(kw in vol_text for kw in m_keywords)

    # If mission has no recognizable time window at all, allow if volunteer has any hours
    return len(vol_intervals) > 0


def missions_time_overlap(m1: Dict[str, Any], m2: Dict[str, Any]) -> bool:
    """
    Returns True if two missions occur on the same date and have overlapping time windows.
    """
    d1 = str(m1.get("date") or "").strip()
    d2 = str(m2.get("date") or "").strip()
    if not d1 or not d2 or d1 != d2:
        return False

    s1, e1, kw1 = extract_mission_time_window(m1)
    s2, e2, kw2 = extract_mission_time_window(m2)

    if s1 is not None and e1 is not None and s2 is not None and e2 is not None:
        return s1 < e2 and s2 < e1

    if kw1 and kw2:
        return bool(set(kw1) & set(kw2))

    # Same date with unknown time: conservatively treat as overlapping
    return True

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance in kilometers between two points 
    on the earth (specified in decimal degrees).
    """
    R = 6371.0  # Earth's radius in kilometers

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2)
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    return round(R * c, 2)


def get_day_name(date_str: str) -> Optional[str]:
    """
    Attempt to extract the weekday name from date_str.
    Supports formats like 'YYYY-MM-DD', 'Sunday', etc.
    """
    if not date_str:
        return None
    
    # If the date_str itself is or contains a day name
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for day in weekdays:
        if day.lower() in date_str.lower():
            return day

    # Try ISO formats
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            dt = datetime.datetime.strptime(date_str.strip(), fmt)
            return dt.strftime("%A")
        except ValueError:
            pass
    return None


def calculate_match_score(
    volunteer: Dict[str, Any],
    mission: Dict[str, Any],
    role: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Calculates deterministic weighted match score out of 100 with per-factor breakdown.
    
    Factors:
    - Skill fit: 30
    - Location fit: 20
    - Availability fit: 20
    - Interest fit: 10
    - Experience fit: 10
    - Willingness to learn: 10
    
    Eligibility filter:
    - Drops volunteers outside their maximum travel distance or unavailable on date.
    
    Beginner path:
    - If role is beginner_friendly, does not penalise low experience;
      gives the experience points for willingness to learn instead.
    """
    v_lat = float(volunteer.get("location_lat", 0.0))
    v_lng = float(volunteer.get("location_lng", 0.0))
    m_lat = float(mission.get("location_lat", 0.0))
    m_lng = float(mission.get("location_lng", 0.0))
    max_dist = float(volunteer.get("max_distance_km", 10.0))

    distance = haversine_distance(v_lat, v_lng, m_lat, m_lng)

    # 1. Eligibility Filter: Distance check
    is_distance_eligible = distance <= max_dist

    # 2. Eligibility Filter: Date & Day Availability check
    v_avail = volunteer.get("availability") or {}
    avail_days = [d.strip().lower() for d in v_avail.get("days", []) if str(d).strip()]
    mission_date_str = str(mission.get("date", ""))
    mission_day = get_day_name(mission_date_str)

    is_day_eligible = True
    if mission_day:
        if not avail_days:
            is_day_eligible = False
        elif "any" not in avail_days:
            is_day_eligible = (mission_day.lower() in avail_days)

    # 3. Eligibility Filter: Mission Time Slot & Full Duration check
    vol_hours = [str(h).strip() for h in v_avail.get("hours", []) if str(h).strip()]
    is_time_eligible = is_volunteer_time_available(vol_hours, mission)

    is_eligible = is_distance_eligible and is_day_eligible and is_time_eligible

    # Initialize breakdown
    breakdown = {
        "skill_fit": 0.0,
        "location_fit": 0.0,
        "availability_fit": 0.0,
        "interest_fit": 0.0,
        "experience_fit": 0.0,
        "willingness_fit": 0.0
    }

    if not is_eligible:
        if not is_distance_eligible:
            reason = "Outside travel radius"
        elif not is_day_eligible:
            reason = "Unavailable on mission date"
        else:
            reason = "Unavailable for mission time slot"
        return {
            "total_score": 0.0,
            "is_eligible": False,
            "ineligibility_reason": reason,
            "distance_km": distance,
            "breakdown": breakdown
        }

    # Factor 1: Skill Fit (30 pts)
    req_skills = [s.strip().lower() for s in role.get("required_skills", [])]
    vol_skills = [s.strip().lower() for s in volunteer.get("skills", [])]

    if not req_skills:
        skill_score = 30.0
    else:
        # Count overlaps
        matched_count = 0
        for r_skill in req_skills:
            if any(r_skill == v_skill or r_skill in v_skill or v_skill in r_skill for v_skill in vol_skills):
                matched_count += 1
        skill_score = round((matched_count / len(req_skills)) * 30.0, 1)

    breakdown["skill_fit"] = min(30.0, skill_score)

    # Factor 2: Location Fit (20 pts)
    # Haversine distance against volunteer's max distance; 0 if outside
    if distance > max_dist:
        loc_score = 0.0
    elif max_dist <= 0:
        loc_score = 20.0 if distance == 0 else 0.0
    else:
        loc_score = round(max(0.0, (1.0 - (distance / max_dist))) * 20.0, 1)

    breakdown["location_fit"] = loc_score

    # Factor 3: Availability Fit (20 pts)
    # Both day and time slot/duration matched to pass eligibility
    avail_score = 20.0
    breakdown["availability_fit"] = avail_score

    # Factor 4: Interest Fit (10 pts)
    mission_cause = str(mission.get("cause", "")).strip().lower()
    vol_interests = [i.strip().lower() for i in volunteer.get("interests", [])]

    if any(mission_cause in vi or vi in mission_cause for vi in vol_interests):
        interest_score = 10.0
    else:
        interest_score = 0.0

    breakdown["interest_fit"] = interest_score

    # Factor 5: Experience Fit (10 pts)
    exp_level = str(volunteer.get("experience_level", "beginner")).lower()
    willingness = bool(volunteer.get("willingness_to_learn", True))
    beginner_friendly = bool(role.get("beginner_friendly", False))

    if beginner_friendly:
        # Beginner path: for roles marked beginner_friendly, do not penalise low experience;
        # give the experience points for willingness to learn instead.
        if willingness:
            exp_score = 10.0
        else:
            exp_score = 5.0
    else:
        if exp_level == "experienced":
            exp_score = 10.0
        elif exp_level == "some":
            exp_score = 6.0
        else:  # beginner
            exp_score = 2.0

    breakdown["experience_fit"] = exp_score

    # Factor 6: Willingness to Learn (10 pts)
    willingness_score = 10.0 if willingness else 0.0
    breakdown["willingness_fit"] = willingness_score

    # Total Score
    total = round(sum(breakdown.values()), 1)
    total = max(0.0, min(100.0, total))

    return {
        "total_score": total,
        "is_eligible": True,
        "ineligibility_reason": None,
        "distance_km": distance,
        "breakdown": breakdown
    }

