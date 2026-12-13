# NEEDLE'S EYE: story report

- skill roadside@1.0, 313 story frames (13.0 s)

## checks
✓ mint meets scarlet at (2, 56) at 3.2 s (start -2.5 s, solved)
✓ violet meets scarlet at (3, 73) at 3.8 s (start -1.5 s, solved)
✓ patrol brakes at 8.9 s: 9.5 m/s² (0.97 g) down to 25 km/h, then back on it
✓ patrol: lane offset -1.30…-0.65 m (+ = left)
✓ amber: lane offset +0.00…+0.80 m (+ = left)
✓ brush mint↔scarlet: closest 0.45 m side by side at 3.25 s (want 0 < gap ≤ 0.5 m; exact box-to-box; closing speed 140 km/h)
ℹ brush mint↔scarlet: alongside 3.12–3.33 s (6 frames)
✓ brush violet↔scarlet: closest 0.49 m side by side at 3.88 s (want 0 < gap ≤ 0.5 m; exact box-to-box; closing speed 133 km/h)
ℹ brush violet↔scarlet: alongside 3.75–3.96 s (6 frames)
✓ scarlet: top speed 97 km/h
✓ scarlet: peak lateral 0.00 g
✓ scarlet: peak longitudinal 0.00 g
✓ scarlet: stays on the road
✓ scarlet: clear of buildings and parked cars
✓ amber: top speed 36 km/h
✓ amber: peak lateral 0.04 g
✓ amber: peak longitudinal 0.00 g
✓ amber: stays on the road
✓ amber: clear of buildings and parked cars
✓ ice: top speed 36 km/h
✓ ice: peak lateral 0.00 g
✓ ice: peak longitudinal 0.00 g
✓ ice: stays on the road
✓ ice: clear of buildings and parked cars
✓ mint: top speed 43 km/h
✓ mint: peak lateral 0.00 g
✓ mint: peak longitudinal 0.00 g
✓ mint: stays on the road
✓ mint: clear of buildings and parked cars
✓ violet: top speed 36 km/h
✓ violet: peak lateral 0.00 g
✓ violet: peak longitudinal 0.00 g
✓ violet: stays on the road
✓ violet: clear of buildings and parked cars
✓ patrol: top speed 97 km/h
✓ patrol: peak lateral 0.04 g
✓ patrol: peak longitudinal 0.98 g
✓ patrol: stays on the road
✓ patrol: clear of buildings and parked cars
✓ hawk: top speed 105 km/h
✓ hawk: peak lateral 0.00 g
✓ hawk: peak longitudinal 0.20 g
✓ hawk: stays on the road
✓ hawk: clear of buildings and parked cars
✓ patrol goes sideways from 9.85 s: body yaw -29° over 0.65 s (skid; the path itself stays straight), back to straight over 0.70 s after 0.20 s (drift)
✓ squeeze scarlet between amber (left) and ice (right): closest 0.16 m left at 9.42 s, 0.30 m right at 9.12 s (want 0 < gap ≤ 0.45 m; exact box-to-box)
ℹ squeeze scarlet: alongside from 9.12 s to 9.88 s (0.79 s between the two)
ℹ squeeze scarlet: L mirror clipped at 9.25 s (gap 0.188 m < 0.2 m reach): folds back, 50 sparks over 10 frames
ℹ squeeze scarlet: R mirror clear (0.30 m ≥ 0.2 m reach)
✓ scarlet↔patrol: closest 13.6 m (f191)
✓ amber↔ice: closest 2.3 m (f220)
✓ amber↔mint: closest 29.2 m (f0)
✓ amber↔violet: closest 12.4 m (f0)
✓ amber↔patrol: closest 6.7 m (f259)
✓ ice↔mint: closest 29.6 m (f0)
✓ ice↔violet: closest 13.1 m (f0)
✓ ice↔patrol: closest 6.0 m (f258)
✓ mint↔violet: closest 12.2 m (f0)
✓ mint↔patrol: closest 1.7 m (f87)
✓ violet↔patrol: closest 1.8 m (f106)
✓ patrol trails scarlet by 18–79 m (gap 0.68→0.68 s)
✓ hawk trails scarlet by 15–27 m (gap 1.0→0.57 s)
✓ runner watches scarlet pass at f101, closest traffic to mark violet 4.48 m (need >1 m)
✓ friend watches scarlet pass at f102, closest traffic to mark violet 5.17 m (need >1 m)
✓ commuter watches patrol pass at f120, closest traffic to mark violet 4.58 m (need >1 m)

## events
- f0 (0.00 s) chase_start
- f78 (3.25 s) brush_mint
- f93 (3.88 s) brush_violet
- f101 (4.21 s) runner_pass
- f102 (4.25 s) friend_pass
- f120 (5.00 s) commuter_pass
- f219 (9.12 s) squeeze_in
- f222 (9.25 s) mirror_L
- f226 (9.42 s) squeeze_min
- f236 (9.83 s) patrol_slide
- f237 (9.88 s) squeeze_out
