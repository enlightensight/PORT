# JNPT Mapping Playbook

This guide is for keeping lane/grid mapping accurate against satellite roads and live truck movement.

## 1) Open Mapping Console
- Open `http://localhost:3000/mapping`
- Enter admin key (`X-Admin-Key`) and click `Apply`
- Keep basemap on `Satellite`

## 2) Build Lanes From Real Driving
- In `Trace To Lane`:
  - select vehicle
  - set `lookback_minutes` (30-120)
  - set `min_speed_kmh` (2.0 recommended)
  - click `Load Trace`
- In lane section, set:
  - `lane_id` (example: `JNPT-MAIN-EW-01`)
  - lane metadata
- Click `Save Lane From Trace`

Notes:
- For tighter fit to road centerline, use lower `simplify_m` (1.5-3.0).
- Repeat for each primary internal road in both travel directions if needed.

## 3) Draw/Correct Lanes Manually
- Click `Draw Lane`
- Click on map to add lane vertices
- Use `Undo Point` for corrections
- Click `Save Drawn Lane`

Use this for missing roads not yet covered by telemetry traces.

## 4) Generate Yard Grids (Block/Row/Bay)
- Use `Auto Grid From Zone`
- Pick `zone_id` (ex: `YARD-A1`)
- Set:
  - `block_code` (ex: `A`)
  - rows/bays (ex: `6 x 16`)
- Click `Generate Grid Cells`

## 5) Validate Accuracy
- Check `Snap Quality` card:
  - `Avg lane dist` should trend low
  - `Within 10m` should trend high
- Validate live map:
  - trucks should stay on visible roads
  - `is_display_snapped` should be true for moving trucks on mapped roads

## 6) Recalibration Loop
- If trucks drift off-road:
  - reload latest traces
  - regenerate/re-save lane with lower simplification
  - optionally split a long lane into smaller logical lanes
- Recheck `Snap Quality` after 5-10 minutes of new telemetry.
