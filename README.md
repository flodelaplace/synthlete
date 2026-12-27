# Synthlete

**Synthetic sports videos with true joint angles from OpenSim.**

Choose an athlete, a movement, a camera and a place. Synthlete makes the video and gives the joint angles that go with
it, computed by OpenSim on a skeleton sized for that athlete. Use it to measure how well software reads human movement
from video.

![A synthetic rider, the OpenSim skeleton inside the body, and the joint angles](docs/hero.gif)

*Left: the video to analyse. Right: the OpenSim skeleton of the same rider. Below: the true angles.*

> **Early version.** Cycling, running and squats work from start to finish. Other sports will follow.

## Why

Checking a markerless system in a laboratory takes cameras, markers and volunteers, and only a few conditions can be
tried. Here the truth is known by construction, and one thing can change at a time: the viewpoint, the clothes, the
saddle height. Most synthetic datasets give the raw joint rotations of an animation character. Synthlete gives
**biomechanical angles**, in the conventions of a published OpenSim model, so they compare directly with a `.mot` file.

![Twelve riders drawn at random](docs/athletes.jpg)

*Twelve riders drawn at random with the default settings. None was picked or removed.*

## Install

Python 3.13 is needed to make videos (Blender's Python package requires it). Linux or Windows. A graphics card is
strongly recommended for rendering.

```bash
git clone https://github.com/flodelaplace/synthlete
cd synthlete
pip install -e ".[generate]"
synthlete setup      # downloads the body model and the OpenSim model, about 750 MB, once
synthlete doctor     # says what is ready on this machine
```

Scoring alone works with any Python from 3.10: `pip install -e .`

## Make a clip

### With the page

```bash
synthlete ui
```

![The page: settings on the left, live athlete on the right](docs/page.png)

Move the settings, turn the athlete around, press **Make the video**. The page runs on your computer only.

### With commands

```bash
synthlete generate cycling -n 10 --seed 1          # ten random riders
synthlete generate running -n 10 --seed 1          # ten random runners
synthlete generate squat_barbell -n 10             # ready too: cycling_aero, cycling_standing, squat, squat_overhead, squat_single_leg
synthlete generate my_settings.yaml -n 10          # with your own settings
synthlete photo cycling -n 12                      # pictures only, to look before rendering
synthlete generate cycling --sweep camera.azimuth=30:90:15     # same rider, only the viewpoint changes
synthlete generate cycling --cameras 4 --desync 0.3            # four fixed cameras, not quite started together
```

A clip of 8 seconds at 720p takes about 5 to 10 minutes on a laptop with an RTX 3500 Ada (1 to 2 seconds per picture),
and half as much again with the review video. `--no-review` skips it, `--quality preview` is about three times faster.

Each clip is a folder:

| File | What it holds |
|---|---|
| `video.mp4` | The video to analyse |
| `angles.mot` | **The truth**: OpenSim angles in degrees, for every picture |
| `review.mp4` | Video, skeleton and curves together, to check with your own eyes |
| `model.osim`, `markers.trc` | The scaled OpenSim model and the landmarks, to run your own analysis |
| `points.npz` | Joint centres in 3D (metres) and in the picture (pixels), and whether the whole athlete is in the picture |
| `events.csv` | Running: when each foot lands and leaves the ground |
| `camera.json` | Lens, position and orientation of the camera for every picture (one camera) |
| `videos/`, `calibration/`, `views.mp4` | With several cameras: one video each, the matrices, and all the views together |
| `settings.yaml` | Everything needed to make the same clip again |

### Make a batch

Random draws and grids can be mixed. This makes 5 athletes × 3 viewpoints × 2 kinds of clothes = 30 clips:

```bash
synthlete generate cycling -n 5 --sweep camera.azimuth=30,60,90 --sweep look.fit=tight,loose
```

The same in a settings file is `azimuth: {each: [30, 60, 90]}`, and in the page the button **All of**. Each athlete keeps
the same body, movement and place through all the variants, so a difference comes from the setting alone. `index.csv` lists
every clip with its settings. Stop when you like: the same command goes on where it stopped.

### Several cameras, as in a laboratory

![Four fixed cameras in a laboratory](docs/multicamera.jpg)

```yaml
cameras: {count: 4, distance: 3.4, height: 1.2, desync: 0.3}   # spread all around
```
```yaml
cameras:                                                        # or one by one
  - {azimuth: 45, distance: 3.4, height: 1.2}
  - {azimuth: -45, distance: 3.4, height: 1.2, delay: 0.12}     # starts 0.12 s late
```

In the page, drag the cameras on a plan. Up to 24 fixed cameras film the same instant of the same movement. With a start
delay, each camera sees the movement at its own time, down to a fraction of a picture, to test synchronisation too.
`calibration/` then holds the exact matrices:

| File | For |
|---|---|
| `Calib.toml` | [Pose2Sim](https://github.com/perfanalytics/pose2sim). Anipose and FreeMoCap use the same layout, not tested here |
| `easymocap/intri.yml`, `extri.yml` | EasyMocap |
| `qualisys/calibration.qca.txt` | Software that reads Qualisys calibrations |
| `cameras.json` | Plain K, R, t and projection matrices, OpenCV convention |
| `synchronisation.csv` | When each camera really started: the answer to find |

The clip folder has the `videos/` and `calibration/` folders of a Pose2Sim project. Its Z-up axes were chosen so that what
Pose2Sim triangulates lands in the axes of `markers.trc` and `angles.mot`. We read the first three files back with the code
of Pose2Sim and found the same matrices.

### Score a method

```bash
synthlete score clips/cycling_1_0000/angles.mot my_estimate.mot
```

It reports the error, the constant offset and the range of motion error for each angle. It never shifts a curve to
improve a result.

## Running

![A runner on a trail, the OpenSim skeleton and the joint angles](docs/running.gif)

![Twelve runners drawn at random](docs/runners.jpg)

*Twelve runners drawn at random with the default settings. None was picked or removed.*

![The page with a runner](docs/page_running.png)

**Places.** On a treadmill in a clinic, a gym, at home or in the laboratory. Across the laboratory, for real. On an athletics
track, a trail or a road.

**Cameras outdoors.** `tripod` stands still and the runner crosses the picture. `roadside` stands still and turns to follow.
`car` travels next to the runner, `drone` flies around, `handheld` is somebody who follows on foot. Several fixed cameras
with their calibration files work outdoors and in the laboratory.

**Running styles.** Speed, cadence, heel, midfoot or forefoot strike, small steps or a long push behind the body, flat or bouncy, trunk
lean and sway, hips that move from side to side, pelvic drop, wide or crossed arms, crossed or wide feet, left and right
differences. Each can be fixed, drawn at random, or swept:

```bash
synthlete generate running --sweep motion.push_off=0.65,1,1.35 --sweep motion.foot_strike=rearfoot,forefoot
```

The movement is built from these numbers, not from a recording. The foot on the ground is planted: it does not slide. Contact
time shortens with speed, and the body falls freely between two contacts, so a slow cadence with short contacts gives a
bouncy runner (up to about 14 cm) and quick steps a flat one (about 5 cm). Forces are not given.

## Riding positions

`cycling` rides with the hands on the hoods. `cycling_aero` is the time trial position: forearms on the pads, low trunk, round
back, extensions and a disc wheel. `cycling_standing` is out of the saddle: the hips go forward and move over the leg that
pushes, and on the road the bike leans from side to side. A home trainer does not lean.

The bike has the size of the rider: frame, cranks, saddle and stem go with the height, and stay within the measures of bikes
that exist. If the angles you ask for need a bar that no real bike has, the rider gives way, not the bike: a small rider cannot
have a very low trunk on 700C wheels. `clip.json` gives the angles obtained and the measures of the bike (`checks`).

## Squats

`squat` with the arms in front, `squat_overhead`, `squat_barbell` and `squat_single_leg`. You choose the depth, the lean of the
trunk, the width and direction of the feet, the speed, and common faults: knees that move inwards, heels that rise, weight on
one side, a rounded back, arms that fall forwards, a pelvis that drops.

```bash
synthlete generate squat_single_leg --sweep motion.knees_in=0,0.02,0.04 --sweep motion.depth=50,70,90
```

The feet are planted, and the body finds where the hips must go to keep its weight, and the weight of the bar, above them.
`events.csv` gives the start, the lowest point and the end of each squat.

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

![Same rider, three trunk angles, with the skeleton](docs/trunk.jpg)
![Same rider, four viewpoints](docs/viewpoints.jpg)
![Same rider, three builds](docs/builds.jpg)
![Same rider, three cameras: tripod, following vehicle, drone](docs/cameras.jpg)
![Haircuts](docs/hair.jpg)
![The same rider in tight and in loose clothes](docs/clothes.jpg)

Loose clothes are simulated: they hang, fold and swing with the movement. They never change the true angles.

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
| `motion.step_width` | -0.06 to 0.18 m | Step width. Negative: the feet cross the middle line |
| `motion.toe_out` | -8 to 25 ° | Toes outwards |
| `motion.knee_in` | -0.02 to 0.05 m | Knees inwards. During stance |
| `motion.arm_swing` | 0.2 to 1.8  | Arm swing. 1 = usual for this speed |
| `motion.arms_across` | 0 to 2  | Arms across. 0 = hands straight ahead, 2 = they cross the middle of the body |
| `motion.elbows_out` | 0 to 35 ° | Elbows out. Arm away from the trunk |
| `motion.elbow_flexion` | 45 to 130 ° | Elbow flexion |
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
| `motion.back_rounding` | 0 to 30 ° | Back rounding. At the lowest point |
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

## How exact is the truth?

We bend one joint of the avatar by a known angle, run the full OpenSim chain, and compare. Ten people of different
sizes and builds:

![OpenSim minus imposed angle for ten people](docs/truth.png)

The largest error is 0.4° at the hip, 0.3° at the ankle, 1.7° at the knee and 1.4° at the elbow. Run it yourself with
`python tools/check_truth.py`.

How it works:

1. Landmarks are read on the standing avatar, and attached to its bones. Skin sliding does not blur the truth.
2. The [Rajagopal, Lai, Uhlrich 2023](https://github.com/opensim-org/opensim-models/tree/master/Models/Rajagopal) model
   is scaled to the avatar. Its joint centres and its knee and ankle axes are placed where the avatar has them.
3. Inverse kinematics is solved for every picture, with most of the weight on the pelvis and the legs.

## What it is not

- An avatar is not a patient. The angles are exact for the avatar. A good score here does **not** replace a comparison
  with laboratory motion capture on real people.
- The knee of the avatar is a plain hinge, so the truth holds no knee valgus or tibial rotation.
- The model has one joint in the back and none in the neck or the shoulder blades. Legs and pelvis are followed to a few
  millimetres, the arms less closely: use shoulder angles with care. In the review video, the skull is placed on the
  head of the avatar for the picture only.
- Loose clothes do not catch the wind yet. There is no motion blur and no lens distortion yet.
- The hands are on the hoods or on the extensions. Riding in the drops or on the tops is not there yet.

## Roadmap

- [x] Cycling: body, movement, bike, places, cameras
- [x] OpenSim truth and its precision
- [x] Page, pictures, batches, review video
- [x] Several fixed cameras with calibration files and start delays
- [x] Loose clothes
- [x] Running: treadmill, laboratory, track, trail, road
- [x] Riding out of the saddle, time trial position
- [x] Squats: two legs, overhead, barbell, one leg
- [ ] Walking, sprint, jumps
- [ ] A fixed public test set with a DOI
- [ ] Motion blur, lens distortion, phone compression

## Licences and thanks

The code is under Apache 2.0. The bike, the rooms, the road and the clothes are drawn by this code: no picture or 3D file
is taken from elsewhere. Two things are downloaded from their official sources by `synthlete setup`, and are not
redistributed here:

- [MHR](https://github.com/facebookresearch/MHR), the body model by Meta, Apache 2.0.
- The OpenSim model and its bones, from [opensim-models](https://github.com/opensim-org/opensim-models). If you publish results,
  please cite [Rajagopal 2016](https://doi.org/10.1109/TBME.2016.2586891), [Lai 2017](https://doi.org/10.1007/s10439-017-1920-7)
  and [Uhlrich 2022](https://doi.org/10.1038/s41598-022-13386-9).

Rendering uses [Blender](https://www.blender.org) (GPL) and angles use [OpenSim](https://opensim.stanford.edu) (Apache 2.0).
