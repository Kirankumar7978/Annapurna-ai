import datetime as dt
import hashlib
import math
import random

import pandas as pd
import streamlit as st


st.set_page_config(page_title="AnnapurnaAI", page_icon="🍲", layout="wide")

MEAL_COST = 45
KG_PER_MEAL = 0.35
MAX_SAFE_HOLDING_HOURS = 4


def init_state():
    defaults = {
        "donations": [],
        "rescued": 0,
        "planned_plates": 405,
        "community_deliveries": [],
        "shortage_log": [],
        "audit_log": [],
        "ngos": [
            {"name": "Berhampur Roti Bank", "distance": 0.8, "capacity": 45, "need": 95, "available": True, "phone": "Verified partner"},
            {"name": "Asha Kiran Trust", "distance": 1.4, "capacity": 30, "need": 88, "available": True, "phone": "Verified partner"},
            {"name": "Ganjam Seva Foundation", "distance": 2.1, "capacity": 55, "need": 82, "available": True, "phone": "Verified partner"},
            {"name": "Saksham Community Kitchen", "distance": 3.3, "capacity": 25, "need": 91, "available": True, "phone": "Verified partner"},
            {"name": "Udaan Youth Collective", "distance": 4.6, "capacity": 20, "need": 76, "available": True, "phone": "Verified partner"},
        ],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def log(event):
    st.session_state.audit_log.insert(0, {"time": dt.datetime.now().strftime("%d %b %H:%M"), "event": event})


def freshness_hours(cooked_at):
    return max(0.0, (dt.datetime.now() - dt.datetime.combine(dt.date.today(), cooked_at)).total_seconds() / 3600)


def food_is_safe(cooked_at, covered, temp_checked, allergen_label):
    age = freshness_hours(cooked_at)
    reasons = []
    if age > MAX_SAFE_HOLDING_HOURS:
        reasons.append(f"Food is {age:.1f} hours old, above this app's {MAX_SAFE_HOLDING_HOURS}-hour dispatch limit")
    if not covered:
        reasons.append("Food was not confirmed as clean and covered")
    if not temp_checked:
        reasons.append("Temperature check was not confirmed")
    if not allergen_label.strip():
        reasons.append("Allergen information is required")
    return not reasons, reasons, age


def rank_ngos(radius_km):
    """Rank by current need first, then pickup capacity and proximity."""
    candidates = [n.copy() for n in st.session_state.ngos if n["available"] and n["distance"] <= radius_km and n["capacity"] > 0]
    for ngo in candidates:
        ngo["score"] = round(ngo["need"] * 0.55 + min(ngo["capacity"], 50) * 0.25 + max(0, radius_km - ngo["distance"]) * 4, 1)
    return sorted(candidates, key=lambda n: (-n["score"], n["distance"]))


def allocate_to_ngos(portions, radius_km):
    remaining = portions
    plan = []
    for ngo in rank_ngos(radius_km):
        if remaining == 0:
            break
        assigned = min(remaining, ngo["capacity"])
        plan.append({"ngo": ngo["name"], "portions": assigned, "distance": ngo["distance"], "score": ngo["score"]})
        remaining -= assigned
    return plan, remaining


def add_donation(dish, portions, location, safe_hours, allergens, radius_km):
    allocations, unassigned = allocate_to_ngos(portions, radius_km)
    item = {
        "id": random.randint(10000, 99999), "dish": dish, "portions": portions, "location": location,
        "safe_hours": safe_hours, "allergens": allergens, "radius": radius_km,
        "allocations": allocations, "unassigned": unassigned, "status": "Awaiting NGO confirmation" if allocations else "Community fallback needed",
        "created": dt.datetime.now().strftime("%H:%M"),
    }
    st.session_state.donations.insert(0, item)
    log(f"Created surplus listing #{item['id']} for {portions} portions")
    return item


def predict_demand(students, attendance, event_factor, historic_waste, buffer):
    base = students * attendance * event_factor
    reduction = historic_waste / 100
    return max(1, math.ceil(base * (1 - reduction) * (1 + buffer / 100)))
