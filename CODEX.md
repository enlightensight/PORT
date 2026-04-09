
PROOF OF CONCEPT
TECHNICAL SOLUTION SCOPE
Port ITV & RTG Real-Time Tracking & Monitoring Platform truck tracking,Container tracking,and gate pass in side port

Objective: Demonstrate live ITV/RTG tracking, TOS job correlation, and real-time operational dashboard to JNPT port authority for Phase 1 development approval.

Prepared by	Anronix Solutions
Prepared for	JNPT Port Authority / JM Baxi
Document Version	1.0  |  March 2026
POC Duration	5 Weeks

CONFIDENTIAL  —  For evaluation purposes only.
 
 
Table of Contents


 
POC Objective & Demonstration Strategy

What This POC Proves
This Proof of Concept is designed to demonstrate a single, clear proposition to JNPT stakeholders:

CORE PROPOSITION
We can track every ITV and RTG in real time on a live map, correlate their actual position against TOS job assignments, and surface deviations, idle vehicles, and operational anomalies instantly — all through a browser-based dashboard that any control room operator can use without training.

POC Strategy
The POC is deliberately scoped to be narrow but deeply functional. Rather than showing many features at a surface level, we demonstrate fewer features with full production-quality depth. This approach lets stakeholders evaluate real operational value, not slideware.

Principle	Application in POC
Small Fleet, Full Depth	5 ITVs + 2 RTGs instrumented with live tracking. Every feature works end-to-end on these vehicles — not simulated, not mocked.
Real Data, Real Devices	Agent runs on actual Zebra rugged devices in the field. GPS data comes from real port movement. TOS job data is either live or replayed from actual historical TOS exports.
Demo-Ready Dashboard	The dashboard is the deliverable. Stakeholders walk into the control room, see a live map with moving vehicles, click any ITV, and see its job status. This is what they approve or reject.
Stakeholder Scenarios	We prepare 4 specific demo scenarios that mirror real operational problems. Each scenario demonstrates a capability and ends with a measurable outcome.
 
POC Scope Definition

In Scope

#	Feature	POC Scope Detail
1	Real-Time ITV Tracking	Live GPS position of 5 ITVs displayed on a map in real time. Position updates every 2–3 seconds on dashboard. Vehicle status indicators: moving, idle, offline.
2	Real-Time RTG Tracking	Live GPS position of 2 RTGs on the same map. RTG status: active (moving), idle, offline. RTGs rendered distinctly from ITVs on the map.
3	TOS Job Correlation	Each ITV’s current TOS job assignment displayed alongside its live position. Visual indicator showing whether the ITV is heading toward the correct pickup/drop zone or deviating. Job data sourced from TOS via API, DB view, or imported CSV (whichever JNPT can provide fastest for POC).
4	Zone Geofencing	Port divided into key operational zones: berth area, yard blocks (at least 4–6 blocks), parking/staging area. System detects and displays which zone each vehicle is in. Zone entry/exit events logged.
5	Operational Alerts	Three alert types demonstrated: (a) ITV deviating from assigned job zone for > 3 min, (b) ITV idle with active job for > 5 min, (c) Vehicle offline / no signal for > 2 min. Alerts appear as real-time popups on dashboard.
6	Vehicle Detail Panel	Click any vehicle on map to see: driver name, vehicle ID, current speed, current zone, assigned job details (container, pickup, drop), time since last movement, historical breadcrumb trail for current shift.
7	Historical Replay	Select any vehicle and replay its movement path for the past 24 hours with playback controls. Overlay job assignments and zone transitions on the timeline.
8	Fleet Summary KPIs	Dashboard header showing: total active vehicles, total idle, vehicles with active alerts, average time-on-job for current shift.

Out of Scope (POC)
The following are explicitly excluded from the POC and reserved for Phase 1 full development:

Excluded Item	Reason for Exclusion
Fuel monitoring & analytics	Separate development track. Requires OBD-II hardware integration and longer data collection period for baseline.
Full fleet rollout (200+ ITVs)	POC validates with 5+2 vehicles. Full fleet deployment is a Phase 1 delivery activity post-approval.
Route optimization / ML	Requires historical data accumulation. Phase 2+ capability.
High-availability / redundancy	POC runs on single-server deployment. HA architecture is Phase 1 production requirement.
Admin console / user management	POC uses pre-configured accounts. Full RBAC and admin console are Phase 1 items.
Mobile app	Dashboard is responsive and works on mobile browsers. Native app is a Phase 2 consideration.
3D / Digital Twin visualization	2D/2.5D map is the primary interface. 3D is a presentation-layer upgrade after core tracking is stable.
 
POC Technical Architecture

Architecture Overview
The POC uses the same architectural patterns as the full production system but deployed on a minimal hardware footprint. This ensures the POC is not throwaway code — it directly evolves into the production platform.

KEY DESIGN DECISION
The POC architecture is a subset of the production architecture, not a separate prototype. Every component built for the POC carries forward into Phase 1. Zero throwaway work.

Component Stack

Layer	Component	Technology	POC Config
Edge	ITV/RTG Agent App	Kotlin (Android) or .NET (Windows)	Installed on 7 Zebra devices
	GPS Capture Module	Android Fused Location / Windows Location API	1 Hz capture rate, 3-sec dashboard refresh
	Local Buffer (offline storage)	SQLite	24-hour buffer capacity
Ingestion	MQTT Broker	Mosquitto (lightweight, POC-grade)	Single instance, TLS enabled
	TOS Connector	Python service	Polls TOS or reads CSV import every 10 sec
Processing	Tracking Engine	Python (FastAPI + asyncio)	Single process, handles 7 vehicles
	Job Correlation Service	Python (FastAPI)	Merged with Tracking Engine for POC
	Alert Engine	Python (rule-based)	3 alert types, in-dashboard delivery
	Geofence Processor	PostGIS spatial queries	Pre-loaded zone polygons for JNPT
Data	Database	PostgreSQL 16 + PostGIS + TimescaleDB	Single instance, 500GB SSD
	Live State Cache	Redis 7	Single instance
Presentation	Operations Dashboard	React + MapLibre GL JS + WebSocket	Served via Nginx, accessible on LAN

Data Flow (POC)

TELEMETRY PIPELINE
Zebra Device (GPS @ 1 Hz)  →  MQTT (QoS 1, TLS)  →  Tracking Engine  →  PostgreSQL/TimescaleDB (persist) + Redis (live state)  →  WebSocket  →  Dashboard  TOS System  →  TOS Connector (REST/CSV poll)  →  Job Correlation  →  Redis (job-vehicle mapping)  →  WebSocket  →  Dashboard  End-to-end latency target: < 3 seconds from GPS fix to dashboard icon movement.

POC vs Production: What Scales Later

Component	POC (5+2 Vehicles)	Production (200+ Vehicles)
MQTT Broker	Mosquitto (single instance)	EMQX cluster (10M+ msg/sec capacity)
Event Streaming	Direct MQTT → Service (no Kafka)	MQTT → Kafka → Services (partitioned)
Processing Services	Merged into 1–2 Python processes	Separate microservices (Go + Python) on K3s
Database	Single PostgreSQL instance	Dedicated TimescaleDB + PostgreSQL, replicated
Server	1x server or laptop for demo	2x app servers (HA) + 1x DB server
Dashboard	Same React + MapLibre app	Same app — Deck.gl added for large fleet rendering
 
Edge Agent Specification

The agent app is the only software that runs on the Zebra device. It is a background service with minimal UI — the driver’s primary interface remains the existing TOS application. The agent silently captures and transmits location data.

Agent Behavior

Behavior	Detail
Startup	Agent auto-starts on device boot. Runs as a persistent background service. No driver interaction required. Device registers with server using pre-configured vehicle_id and auth token.
GPS Capture	Captures GPS fix every 1 second using device’s built-in GPS. Each fix includes: latitude, longitude, heading, speed, HDOP (accuracy), timestamp. Discards fixes with HDOP > 5.0 (poor quality).
Transmission	Publishes to MQTT broker every 2 seconds (every 2nd GPS fix) when vehicle is moving (speed > 2 km/h). Drops to every 10 seconds when idle (speed < 2 km/h). Topic: port/jnpt/{vehicle_type}/{vehicle_id}/telemetry
Offline Mode	If MQTT connection drops, all GPS fixes are buffered to local SQLite database. On reconnect, buffered data is transmitted in chronological order with original timestamps before resuming live transmission. Buffer capacity: 24 hours at 1 Hz.
Resource Usage	Target: < 5% CPU, < 50MB RAM, < 100MB storage. GPS is already active for TOS navigation, so no additional battery impact. MQTT payload: ~200 bytes/message.
Status Indicator	Small persistent notification showing connection status: green dot = connected, yellow = buffering offline, red = GPS unavailable. Driver does not need to interact with it.

Telemetry Message Format
Compact JSON transmitted over MQTT:

Field	Type	Example / Notes
vid	string	"ITV-047" — matches TOS vehicle identifier
ts	int64	1711036800000 — Unix ms, device clock (NTP synced)
lat	float64	18.9520143 — WGS84, 7 decimal places
lng	float64	72.9512374
hdg	float32	145.2 — compass bearing in degrees
spd	float32	18.5 — speed in km/h
acc	float32	1.2 — HDOP value (lower = better)
zn	string|null	"YARD-B3" — edge-computed zone (if geofence loaded)
 
Dashboard Specification

The dashboard is the primary deliverable of the POC. It is what stakeholders will see, interact with, and evaluate. Every design decision prioritizes clarity and immediate comprehension for port operations staff.

Dashboard Layout

DASHBOARD WIREFRAME LAYOUT
┌─────────────────────────────────────────────────────────────────┐
│  [KPI BAR]  Active: 5  |  Idle: 2  |  Alerts: 1  |  Avg Job: 12m  │
├─────────────────────────────────────────────────────────────────┤
│                                                    │  VEHICLE   │
│          LIVE MAP (MapLibre GL)                     │  LIST      │
│          [satellite + vector overlay]                │  PANEL     │
│          [vehicle icons + zone boundaries]           │            │
│          [click vehicle → detail popup]              │  ITV-047 ● │
│                                                    │  ITV-023 ○ │
│                                                    │  RTG-04  ● │
├────────────────────────────────────────────────────┴────────────┤
│  [ALERT FEED]  ⚠ ITV-023 idle 6m with Job #4812  |  ⚠ ITV-... │
└─────────────────────────────────────────────────────────────────┘

Map Visualization Details
•	Base Map: Satellite imagery with vector road/building overlay. MapLibre GL JS with OpenStreetMap tiles or JNPT-provided port map if available.
•	Vehicle Icons: Directional arrow icons that rotate with vehicle heading. Color-coded: green = active/moving, yellow = idle, red = alert state, grey = offline. ITV and RTG use distinct icon shapes.
•	Zone Overlays: Semi-transparent polygon overlays for each geofenced zone (berth, yard blocks, parking). Zone labels visible at appropriate zoom levels.
•	Vehicle Click Popup: Clicking a vehicle opens a detail card showing: vehicle ID, driver, speed, zone, active job (container ID, pickup → drop), time in current state, and a breadcrumb trail of recent positions.
•	Job Correlation Visual: When a vehicle with an active job is selected, the map draws: (a) a marker at the pickup zone, (b) a marker at the drop zone, (c) a dashed line showing the expected path, (d) a solid line showing the actual path taken. Green if on-track, orange if deviating.

Alert Feed
A horizontal scrolling alert bar at the bottom of the dashboard. Each alert shows severity icon, vehicle ID, alert type, and time since trigger. Clicking an alert centers the map on that vehicle and opens its detail popup.
 
Stakeholder Demo Scenarios

The POC demonstration is structured around four scenarios that mirror real operational situations. Each scenario is designed to be shown live — not as screenshots or slides — with vehicles moving in real time on the dashboard.

Scenario 1: Live Fleet Visibility

Aspect	Detail
Setup	All 7 vehicles (5 ITVs + 2 RTGs) are operating normally in the port.
What We Show	Open the dashboard. All 7 vehicles visible on the map, moving in real time. Zoom in to see individual vehicles navigating yard lanes. Click on any ITV to see its details. Show RTGs positioned at their gantry locations.
Key Message	"Right now, at this moment, you can see exactly where every vehicle is. No radio calls needed."
Duration	3–4 minutes

Scenario 2: Job Assignment Tracking

Aspect	Detail
Setup	TOS assigns a container pickup job to ITV-047. The job says: pick up container MSKU1234567 from Berth B2, deliver to Yard Block C4.
What We Show	On the dashboard, click ITV-047. The detail panel shows the active job. The map draws pickup marker at B2, drop marker at C4, and a dashed expected path. As the ITV moves, its actual path (solid line) is drawn. Status shows "ON TRACK" in green. When ITV reaches C4, status changes to "JOB COMPLETED" and job clears.
Key Message	"You can see not just where the ITV is, but what it should be doing and whether it’s doing it."
Duration	5–6 minutes (real-time vehicle movement)

Scenario 3: Deviation Alert

Aspect	Detail
Setup	ITV-023 has an active job to go to Yard Block A2, but the driver takes a detour through the parking area (perhaps for an unauthorized break or wrong turn).
What We Show	Dashboard is running normally. After ITV-023 has been in the wrong zone for 3 minutes, the alert bar flashes: "⚠ HIGH: ITV-023 deviating from Job #4812 — in PARKING zone, expected at YARD-A2". ITV-023’s icon turns red on the map. Click the alert to see its path diverging from the expected route.
Key Message	"The system catches what manual monitoring misses. You know about the deviation in 3 minutes, not 30."
Duration	4–5 minutes

Scenario 4: Historical Replay & Pattern Analysis

Aspect	Detail
Setup	A shift supervisor wants to review yesterday’s operations for ITV-047 to understand why a specific container delivery was delayed.
What We Show	Switch to Replay view. Select ITV-047, choose yesterday’s date. The map replays the vehicle’s full shift path with a timeline scrubber. Job assignments appear and disappear along the timeline. The supervisor can see where the vehicle spent time idle, which routes it took, and correlate delays with specific job segments.
Key Message	"Every movement is recorded. You can audit any vehicle, any day, and understand exactly what happened."
Duration	3–4 minutes

Total Demo Duration: 15–20 minutes live demonstration + 10 minutes Q&A
 
TOS Integration for POC

TOS integration is critical for the Job Correlation feature. However, getting full API access to a production TOS system during a POC can be slow. We design for three tiers of integration, and the POC works with whichever tier JNPT can provide:

Tier	Method	How It Works	POC Readiness
Tier 1 (Best)	Live TOS API	Real-time REST API polling every 10 seconds. Fetches active job-to-vehicle mappings directly from TOS.	Requires JNPT IT to provide API endpoint + credentials. 2–3 weeks lead time.
Tier 2	TOS Database View	Read-only SQL connection to a TOS staging table or view that contains current job assignments.	Requires JNPT DBA to create a view. 1–2 weeks lead time.
Tier 3 (Fallback)	CSV/Excel Import	JNPT exports a daily job assignment file (CSV) from TOS. We import it into our system. For live demo, we use a curated dataset of realistic job assignments mapped to the 5 POC vehicles.	No JNPT IT dependency. Can start immediately. Sufficient to demonstrate all correlation features.

RECOMMENDATION
Start POC development with Tier 3 (CSV import) immediately. In parallel, request Tier 1 or Tier 2 access from JNPT IT. If live TOS access arrives before demo day, we switch over. If not, the CSV-based demo is fully functional and equally impressive to stakeholders. The correlation logic is identical regardless of data source.

TOS Data Fields Required
Regardless of integration tier, we need the following fields per job assignment:

Field	Type	Notes
job_id	string	Unique TOS job identifier
vehicle_id	string	Must match the vehicle_id configured in our agent (e.g., ITV-047)
container_id	string	Container number for display purposes
pickup_zone	string	Zone/bay identifier where container is picked up (e.g., BERTH-B2)
drop_zone	string	Zone/bay identifier for container drop-off (e.g., YARD-C4)
assigned_at	datetime	Timestamp when TOS assigned this job
priority	string/int	Optional. Job priority level if available.
 
POC Implementation Timeline

The POC is delivered in 5 weeks with a clear weekly milestone cadence:

Week	Phase	Deliverables	Milestone
1	Setup & Edge Agent	Day 1–2: 
Server setup (PostgreSQL, Redis, Mosquitto, Nginx). Port zone geofence polygons configured. 
Day 3–5: 
Edge agent development and deployment to 7 Zebra devices. GPS capture, MQTT transmission, offline buffering. First telemetry data flowing to server.	Telemetry Live
2	Tracking Engine & Dashboard (Map)	Day 1–3: 
Tracking engine processes MQTT feed, writes to TimescaleDB, publishes to Redis live state. Geofence evaluation via PostGIS. 
Day 4–5: 
Dashboard v1: live map with vehicle icons moving in real time. Vehicle list panel. Click-to-detail popup. Zone overlays.	Live Map Working
3	Job Correlation & Alerts	Day 1–2: 
TOS Connector (CSV import or API). Job data ingestion and vehicle-job mapping in Redis. 
Day 3–4: 
Job Correlation Service: expected-vs-actual computation, deviation detection, status inference. 
Day 5: 
Alert Engine: 3 alert types (deviation, idle-with-job, offline). Alert feed on dashboard.	Job Tracking Live
4	Replay, KPIs & Polish	Day 1–2: 
Historical replay view with timeline scrubber and playback controls. 
Day 3: 
KPI bar (fleet summary metrics). Job board view with expected-vs-actual path drawing. 
Day 4–5: 
Dashboard UI polish. Responsive layout. Loading states. Error handling. Edge cases.	Feature Complete
5	Testing, Rehearsal & Demo	Day 1–2: 
End-to-end testing with all 7 vehicles. Stress testing offline/reconnect. Alert trigger validation. 
Day 3: 
Demo rehearsal. Script the 4 stakeholder scenarios. Prepare backup plans (pre-recorded data if live vehicles are unavailable on demo day). 
Day 4–5: 
Stakeholder demonstration.	DEMO DAY

Parallel Track: TOS Access
While development proceeds with CSV-based job import, the following runs in parallel:

•	Week 1: Submit formal TOS API/DB access request to JNPT IT with required fields specification.
•	Week 2–3: If access granted, build and test live TOS connector. If not, continue with CSV import.
•	Week 4: Decision point: demo with live TOS data or curated CSV dataset. Either is fully functional.
 
Prerequisites & Dependencies

What We Need from JNPT

#	Requirement	Detail	When Needed
1	7 Zebra Devices	Access to 5 ITV-mounted and 2 RTG-mounted Zebra rugged computers for agent installation. Devices must have GPS hardware and WiFi/cellular connectivity.	Before Week 1
2	Vehicle Identifiers	List of vehicle IDs for the 5 ITVs and 2 RTGs as they appear in TOS. Required for job-vehicle mapping.	Before Week 1
3	Port Zone Map	Map or satellite image of the port with labeled zones (berths, yard blocks, parking, fuel station). We use this to create geofence polygons. Can be a PDF, CAD export, or even an annotated Google Earth screenshot.	Before Week 1
4	Server / Compute	One server or workstation on-site (or a VM) with: 8+ cores, 32GB RAM, 500GB SSD, Linux (Ubuntu 22+). Network accessible from Zebra devices and control room terminals.	Before Week 1
5	Network Connectivity	WiFi or 4G/LTE connectivity in port operational areas sufficient for Zebra devices to reach the server. MQTT traffic: ~200 bytes every 2 seconds per device.	Before Week 1
6	TOS Job Data (any format)	Either: (a) API access to TOS, (b) read-only DB view, or (c) a CSV export of recent job assignments with vehicle_id, job_id, container, pickup zone, drop zone, timestamp.	Before Week 3
7	Control Room Access	Access to a control room terminal or large display for demo day setup and rehearsal.	Week 5

What We Provide

•	Full development and deployment of all POC software (edge agent, backend services, dashboard)
•	Geofence polygon creation from provided port maps
•	On-site installation of agent on Zebra devices
•	Server setup and configuration
•	Demo preparation, rehearsal, and live demonstration to stakeholders
•	POC documentation including technical handover notes
 
POC Success Criteria

The POC is evaluated against specific, measurable criteria. These criteria are agreed upon with JNPT stakeholders before development begins, so the demo has clear pass/fail benchmarks.

#	Criterion	Measurement	Target
1	Real-time position accuracy	Vehicle position on dashboard matches physical location on the ground	< 5 meter deviation
2	Dashboard latency	Time from vehicle GPS fix to icon movement on dashboard	< 3 seconds
3	Vehicle tracking uptime	Percentage of operating hours where vehicle position is current (not stale/offline)	> 95%
4	Job correlation accuracy	Correct identification of which job each ITV is executing, verified against TOS records	> 90%
5	Deviation alert accuracy	Alerts fired correctly (true positives) vs. false alarms (false positives)	< 10% false positive
6	Offline resilience	After deliberate 10-minute connectivity loss, all buffered data syncs correctly with accurate timestamps	100% data recovery
7	Historical replay completeness	Replay of any vehicle’s shift shows continuous path without gaps > 30 seconds	Pass / Fail

Approval Decision Framework
Following the demo, the stakeholder decision is framed as:

DECISION GATE
If the POC meets the success criteria above, the recommendation is to proceed with Phase 1 full development: deployment across the entire ITV and RTG fleet (200+ vehicles), production-grade infrastructure (HA, redundancy), full admin console with RBAC, and extended analytics capabilities. Phase 1 scope, timeline, and commercial terms are presented as a separate proposal upon POC approval.

