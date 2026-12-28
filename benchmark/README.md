# Synthlete benchmark v1

100 videos of synthetic athletes with their OpenSim joint angles: 80 with the angles, and 20 whose angles stay hidden.
**In preparation: not published yet.**

| | Public | Hidden |
|---|---|---|
| Cycling: on the hoods, time trial, out of the saddle | 32 | 8 |
| Running: treadmill, laboratory, track, trail, road | 24 | 6 |
| Squats: arms in front, overhead, barbell, one leg | 24 | 6 |
| Different athletes | 60 | 20 |

Videos are 1280 × 720, 30 pictures per second (some running at 60), 8 seconds. Runners who cross the picture in front of a
fixed camera are seen for a shorter time.

## What is in the public part

| Parts of [v1.yaml](v1.yaml) | Question |
|---|---|
| `*_random`, `cycling_aero`, `cycling_standing`, `squat_two_legs`... | How good is the method on varied people, places and cameras? |
| `*_view` | Same person, same movement: what does the viewpoint change? |
| `*_clothes` | Same person, same movement: what do loose clothes change? |

Each clip is a folder with `video.mp4`, `angles.mot` (the truth), `markers.trc`, `points.npz` (joint centres in 3D and in
the picture), `camera.json`, `settings.yaml`, and `events.csv` for running and squats. `index.csv` lists all the clips.
The scaled OpenSim model is not in the set: `synthlete generate` makes it again from the settings.

## How the clips were chosen

Settings are drawn at random. Among several hundred draws we kept the one that spreads skins, clothes, places, cameras,
sizes and viewpoints best. A draw is refused only when the body cannot do the movement asked, when the athlete is not
whole in the picture, or when the OpenSim skeleton does not follow the body (more than 15 mm on average). No clip was removed for the result of any software, and none will be.

## Score your method

```bash
synthlete score benchmark_folder my_estimates
```

`my_estimates` holds one `.mot` or `.csv` file per clip, with the name of the clip. Please report:

- the RMSE of every angle, with its offset, and the number of clips really compared;
- missing clips. A clip your method cannot read is a result too;
- whether your method, or a model inside it, saw these clips or other Synthlete clips during its training.

Do not shift the curves in time or in value before scoring. If you do, say so and give both results.

## The hidden part

Only the videos are given, under names without meaning. The settings are not given either: with the settings, Synthlete
could work out the angles. It tells whether a method was tuned on the public part.

## Limits

An avatar is not a patient: a good score does not replace a comparison with laboratory motion capture. The knee is a plain
hinge, shoulder angles need care, and there is no motion blur, lens distortion or phone compression.
[All the limits](../docs/truth.md)

All athletes are invented. No recording, face or measure of a real person was used to draw these clips.
