# Movements

Each one is a ready settings file: `synthlete generate <name>`. They are built from numbers, not from recordings.

[Cycling](#cycling) · [Running](#running) · [Squats](#squats)

## Cycling

![On the hoods, on the pads, out of the saddle](positions.jpg)

`cycling` rides with the hands on the hoods. `cycling_aero` is the time trial position: forearms on the pads, low trunk, round
back, extensions and a disc wheel. `cycling_standing` is out of the saddle: the hips go forward and move over the leg that
pushes, and on the road the bike leans from side to side. A home trainer does not lean.

The bike has the size of the rider: frame, cranks, saddle and stem go with the height, and stay within the measures of bikes
that exist. If the angles you ask for need a bar that no real bike has, the rider gives way, not the bike: a small rider cannot
have a very low trunk on 700C wheels. `clip.json` gives the angles obtained and the measures of the bike (`checks`).

## Running

![A runner on a trail, the OpenSim skeleton and the joint angles](running.gif)

![Twelve runners drawn at random](runners.jpg)

*Twelve runners drawn at random with the default settings. None was picked or removed.*

**Places.** On a treadmill in a clinic, a gym, at home or in the laboratory. Across the laboratory, for real. On an athletics
track, a trail or a road.

**Cameras outdoors.** `tripod` stands still and the runner crosses the picture. `roadside` stands still and turns to follow. For a long pass it stands further away, up to 7 m, with a longer lens.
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

## Squats

![Arms in front, overhead, barbell, one leg](squats.jpg)

`squat` with the arms in front, `squat_overhead`, `squat_barbell` and `squat_single_leg`. You choose the depth, the lean of the
trunk, the width and direction of the feet, the speed, and common faults: knees that move inwards, heels that rise, weight on
one side, a rounded back, arms that fall forwards, a pelvis that drops.

```bash
synthlete generate squat_single_leg --sweep motion.knees_in=0,0.02,0.04 --sweep motion.depth=50,70,90
```

The feet are planted, and the body finds where the hips must go to keep its weight, and the weight of the bar, above them.
`events.csv` gives the start, the lowest point and the end of each squat.
