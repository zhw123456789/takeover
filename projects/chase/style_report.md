# styles: chase

styles: event_sync_cut, split, split, speed_ramp, transition, grade

## checks
✓ segments tile the story
✓ average shot length 1.07 s (target 1.07 s), 14 shots, 15.0 s
✓ longest stretch without a wide/anchor: 4.4 s (≤ 8 s keeps the geography)
✓ every cut shot passes its own checks
✓ [event_sync_cut] cut I_Choice__S4r → J_Shear__S4r on event:mirror_L: outgoing last frame f221.87, incoming first f222.00, event f222.00
✓ [event_sync_cut] angle change across the sync cut 38° (≥ 30° reads as a new camera, not a jump)
✓ [split] at most 2 panels on screen at any time
✓ [split] single picture → two-up at 2.29 s (cut) → single picture at 3.25 s
✓ [split] phase 1 C_Close | C_Reverse__S2s1: 23 screen frames, story frames identical in both panels
✓ [split] at most 2 panels on screen at any time
✓ [split] single picture → two-up at 8.62 s (slide 4 frames) → single picture at 9.95 s
✓ [split] phase 1 I_Choice__S4r | I_Face__S4r: 32 screen frames, story frames identical in both panels
✓ [speed_ramp] 3 segment(s) carry the ramp: I_Choice__S4r, J_Shear__S4r, K_Fire__S4r
✓ [speed_ramp] ramp window: 1.58 s of story plays in 3.58 s on screen
✓ [transition] fade out to black at 15.00 s (story f312, M_Lock): 9 frames (0.38 s)
✓ [transition] through black: no overlap needed (one shot)
✓ [transition] [grammar] 0 non-fade transition(s) in a 15.0 s film
✓ [grade] graded teal_orange 0.53 + saturation 0.04 + grain 0.19 + vignette 0.32 on 14 segments (15.0 s, the whole film)
✓ [grammar] rhythm: shot lengths vary 0.40 (std/mean; < 0.35 feels metronomic), 0.50–1.96 s, trend getting longer
✓ [grammar] shot size: 11/13 cuts change size (wide, wide, close, medium, wide, medium, wide, wide, close, wide, medium, wide…); same size: ['A_Rush→A_Hunt', 'F_Blues→G_Walls'] → try scale_ladder
✓ [grammar] cutting on action: 4/13 cuts within 8 frames of an action event
✓ [grammar] reactions: 3/3 key events get a reaction cut within 1.5 s
✓ [grammar] geography: 3 wide/anchor cuts, longest stretch without one 4.4 s
✓ [grammar] axis: 0 line crossing(s)

## timeline
-   0.00 s  0.50 s  A_Rush                                           Tyre and tail light at street level
-   0.50 s  1.17 s  A_Hunt                                           Follow the searchlight down to the two cars
-   1.67 s  0.62 s  B_Eyes                                           The driver holds his line
-   2.29 s  0.96 s  C_Close                          split           two-up 1/1: PURSUIT | PASS, same story frame
-   3.25 s  0.67 s  D_Thread                                         The second near miss
-   3.92 s  1.12 s  E_Flinch                                         The crowd recoils behind two wipes of traffic
-   5.04 s  1.00 s  F_Blues                                          Police lights rush the lens
-   6.04 s  1.92 s  G_Walls                                          Compress the street until the trucks become walls
-   7.96 s  0.67 s  H_Line                                           Snap into the only gap
-   8.62 s  1.33 s  I_Choice__S4r                    split           two-up 1/1: GAP | DRIVER, same story frame · speed ramp ×4 on event:mirror_L
-   9.96 s  1.17 s  J_Shear__S4r                     event_sync_cut  sync cut: in on event:mirror_L itself · speed ramp ×4 on event:mirror_L
-  11.12 s  1.08 s  K_Fire__S4r                      speed_ramp      Break out under the sparks · speed ramp ×4 on event:mirror_L
-  12.21 s  0.83 s  L_Brake                                          The patrol car falls away
-  13.04 s  1.96 s  M_Lock                                           Still under the searchlight
