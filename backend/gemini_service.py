import os
import json
import re
import datetime
from typing import Dict, Any, Optional
import httpx
from config import GEMINI_API_KEY

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

def get_empty_mission_form(fallback_reason: Optional[str] = None) -> Dict[str, Any]:
    """Returns an empty template structure for manual entry with dynamic upcoming dates."""
    today = datetime.date.today()
    days_ahead = 6 - today.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    next_sunday_dt = today + datetime.timedelta(days=days_ahead)
    next_sunday = next_sunday_dt.isoformat()
    deadline = max(today, next_sunday_dt - datetime.timedelta(days=1)).isoformat()

    return {
        "ai_generated": False,
        "ai_source": "fallback",
        "fallback_reason": fallback_reason or "Manual fallback template loaded.",
        "title": "",
        "description": "",
        "cause": "Community Welfare",
        "date": next_sunday,
        "start_time": "09:00",
        "end_time": "13:00",
        "time_slot": "Morning (09:00 - 13:00)",
        "application_deadline": deadline,
        "city": "Lucknow",
        "neighbourhood_name": "Hazratganj",
        "location_lat": 26.8467,
        "location_lng": 80.9462,
        "roles": [
            {
                "role_name": "Volunteer",
                "required_skills": ["Teamwork"],
                "qualifications": "",
                "responsibilities": "Support on-ground community coordination and delivery.",
                "people_needed": 5,
                "beginner_friendly": True
            }
        ]
    }


def clean_json_response(raw_text: str) -> str:
    """Strips markdown code blocks like ```json ... ``` from LLM response."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def parse_mission_text_with_gemini(user_prompt: str) -> Dict[str, Any]:
    """
    Parses unstructured mission text into structured mission & roles JSON using Gemini.
    Falls back to empty form structure if API key missing or call fails,
    and clearly tags ai_source ('gemini' vs 'fallback').
    """
    if not GEMINI_API_KEY:
        print("[GeminiService] No GEMINI_API_KEY set. Returning fallback mission form.")
        return get_empty_mission_form("GEMINI_API_KEY is not configured. Please review and fill in the manual draft.")

    today_str = datetime.date.today().isoformat()
    prompt = f"""
You are an AI assistant for SevaPath, a community volunteer platform.
Today's date is {today_str}.
Extract structured mission details from this organization's request:
"{user_prompt}"

Return ONLY a valid JSON object with EXACTLY this structure (no extra text, no markdown explanation):
{{
  "title": "Concise mission title",
  "description": "Brief 1-2 sentence mission overview",
  "cause": "Primary cause (e.g. Food Relief, Education, Environment, Healthcare, Animal Welfare, Disaster Relief)",
  "date": "YYYY-MM-DD (must be on or after {today_str}; estimate realistic upcoming date or next Sunday if specified like 'this Sunday')",
  "start_time": "HH:MM (24-hour format, e.g. 09:00)",
  "end_time": "HH:MM (24-hour format, e.g. 13:00)",
  "time_slot": "e.g. Morning (09:00 - 13:00) or Afternoon or Evening",
  "application_deadline": "YYYY-MM-DD (on or before mission date)",
  "city": "City name (e.g. Lucknow)",
  "neighbourhood_name": "Neighbourhood or area name (e.g. Hazratganj, Gomti Nagar)",
  "location_lat": 26.8467,
  "location_lng": 80.9462,
  "roles": [
    {{
      "role_name": "Descriptive Role Title",
      "required_skills": ["Skill1", "Skill2"],
      "qualifications": "Optional qualifications or 'None required'",
      "responsibilities": "Key tasks for this role",
      "people_needed": 5,
      "beginner_friendly": true
    }}
  ]
}}
If location coordinates are not specified, provide sensible coordinates for the mentioned city/neighbourhood (default to Lucknow: lat 26.8467, lng 80.9462).
"""

    try:
        url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
        payload = {
            "contents": [
                {
                    "parts": [{"text": prompt}]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "response_mime_type": "application/json"
            }
        }
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                cleaned = clean_json_response(text)
                parsed = json.loads(cleaned)
                parsed["ai_generated"] = True
                parsed["ai_source"] = "gemini"
                parsed["fallback_reason"] = None
                return parsed
            else:
                print(f"[GeminiService] API returned status {resp.status_code}: {resp.text}")
                return get_empty_mission_form(f"Gemini API returned HTTP {resp.status_code}. Using manual fallback template.")
    except Exception as e:
        print(f"[GeminiService] Error calling Gemini: {e}")
        return get_empty_mission_form(f"Gemini API error: {str(e)}. Using manual fallback template.")


def generate_match_explanation_with_meta(
    volunteer: Dict[str, Any],
    mission: Dict[str, Any],
    role: Dict[str, Any],
    score_data: Dict[str, Any],
    verified_evidence: Optional[Dict[str, Any]] = None,
    reliability_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """
    Generates a one-sentence 'Why this fits you' explanation using Gemini (if configured),
    with a deterministic template fallback, and tags explanation_source ('gemini' vs 'fallback').
    Gemini never modifies match scores, reliability, or eligibility.
    """
    breakdown = score_data.get("breakdown", {})
    distance = score_data.get("distance_km", 0.0)
    score = score_data.get("total_score", 0.0)
    skills_matched = [s for s in role.get("required_skills", []) if any(s.lower() in vs.lower() for vs in volunteer.get("skills", []))]

    verified_missions = (verified_evidence or {}).get("verified_missions_count", 0)
    verified_skills = (verified_evidence or {}).get("verified_skills", [])
    rel_conf = (reliability_info or {}).get("confidence", "new_volunteer")
    rel_adj = (reliability_info or {}).get("reliability_adjustment", 0.0)

    # Deterministic fallback sentence
    if verified_missions > 0 and verified_skills:
        fallback = f"Strong match ({score:.0f}/100): Verified experience across {verified_missions} mission(s) ({', '.join(verified_skills[:2])}) and {distance}km away."
    elif breakdown.get("skill_fit", 0) >= 15:
        matched_str = ", ".join(skills_matched[:2]) if skills_matched else "key required skills"
        fallback = f"Great match ({score:.0f}/100): You're {distance}km away with relevant skills in {matched_str} and free on the mission date."
    elif role.get("beginner_friendly") and volunteer.get("willingness_to_learn"):
        fallback = f"Ideal beginner-friendly role ({score:.0f}/100): Your enthusiasm to learn and proximity ({distance}km) make this a great entry point!"
    elif breakdown.get("location_fit", 0) >= 15:
        fallback = f"Convenient local match ({score:.0f}/100): Located {distance}km away in {volunteer.get('neighbourhood_name', 'your area')} aligned with {mission.get('cause', 'community work')}."
    else:
        fallback = f"Community match ({score:.0f}/100): Your profile aligns with this {mission.get('cause', 'community')} initiative in {mission.get('city', 'the city')}."

    if rel_conf == "established_history" and rel_adj > 0:
        fallback += " Reliable attendance history provides a small positive ranking boost."

    if not GEMINI_API_KEY:
        return {"text": fallback, "source": "fallback"}

    prompt = f"""
Write a single, encouraging, personalized one-sentence explanation (under 28 words) for a volunteer dashboard explaining "Why this mission fits you".
Do not invent any facts or change any numbers.

Volunteer Profile:
- Name: {volunteer.get('name')}
- Skills: {', '.join(volunteer.get('skills', []))}
- Self-reported Experience: {volunteer.get('experience_level')}
- Verified Missions Completed: {verified_missions}
- Verified Skills: {', '.join(verified_skills) if verified_skills else 'None yet'}
- Reliability Confidence: {rel_conf}
- Distance to mission: {distance} km

Mission & Role:
- Title: {mission.get('title')}
- Cause: {mission.get('cause')}
- Role: {role.get('role_name')}
- Required skills: {', '.join(role.get('required_skills', []))}
- Beginner friendly: {role.get('beginner_friendly')}

Match Score: {score}/100
Output ONLY the one sentence. No quotes, no prefix.
"""

    try:
        url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3}
        }
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"\'')
                if len(text) > 10:
                    return {"text": text, "source": "gemini"}
    except Exception as e:
        print(f"[GeminiService] Explanation generation failed, using fallback: {e}")

    return {"text": fallback, "source": "fallback"}


def generate_match_explanation(
    volunteer: Dict[str, Any],
    mission: Dict[str, Any],
    role: Dict[str, Any],
    score_data: Dict[str, Any],
    verified_evidence: Optional[Dict[str, Any]] = None,
    reliability_info: Optional[Dict[str, Any]] = None,
) -> str:
    return generate_match_explanation_with_meta(
        volunteer, mission, role, score_data, verified_evidence, reliability_info
    )["text"]


def generate_impact_narrative(
    mission_title: str,
    cause: str,
    verified_volunteers: int,
    verified_hours: float,
    beneficiaries_reached: int,
    service_units: float,
    unit_type: str,
    outcome_summary: str,
) -> Dict[str, str]:
    """
    Task 14.6: Optional AI Impact Summary preserving exact numerical values
    and distinguishing verified facts from organisation-reported outcomes.
    """
    fallback = (
        f"Verified participation: {verified_volunteers} volunteer(s) contributed {verified_hours} verified hour(s) "
        f"for '{mission_title}' ({cause}). Organisation-reported outcome: {beneficiaries_reached} beneficiaries reached "
        f"and {service_units} {unit_type}. {outcome_summary}"
    )

    if not GEMINI_API_KEY:
        return {"summary": fallback, "source": "fallback"}

    prompt = f"""
Write a concise 2-sentence community impact summary for '{mission_title}' ({cause}).
Preserve EVERY number exactly and clearly distinguish verified participation facts from organisation-reported outcomes:
- Verified facts: {verified_volunteers} verified volunteers, {verified_hours} verified hours
- Organisation-reported outcomes: {beneficiaries_reached} beneficiaries reached, {service_units} {unit_type}
- Summary context: {outcome_summary}
Output ONLY the 2 sentences.
"""
    try:
        url = f"{GEMINI_API_URL}?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if len(text) > 15:
                    return {"summary": text, "source": "gemini"}
    except Exception as e:
        print(f"[GeminiService] Impact narrative fallback: {e}")

    return {"summary": fallback, "source": "fallback"}

