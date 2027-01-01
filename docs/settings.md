# Settings

The table is written from the code (`python tools/readme_settings.py`).

## One setting at a time

Every setting is a fixed value, a random range or a list of choices:

```yaml
bike:
  trunk_angle: 42                  # fixed
  elbow_flexion: {uniform: [8, 55]}   # a new value for each rider
look:
  scene: {choice: [gym, road]}
```

The same seed always gives the same rider, and changing one setting leaves the others untouched.


## Look at a setting before making videos

```bash
synthlete photo cycling --sweep bike.trunk_angle=30,37,44 --skeleton     # one sheet of pictures: photos/sheet.jpg
```

![Same rider, three trunk angles, with the skeleton](trunk.jpg)
![Same rider, four viewpoints](viewpoints.jpg)
![Same rider, three builds](builds.jpg)
![Same rider, three cameras: roadside, following vehicle, drone](cameras.jpg)
![Haircuts](hair.jpg)
![The same rider in tight and in loose clothes](clothes.jpg)

Loose clothes are simulated: they hang, fold and swing with the movement. They never change the true angles.


## All the settings

A setting that you do not give takes its usual value. A setting that is out of range or misspelt is refused, with its name.

<!-- settings -->
<details><summary><b>All the settings: cycling</b></summary>

| Setting | Range | What it does |
|---|---|---|
| **Body** | | |
| `body.height` | 1.45 to 2.05 m | Height. Standing height |
| `body.bmi` | 17 to 36  | Build (BMI). Lean to heavy |
| `body.figure` | -1.2 to 1.2  | Figure. -1 = typical man, 1 = typical woman |
| `body.shape_spread` | 0 to 2  | Variety of proportions. 0 = average body, 1 = natural differences in limb length and width |
| **Position on the bike** | | |
| `bike.crank_length` | 0.15 to 0.185 m | Crank length. Goes with the height unless you set it |
| `bike.knee_flexion_min` | 15 to 55 ° | Knee at full extension. Sets the saddle height: a small angle is a high saddle |
| `bike.trunk_angle` | 5 to 65 ° | Trunk angle. From horizontal. Usual values: 28 to 52 on the hoods, 8 to 22 on the pads |
| `bike.back_rounding` | 0 to 65 ° | Back rounding. The lower back bends from standing, the pelvis does the rest of the lean. Usual values: 24 to 44 on the hoods, 44 to 62 on the pads |
| `bike.elbow_flexion` | 3 to 110 ° | Elbow flexion. Usual values: 8 to 55 on the hoods, 80 to 100 on the pads |
| `bike.saddle_setback` | 0.1 to 0.3 m | Saddle setback. Hips behind the bottom bracket. Goes with the height unless you set it |
| `bike.hand_width` | 0.06 to 0.48 m | Between the hands. Usual values: 0.36 to 0.44 on the hoods, 0.08 to 0.16 on the pads |
| `bike.pad_width` | 0.14 to 0.34 m | Between the elbows. Aero position only |
| `bike.forearm_tilt` | -5 to 35 ° | Forearm tilt. Aero position only. Hands higher than the elbows |
| `bike.toe_out` | -5 to 20 ° | Toes outwards |
| `bike.position` | road, aero | Hands |
| `bike.colour` | black, white, red, blue, green | Bike colour |
| **Movement** | | |
| `motion.cadence` | 45 to 125 rpm | Cadence |
| `motion.ankle_range` | 5 to 45 ° | Ankle movement. Total movement during a turn |
| `motion.ankle_phase` | 200 to 340 ° | Ankle timing. Crank angle where the ankle is the most extended |
| `motion.toe_down` | -5 to 35 ° | Toes down. Mean pitch of the foot |
| `motion.knee_out` | -0.05 to 0.08 m | Knees outwards. Mean sideways position |
| `motion.knee_sway` | 0 to 0.04 m | Knee sway. Sideways movement during a turn |
| `motion.knee_sway_phase` | 0 to 360 ° | Knee sway timing. Crank angle where the knee is the furthest out |
| `motion.pelvis_rock` | 0 to 8 ° | Pelvis rocking. Each way |
| `motion.standing_trunk` | 35 to 65 ° | Standing: trunk angle. From horizontal |
| `motion.standing_forward` | 0.08 to 0.26 m | Standing: hips forward. Ahead of their place on the saddle |
| `motion.standing_knee` | 8 to 35 ° | Standing: straightest knee |
| `motion.bike_lean` | 0 to 14 ° | Standing: bike lean. Each way, on the road only: a home trainer does not lean |
| `motion.hip_sway` | 0 to 0.05 m | Standing: hip sway. Over the pushing leg, each way |
| `motion.hip_bounce` | 0 to 0.035 m | Standing: hip rise. Each way, twice a turn |
| `motion.gaze` | -60 to 10 ° | Gaze. 0 = straight ahead, negative = down |
| `motion.asymmetry` | 0 to 3  | Left / right difference. 1 = natural |
| `motion.cycle_variability` | 0 to 3  | Turn to turn variation. 1 = natural |
| `motion.fatigue` | 0 to 2  | Fatigue. Drift until the end of the clip |
| `motion.duration` | 2 to 30 s | Duration |
| `motion.standing` | false, true | Out of the saddle |
| **Camera** | | |
| `camera.azimuth` | 10 to 170 ° | Viewpoint. 0 = from the front, 90 = from the side, 180 = from behind |
| `camera.height` | 0.3 to 2.5 m | Camera height |
| `camera.distance` | 2.4 to 6 m | Distance |
| `camera.field_of_view` | 35 to 90 ° | Field of view. Phone: about 60 to 70 |
| `camera.side` | left, right | Side filmed |
| `camera.type` | tripod, handheld, car, roadside, drone | Camera |
| `camera.fps` | 25, 30, 50, 60 | Frames per second |
| **Look** | | |
| `look.scene` | studio, lab, clinic, gym, home, workshop, road, track, path | Scenery |
| `look.skin` | very_light, light, medium, dark, very_dark | Skin |
| `look.hair` | bald, shaved, short, curly, bob, ponytail, bun, long | Hair |
| `look.hair_colour` | black, brown, blond, red, grey | Hair colour |
| `look.outfit` | black, white, bright, long_sleeves | Outfit |
| `look.fit` | tight, loose | Clothes |
| `look.glasses` | outdoors, true, false | Sports glasses |
| `look.lens` | smoke, orange, blue, green, pink | Lens colour |
| `look.helmet` | true, false | Helmet |
| `look.helmet_colour` | black, white, red, blue, green | Helmet colour |

</details>

<details><summary><b>All the settings: running</b></summary>

| Setting | Range | What it does |
|---|---|---|
| **Body** | | |
| `body.height` | 1.45 to 2.05 m | Height. Standing height |
| `body.bmi` | 17 to 36  | Build (BMI). Lean to heavy |
| `body.figure` | -1.2 to 1.2  | Figure. -1 = typical man, 1 = typical woman |
| `body.shape_spread` | 0 to 2  | Variety of proportions. 0 = average body, 1 = natural differences in limb length and width |
| **Movement** | | |
| `motion.speed` | 1.8 to 8 m/s | Speed. 3.3 m/s = 12 km/h |
| `motion.cadence` | 140 to 220 steps/min | Cadence. At the same speed, more steps are shorter steps |
| `motion.push_off` | 0.6 to 1.4  | Push-off. Low: small steps under the body. High: the leg pushes far behind |
| `motion.contact_time` | 0.8 to 1.25  | Contact time. 1 = usual for this speed |
| `motion.bounce` | 0.6 to 1.6  | Bounce. High: short contacts, long flights, the body rises more. A low cadence adds to it |
| `motion.overstride` | -0.05 to 0.12 m | Overstride. The foot lands further ahead of the body |
| `motion.stance_knee` | 30 to 55 ° | Knee during stance. Largest flexion with the foot on the ground, about. More if the leg would be too short |
| `motion.heel_kick` | 0.7 to 1.3  | Heel kick. Knee flexion of the swinging leg, 1 = usual for this speed |
| `motion.knee_lift` | 0.7 to 1.4  | Knee lift. 1 = usual for this speed |
| `motion.trunk_lean` | -3 to 20 ° | Trunk lean. Forwards, from vertical |
| `motion.trunk_sway` | 0 to 8 ° | Trunk sway. The chest leans from side to side, each way |
| `motion.trunk_rotation` | 0.3 to 2  | Shoulder rotation. 1 = usual |
| `motion.pelvis_sway` | 0 to 0.05 m | Hip sway. The hips move from side to side, each way |
| `motion.pelvic_drop` | 0 to 14 ° | Pelvic drop. On the side of the swinging leg |
| `motion.pelvis_rotation` | 0 to 15 ° | Pelvis rotation. Each way |
| `motion.pelvis_tilt_range` | 0 to 20 ° | Pelvis tilt. Forwards and back twice a stride, from end to end |
| `motion.step_width` | -0.06 to 0.18 m | Step width. Negative: the feet cross the middle line |
| `motion.toe_out` | -8 to 25 ° | Toes outwards |
| `motion.knee_in` | -0.02 to 0.05 m | Knees inwards. During stance |
| `motion.arm_swing` | 0.2 to 1.8  | Arm swing. 1 = usual for this speed |
| `motion.arms_across` | 0 to 2  | Arms across. 0 = hands straight ahead, 2 = they cross the middle of the body |
| `motion.elbows_out` | 0 to 35 ° | Elbows out. Arm away from the trunk |
| `motion.elbow_flexion` | 10 to 130 ° | Elbow flexion. Mean over a stride. Usual values: 60 to 110 |
| `motion.gaze` | -40 to 10 ° | Gaze. 0 = straight ahead, negative = down |
| `motion.asymmetry` | 0 to 3  | Left / right difference. 1 = natural |
| `motion.cycle_variability` | 0 to 3  | Step to step variation. 1 = natural |
| `motion.duration` | 2 to 30 s | Duration |
| `motion.run_length` | 3 to 14 m | Length of the run. When the runner crosses the picture: laboratory, or a fixed camera outdoors |
| `motion.foot_strike` | rearfoot, midfoot, forefoot | Foot strike |
| **Camera** | | |
| `camera.azimuth` | 10 to 170 ° | Viewpoint. 0 = from the front, 90 = from the side, 180 = from behind |
| `camera.height` | 0.3 to 2.5 m | Camera height |
| `camera.distance` | 2.4 to 6 m | Distance |
| `camera.field_of_view` | 35 to 90 ° | Field of view. Phone: about 60 to 70 |
| `camera.side` | left, right | Side filmed |
| `camera.type` | tripod, handheld, car, roadside, drone | Camera |
| `camera.fps` | 25, 30, 50, 60 | Frames per second |
| **Look** | | |
| `look.scene` | studio, lab, clinic, gym, home, workshop, road, track, path | Scenery |
| `look.treadmill` | false, true | Treadmill in the laboratory |
| `look.shoes` | white, black, red, blue, yellow, orange | Shoes |
| `look.skin` | very_light, light, medium, dark, very_dark | Skin |
| `look.hair` | bald, shaved, short, curly, bob, ponytail, bun, long | Hair |
| `look.hair_colour` | black, brown, blond, red, grey | Hair colour |
| `look.outfit` | black, white, bright, long_sleeves | Outfit |
| `look.fit` | tight, loose | Clothes |
| `look.glasses` | outdoors, true, false | Sports glasses |
| `look.lens` | smoke, orange, blue, green, pink | Lens colour |

</details>

<details><summary><b>All the settings: squat</b></summary>

| Setting | Range | What it does |
|---|---|---|
| **Body** | | |
| `body.height` | 1.45 to 2.05 m | Height. Standing height |
| `body.bmi` | 17 to 36  | Build (BMI). Lean to heavy |
| `body.figure` | -1.2 to 1.2  | Figure. -1 = typical man, 1 = typical woman |
| `body.shape_spread` | 0 to 2  | Variety of proportions. 0 = average body, 1 = natural differences in limb length and width |
| **Movement** | | |
| `motion.depth` | 30 to 140 ° | Depth. Knee flexion at the lowest point. 100 to 110: thighs almost horizontal |
| `motion.trunk_lean` | 0 to 65 ° | Trunk lean. At the lowest point, from vertical |
| `motion.back_rounding` | 0 to 40 ° | Back rounding. The lower back, at the lowest point. The pelvis does the rest of the lean |
| `motion.stance_width` | 0.14 to 0.8 m | Between the feet |
| `motion.toe_out` | -8 to 45 ° | Toes outwards |
| `motion.knees_in` | -0.04 to 0.08 m | Knees inwards. At the lowest point. 0 = in line with the feet |
| `motion.heel_rise` | 0 to 25 ° | Heel rise. At the lowest point |
| `motion.hip_shift` | -0.06 to 0.06 m | Shift to one side. At the lowest point. Positive = to the left |
| `motion.balance` | -0.04 to 0.06 m | Weight forwards. 0 = above the middle of the feet |
| `motion.pelvic_drop` | -6 to 14 ° | Pelvic drop. One leg only. On the side of the free leg |
| `motion.arms_front` | 15 to 110 ° | Arms in front. 90 = horizontal |
| `motion.arms_apart` | 0 to 35 ° | Arms apart. Overhead only |
| `motion.arm_drop` | 0 to 45 ° | Arms falling forwards. Overhead only, at the lowest point |
| `motion.grip_width` | 0.6 to 1.05 m | Between the hands. Barbell only |
| `motion.load` | 20 to 140 kg | Barbell. Bar and plates. A heavy bar moves the hips forwards |
| `motion.down_time` | 0.4 to 4 s | Way down |
| `motion.pause` | 0 to 2 s | Pause at the bottom |
| `motion.up_time` | 0.4 to 4 s | Way up |
| `motion.rest` | 0 to 3 s | Rest between squats |
| `motion.gaze` | -50 to 15 ° | Gaze. 0 = straight ahead, negative = down |
| `motion.asymmetry` | 0 to 3  | Left / right difference. 1 = natural |
| `motion.cycle_variability` | 0 to 3  | Squat to squat variation. 1 = natural |
| `motion.fatigue` | 0 to 2  | Fatigue. Each squat is a little less deep |
| `motion.duration` | 2 to 30 s | Duration |
| `motion.kind` | two_legs, overhead, barbell, single_leg | Kind of squat |
| `motion.leg` | left, right | Leg on the ground |
| `motion.free_leg` | behind, front | Other leg |
| `motion.stick` | true, false | Stick in the hands |
| **Camera** | | |
| `camera.azimuth` | 10 to 170 ° | Viewpoint. 0 = from the front, 90 = from the side, 180 = from behind |
| `camera.height` | 0.3 to 2.5 m | Camera height |
| `camera.distance` | 2.4 to 6 m | Distance |
| `camera.field_of_view` | 35 to 90 ° | Field of view. Phone: about 60 to 70 |
| `camera.side` | left, right | Side filmed |
| `camera.type` | tripod, handheld, car, roadside, drone | Camera |
| `camera.fps` | 25, 30, 50, 60 | Frames per second |
| **Look** | | |
| `look.scene` | studio, lab, clinic, gym, home, workshop, road, track, path | Scenery |
| `look.shoes` | white, black, red, blue, yellow, orange | Shoes |
| `look.skin` | very_light, light, medium, dark, very_dark | Skin |
| `look.hair` | bald, shaved, short, curly, bob, ponytail, bun, long | Hair |
| `look.hair_colour` | black, brown, blond, red, grey | Hair colour |
| `look.outfit` | black, white, bright, long_sleeves | Outfit |
| `look.fit` | tight, loose | Clothes |
| `look.glasses` | outdoors, true, false | Sports glasses |
| `look.lens` | smoke, orange, blue, green, pink | Lens colour |

</details>
<!-- /settings -->
