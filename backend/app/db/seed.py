from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.geo import lookup_district_for_locality
from app.core.security import hash_password
from app.db.models import (
    AIAnalysis,
    AuditLog,
    Incident,
    IncidentStatus,
    TankerRequest,
    TankerStatus,
    User,
    UserRole,
)
from app.services.duplicate_service import find_potential_duplicates
from app.services.image_service import generate_demo_incident_image
from app.services.priority_engine import compute_priority_score


def seed_database(db: Session) -> None:
    """Seed initial demo users, Karachi water incidents, AI analyses, and tanker queue."""
    settings = get_settings()
    if not settings.SEED_DEMO_DATA:
        return

    # Always ensure demo admin & citizen accounts exist
    admin = db.query(User).filter(User.email == settings.DEMO_ADMIN_EMAIL.lower()).first()
    if not admin:
        admin = User(
            full_name="Karachi Water Control Admin",
            email=settings.DEMO_ADMIN_EMAIL.lower(),
            phone="+92-300-0001001",
            password_hash=hash_password(settings.DEMO_ADMIN_PASSWORD),
            role=UserRole.ADMIN.value,
        )
        db.add(admin)

    citizen = db.query(User).filter(User.email == settings.DEMO_CITIZEN_EMAIL.lower()).first()
    if not citizen:
        citizen = User(
            full_name="Ayesha Siddiqui",
            email=settings.DEMO_CITIZEN_EMAIL.lower(),
            phone="+92-321-0002002",
            password_hash=hash_password(settings.DEMO_CITIZEN_PASSWORD),
            role=UserRole.CITIZEN.value,
        )
        db.add(citizen)
    db.commit()

    # Only seed incidents if DB is empty
    if db.query(Incident).count() > 0:
        return

    now = datetime.now(timezone.utc)
    upload_dir = settings.upload_path

    demo_incidents = [
        {
            "complaint_id": "PA-2026-1001",
            "title": "Main water supply line burst near Hyderi Market",
            "description": "Gushing fresh water from a cracked 12-inch roadside pipeline flooding two lanes outside Hyderi Market. Traffic slowing heavily.",
            "category": "broken_pipeline",
            "status": IncidentStatus.IN_PROGRESS.value,
            "area": "North Nazimabad",
            "address_hint": "Block H, near Hyderi Market Road",
            "lat": 24.9388,
            "lng": 67.0402,
            "affected": 220,
            "urgency": "critical",
            "urgency_score": 91,
            "verified": True,
            "days_ago": 0.4,
            "notes": "Demo note: Inspection crew dispatched to isolate Block H feeder valve.",
            "safety": ["High-pressure water spray near live curb traffic", "Risk of asphalt undermining around the pipe trench"],
            "obs": ["Pressurized stream emerging along road edge", "Wide sheet of water covering adjacent lane"],
            "explanation": "Illustrative demo record showing a high-pressure broken pipeline along a commercial corridor with significant lane flooding.",
            "rec": "Isolate feeder valve immediately, deploy warning cones, and schedule trench excavation.",
        },
        {
            "complaint_id": "PA-2026-1002",
            "title": "Severe rainwater accumulation blocking KDA Chowrangi",
            "description": "North Nazimabad mein pani jama hai — knee-deep standing water around the roundabout slowing motorcycles and buses.",
            "category": "flooded_street",
            "status": IncidentStatus.NEW.value,
            "area": "North Nazimabad",
            "address_hint": "KDA Chowrangi Roundabout",
            "lat": 24.9369,
            "lng": 67.0398,
            "affected": 340,
            "urgency": "high",
            "urgency_score": 84,
            "verified": True,
            "days_ago": 0.2,
            "notes": "Demo note: Suction pump requested from District Central depot.",
            "safety": ["Submerged potholes or open manholes not visible", "Risk of stalled vehicles and pedestrian slips"],
            "obs": ["Continuous surface water across multiple lanes", "Curbline largely submerged"],
            "explanation": "Standing floodwater spans the roadway width, disrupting traffic and obscuring road surface hazards.",
            "rec": "Deploy dewatering pump and inspect nearby stormwater drain grates for debris blockage.",
        },
        {
            "complaint_id": "PA-2026-1003",
            "title": "Duplicate report: pipe leak outside Hyderi bus stop",
            "description": "Yahan pani ki pipe leak ho rahi hai near Hyderi Market, street completely wet and water wasting fast.",
            "category": "broken_pipeline",
            "status": IncidentStatus.NEW.value,
            "area": "North Nazimabad",
            "address_hint": "Hyderi Market South Corner",
            "lat": 24.9384,
            "lng": 67.0405,
            "affected": 180,
            "urgency": "high",
            "urgency_score": 82,
            "verified": False,
            "days_ago": 0.1,
            "notes": None,
            "safety": ["Slippery road surface for motorbikes", "Ongoing potable water loss"],
            "obs": ["Active roadside pooling matching nearby burst report", "Reflective water stretching toward bus stop"],
            "explanation": "Citizen-submitted Roman Urdu report located ~55m from PA-2026-1001, flagged by the duplicate engine for admin review.",
            "rec": "Review alongside PA-2026-1001 before dispatching a second crew.",
        },
        {
            "complaint_id": "PA-2026-1004",
            "title": "Flooded street outside Disco Bakery",
            "description": "Drainage overflow and heavy waterlogging outside Block 10 commercial strip after overnight rain.",
            "category": "flooded_street",
            "status": IncidentStatus.NEW.value,
            "area": "Gulshan-e-Iqbal",
            "address_hint": "Block 10, Main Rashid Minhas Service Lane",
            "lat": 24.9204,
            "lng": 67.0992,
            "affected": 190,
            "urgency": "high",
            "urgency_score": 78,
            "verified": True,
            "days_ago": 1.1,
            "notes": "Demo note: Queued for District East dewatering unit.",
            "safety": ["Electrical signboard cables near damp curb", "Limited pedestrian sidewalk access"],
            "obs": ["Wide standing water pooling over service lane", "Turbid runoff near roadside"],
            "explanation": "Waterlogged service road restricting access to nearby shops and residential apartments.",
            "rec": "Clear clogged stormwater inlets and divert traffic from the inner curb lane.",
        },
        {
            "complaint_id": "PA-2026-1005",
            "title": "Steady underground line leak near NIPA Flyover",
            "description": "Clean water continuously seeping out from beside the median divider for three days, creating a wide puddle.",
            "category": "water_leakage",
            "status": IncidentStatus.IN_PROGRESS.value,
            "area": "Gulshan-e-Iqbal",
            "address_hint": "Block 13-D, NIPA Service Road",
            "lat": 24.9162,
            "lng": 67.0954,
            "affected": 95,
            "urgency": "medium",
            "urgency_score": 61,
            "verified": True,
            "days_ago": 2.3,
            "notes": "Demo note: Valve pressure test scheduled.",
            "safety": ["Potable water wastage", "Tire hydroplaning risk near flyover turn"],
            "obs": ["Localized stream flowing down the curb", "Persistent dark wet patch on asphalt"],
            "explanation": "Continuous roadside seepage consistent with a joint leak or cracked valve seal (underground defect requires excavation to confirm).",
            "rec": "Inspect valve chamber along the median and repair leaking joint.",
        },
        {
            "complaint_id": "PA-2026-1006",
            "title": "Stagnant water pool beside Clifton Block 4 park",
            "description": "Water accumulated near the pedestrian gate causing inconvenience for families and evening walkers.",
            "category": "water_accumulation",
            "status": IncidentStatus.FIXED.value,
            "area": "Clifton",
            "address_hint": "Block 4, near Bin Qasim Park Gate 2",
            "lat": 24.8145,
            "lng": 67.0312,
            "affected": 60,
            "urgency": "medium",
            "urgency_score": 48,
            "verified": True,
            "days_ago": 4.2,
            "resolved_hours": 14.0,
            "notes": "Demo note: Drain grate cleared and water pumped out.",
            "safety": ["Slip risk at park entrance", "Mosquito breeding risk if left stagnant"],
            "obs": ["Shallow elliptical standing water near curb"],
            "explanation": "Minor stagnant water accumulation caused by surface runoff pooling at the gate.",
            "rec": "Maintain periodic grate clearing before forecasted showers.",
        },
        {
            "complaint_id": "PA-2026-1007",
            "title": "Broken distribution valve near Korangi Crossing",
            "description": "Valve chamber overflowing steadily onto main industrial access lane since early morning.",
            "category": "broken_pipeline",
            "status": IncidentStatus.NEW.value,
            "area": "Korangi",
            "address_hint": "Korangi Industrial Area Sector 15",
            "lat": 24.8351,
            "lng": 67.1304,
            "affected": 280,
            "urgency": "critical",
            "urgency_score": 89,
            "verified": False,
            "days_ago": 0.3,
            "notes": None,
            "safety": ["Heavy truck traffic splashing pressurized water", "Immediate need to isolate valve"],
            "obs": ["Large pool fanning outward from curb fixture"],
            "explanation": "Major distribution leak impacting industrial commuters and wasting significant potable water volume.",
            "rec": "Send emergency valve crew with traffic safety markers.",
        },
        {
            "complaint_id": "PA-2026-1008",
            "title": "Waterlogging under Saddar Empress Market lane",
            "description": "Mixed rainwater and street runoff trapped along the market kerbside with slow drainage.",
            "category": "water_accumulation",
            "status": IncidentStatus.IN_PROGRESS.value,
            "area": "Saddar",
            "address_hint": "Empress Market East Lane",
            "lat": 24.8614,
            "lng": 67.0221,
            "affected": 160,
            "urgency": "medium",
            "urgency_score": 64,
            "verified": True,
            "days_ago": 1.6,
            "notes": "Demo note: Jetting truck scheduled for evening low-traffic window.",
            "safety": ["Pedestrian foot traffic forced into moving lane", "Uneven submerged paving"],
            "obs": ["Dark reflective standing water along sidewalk edge"],
            "explanation": "Persistent water accumulation affecting a busy pedestrian and market corridor.",
            "rec": "Clear debris from storm drain outlets along East Lane.",
        },
        {
            "complaint_id": "PA-2026-1009",
            "title": "Small residential line leakage in PECHS Block 6",
            "description": "Continuous trickle from a service connection beside the footpath outside street 9.",
            "category": "water_leakage",
            "status": IncidentStatus.FIXED.value,
            "area": "PECHS",
            "address_hint": "Block 6, Street 9",
            "lat": 24.8705,
            "lng": 67.0615,
            "affected": 25,
            "urgency": "low",
            "urgency_score": 32,
            "verified": True,
            "days_ago": 5.5,
            "resolved_hours": 18.5,
            "notes": "Demo note: Connection clamp replaced and verified dry.",
            "safety": ["Minor footpath wetness"],
            "obs": ["Thin water stream running along gutter"],
            "explanation": "Low-volume service line leak successfully resolved within a day.",
            "rec": "Case closed; monitor during next supply cycle.",
        },
        {
            "complaint_id": "PA-2026-1010",
            "title": "Submerged street in Gulistan-e-Johar Block 15",
            "description": "Low-lying lane flooded after drain backup; residents struggling to exit building gates.",
            "category": "flooded_street",
            "status": IncidentStatus.NEW.value,
            "area": "Gulistan-e-Johar",
            "address_hint": "Block 15, near Kamran Chowrangi",
            "lat": 24.9192,
            "lng": 67.1310,
            "affected": 240,
            "urgency": "high",
            "urgency_score": 81,
            "verified": True,
            "days_ago": 0.7,
            "notes": "Demo note: Area supervisor alerted.",
            "safety": ["Stalled cars blocking emergency access", "Unseen curb edges underwater"],
            "obs": ["Broad water sheet covering entire block lane"],
            "explanation": "Significant street flooding hindering residential entry and emergency access.",
            "rec": "Dispatch portable dewatering pump and inspect outfall line.",
        },
        {
            "complaint_id": "PA-2026-1011",
            "title": "Drainage overflow near Federal B Area Block 14",
            "description": "Standing water spreading near school entrance before morning drop-off hours.",
            "category": "water_accumulation",
            "status": IncidentStatus.FIXED.value,
            "area": "Federal B Area",
            "address_hint": "Block 14, Water Pump side lane",
            "lat": 24.9255,
            "lng": 67.0658,
            "affected": 130,
            "urgency": "medium",
            "urgency_score": 66,
            "verified": True,
            "days_ago": 3.4,
            "resolved_hours": 11.2,
            "notes": "Demo note: Cleared prior to school opening.",
            "safety": ["Children crossing wet road near school gate"],
            "obs": ["Wide puddle directly adjacent to school footpath"],
            "explanation": "Accumulated surface water near a school corridor; prioritized and cleared.",
            "rec": "Retain area on pre-monsoon inspection checklist.",
        },
        {
            "complaint_id": "PA-2026-1012",
            "title": "Leakage along DHA Phase 6 Bukhari Commercial lane",
            "description": "Fresh water seeping from curb meter box onto parking strip.",
            "category": "water_leakage",
            "status": IncidentStatus.FIXED.value,
            "area": "DHA Phase 6",
            "address_hint": "Khayaban-e-Bukhari, Lane 4",
            "lat": 24.8058,
            "lng": 67.0631,
            "affected": 40,
            "urgency": "low",
            "urgency_score": 39,
            "verified": True,
            "days_ago": 6.1,
            "resolved_hours": 22.0,
            "notes": "Demo note: Meter gasket tightened.",
            "safety": ["Wet parking pavement"],
            "obs": ["Localized stream around meter cover"],
            "explanation": "Contained meter-box leakage resolved with routine maintenance.",
            "rec": "Closed after post-repair check.",
        },
        {
            "complaint_id": "PA-2026-1013",
            "title": "Water shortage overflow valve issue in Orangi Town",
            "description": "During supply hour, damaged elbow pipe sprays water into alley instead of reaching houses.",
            "category": "other_water_issue",
            "status": IncidentStatus.NEW.value,
            "area": "Orangi Town",
            "address_hint": "Sector 11.5, near Urdu Chowk",
            "lat": 24.9482,
            "lng": 66.9942,
            "affected": 110,
            "urgency": "medium",
            "urgency_score": 68,
            "verified": False,
            "days_ago": 0.9,
            "notes": None,
            "safety": ["Unfair water diversion / loss during short supply window", "Slippery alley"],
            "obs": ["Localized spray and pooling inside residential lane"],
            "explanation": "Damaged supply fitting wasting limited water allocation for downstream homes.",
            "rec": "Replace elbow fitting before next scheduled supply cycle.",
        },
        {
            "complaint_id": "PA-2026-1014",
            "title": "Standing water along Lyari Shah Beg Lane",
            "description": "Lane blocked by stagnant water from overnight overflow; pedestrians using narrow ledges.",
            "category": "water_accumulation",
            "status": IncidentStatus.IN_PROGRESS.value,
            "area": "Lyari",
            "address_hint": "Shah Beg Lane, Sector 4",
            "lat": 24.8685,
            "lng": 66.9948,
            "affected": 150,
            "urgency": "high",
            "urgency_score": 74,
            "verified": True,
            "days_ago": 2.0,
            "notes": "Demo note: Desilting team assigned.",
            "safety": ["Hygiene and mosquito breeding risk", "No safe dry walkway"],
            "obs": ["Continuous murky pool along narrow street"],
            "explanation": "Persistent standing water affecting pedestrian movement in a dense neighborhood.",
            "rec": "Complete desilting and verify downhill slope runoff.",
        },
        {
            "complaint_id": "PA-2026-1015",
            "title": "Pipeline seepage near Malir Halt bridge",
            "description": "Consistent clean water leak eroding edge of service road beside Malir Halt.",
            "category": "water_leakage",
            "status": IncidentStatus.NEW.value,
            "area": "Malir",
            "address_hint": "Malir Halt Main Service Road",
            "lat": 24.8921,
            "lng": 67.1948,
            "affected": 85,
            "urgency": "medium",
            "urgency_score": 59,
            "verified": False,
            "days_ago": 1.4,
            "notes": None,
            "safety": ["Gradual asphalt edge erosion", "Wet turn radius for rickshaws"],
            "obs": ["Linear wet flow hugging curb edge"],
            "explanation": "Steady clean-water leak along the service lane requiring inspection to pinpoint exact joint.",
            "rec": "Perform acoustic/visual leak check along bridge approach.",
        },
        {
            "complaint_id": "PA-2026-1016",
            "title": "Flooded entrance at Surjani Town Sector 7",
            "description": "Rain runoff pooled across the main bus stop turning bay, making boarding difficult.",
            "category": "flooded_street",
            "status": IncidentStatus.FIXED.value,
            "area": "Surjani Town",
            "address_hint": "Sector 7-B Bus Stop",
            "lat": 25.0315,
            "lng": 67.0628,
            "affected": 175,
            "urgency": "high",
            "urgency_score": 76,
            "verified": True,
            "days_ago": 4.9,
            "resolved_hours": 16.0,
            "notes": "Demo note: Cleared with portable suction pump.",
            "safety": ["Passenger slip hazard when boarding buses"],
            "obs": ["Broad water reflection across turning bay"],
            "explanation": "Flooded commuter turning bay cleared during municipal dewatering sweep.",
            "rec": "Closed; re-check after next rain event.",
        },
    ]

    for item in demo_incidents:
        created = now - timedelta(days=item["days_ago"])
        resolved_at = (
            created + timedelta(hours=item["resolved_hours"])
            if item["status"] == IncidentStatus.FIXED.value and "resolved_hours" in item
            else None
        )
        photo_filename = f"demo_{item['complaint_id'].lower().replace('-', '_')}.jpg"
        generate_demo_incident_image(
            upload_dir / photo_filename,
            item["category"],
            item["title"],
            item["area"],
        )

        # Duplicate check against already inserted incidents
        dup_candidates, related_count = find_potential_duplicates(
            db,
            latitude=item["lat"],
            longitude=item["lng"],
            title=item["title"],
            description=item["description"],
            category=item["category"],
        )
        top_dup = dup_candidates[0] if dup_candidates and dup_candidates[0]["combined_score"] >= 0.50 else None

        p_score, p_breakdown = compute_priority_score(
            ai_urgency_score=item["urgency_score"],
            severity_level=item["urgency"],
            category=item["category"],
            affected_people_estimate=item["affected"],
            related_reports_count=related_count,
            created_at=created,
        )

        resolved_area = lookup_district_for_locality(item["area"]) or item["area"]
        resolved_locality = item["area"]

        inc = Incident(
            complaint_id=item["complaint_id"],
            title=item["title"],
            description=item["description"],
            category=item["category"],
            status=item["status"],
            area=resolved_area,
            locality=resolved_locality,
            address_hint=item["address_hint"],
            latitude=item["lat"],
            longitude=item["lng"],
            location_source="map_pin",
            hide_exact_location=True,
            photo_filename=photo_filename,
            photo_mime_type="image/jpeg",
            reporter_id=citizen.id,
            reporter_name="Demo Citizen Report",
            affected_people_estimate=item["affected"],
            urgency_level=item["urgency"],
            urgency_score=item["urgency_score"],
            priority_score=p_score,
            priority_breakdown=p_breakdown,
            possible_duplicate_of=str(top_dup["complaint_id"]) if top_dup else None,
            duplicate_confidence=float(top_dup["combined_score"]) if top_dup else None,
            duplicate_warning=f"Possible match with {top_dup['complaint_id']} ({top_dup['reason']})" if top_dup else None,
            related_reports_count=related_count,
            is_verified=item["verified"],
            verified_at=(created + timedelta(hours=2)) if item["verified"] else None,
            verified_by=admin.email if item["verified"] else None,
            admin_notes=item["notes"],
            is_demo_data=True,
            created_at=created,
            updated_at=resolved_at or created,
            resolved_at=resolved_at,
        )
        db.add(inc)
        db.flush()

        analysis = AIAnalysis(
            incident_id=inc.id,
            ai_source="fallback_heuristic",
            model_name="seeded-demo-assessment",
            water_problem_detected=True,
            detected_category=item["category"],
            severity_category=item["urgency"],
            urgency_score=item["urgency_score"],
            confidence_estimate=0.84,
            safety_concerns=item["safety"],
            visible_observations=item["obs"],
            explanation=item["explanation"],
            urgency_reasoning=(
                f"Demo evaluation baseline combining visible {item['category'].replace('_', ' ')} "
                f"severity and estimated impact ({item['affected']} citizens)."
            ),
            recommended_action=item["rec"],
            limitations_note="Seeded illustrative record for hackathon evaluation. Upload a real photo with GEMINI_API_KEY enabled for live multimodal Gemini inference.",
            raw_structured_json={"demo": True, "category": item["category"], "urgency_score": item["urgency_score"]},
            created_at=created,
        )
        db.add(analysis)
        db.add(
            AuditLog(
                incident_id=inc.id,
                entity_type="incident",
                entity_ref=inc.complaint_id,
                actor_email=admin.email,
                action="seeded_demo_record",
                details=f"Loaded illustrative Karachi demo report in {inc.area}.",
                created_at=created,
            )
        )

    # Seed realistic water tanker queue
    demo_tankers = [
        ("TK-2026-2001", "Salman Raza", "0300-5551101", "Orangi Town", "Sector 11.5, Lane 6 near Masjid", 24.9491, 66.9932, 3000, 12, "Medical clinic & surrounding homes", True, TankerStatus.DISPATCHED.value, "KWS-T-14", 0.5),
        ("TK-2026-2002", "Nadia Kamran", "0321-5552202", "Surjani Town", "Sector 7-A, Street 4", 25.0320, 67.0610, 2000, 6, "No supply line pressure for 5 days", True, TankerStatus.APPROVED.value, "KWS-T-09", 0.4),
        ("TK-2026-2003", "Bilal Ahmed", "0333-5553303", "North Nazimabad", "Block L, Street 8", 24.9355, 67.0378, 1500, 4, None, False, TankerStatus.QUEUED.value, None, 0.3),
        ("TK-2026-2004", "Farah Naz", "0345-5554404", "Lyari", "Agra Taj Colony, Block C", 24.8712, 66.9901, 2000, 9, "Community tank empty", False, TankerStatus.QUEUED.value, None, 0.25),
        ("TK-2026-2005", "Imran Qureshi", "0301-5555505", "Gulistan-e-Johar", "Block 14, Apartment Wing B", 24.9175, 67.1275, 5000, 28, "Apartment overhead tank exhausted", False, TankerStatus.QUEUED.value, None, 0.15),
        ("TK-2026-2006", "Zainab Tariq", "0312-5556606", "Korangi", "Sector 36-C, House 42", 24.8390, 67.1362, 1000, 2, None, False, TankerStatus.QUEUED.value, None, 0.1),
        ("TK-2026-2007", "Kamran Siddiq", "0300-5557707", "Malir", "Model Colony, Sheet 8", 24.8965, 67.1981, 2000, 7, None, False, TankerStatus.DELIVERED.value, "KWS-T-03", 1.8),
        ("TK-2026-2008", "Hina Yousuf", "0322-5558808", "Gulshan-e-Iqbal", "Block 6, Street 11", 24.9225, 67.1012, 1500, 4, None, False, TankerStatus.DELIVERED.value, "KWS-T-07", 2.4),
    ]
    for rid, name, phone, area, loc, lat, lng, gal, hh, reason, prio, st, code, days_ago in demo_tankers:
        created = now - timedelta(days=days_ago)
        delivered = (created + timedelta(hours=5.5)) if st == TankerStatus.DELIVERED.value else None
        resolved_t_area = lookup_district_for_locality(area) or area
        tr = TankerRequest(
            request_id=rid,
            requester_id=citizen.id,
            requester_name=name,
            phone=phone,
            area=resolved_t_area,
            locality=area,
            location_details=loc,
            latitude=lat,
            longitude=lng,
            quantity_gallons=gal,
            household_count=hh,
            priority_reason=reason,
            priority_flag=prio,
            status=st,
            assigned_tanker_code=code,
            admin_notes="Demo evaluation tanker record." if st != TankerStatus.QUEUED.value else None,
            delivered_at=delivered,
            is_demo_data=True,
            created_at=created,
            updated_at=delivered or created,
        )
        db.add(tr)

    db.commit()
