# Synthlete benchmark v1

100 videos of 80 synthetic athletes, with their OpenSim joint angles.
**In preparation: not published yet.**

| | Videos |
|---|---|
| Cycling: on the hoods, time trial, out of the saddle | 40 |
| Running: treadmill, laboratory, track, trail, road | 30 |
| Squats: arms in front, overhead, barbell, one leg | 30 |
| Different athletes | 80 |

Videos are 1280 × 720, 30 pictures per second (some running at 60), 8 seconds. Runners who cross the picture in front of a
fixed camera are seen for a shorter time.

## What is in the set

| Parts of [v1.yaml](v1.yaml) | Question |
|---|---|
| `*_random`, `*_more`, `cycling_aero`, `cycling_standing`, `squat_two_legs`... | How good is the method on varied people, places and cameras? |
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

## Everything is open

The angles of all the clips are given, so nothing stops a method from being tuned on them. That is why we ask whether it
saw them. To test on athletes nobody has seen, make new ones: `synthlete generate cycling -n 20 --seed <your number>`.

## Limits

An avatar is not a patient: a good score does not replace a comparison with laboratory motion capture. The knee is a plain
hinge, shoulder angles need care, and there is no motion blur, lens distortion or phone compression.
[All the limits](../docs/truth.md)

All athletes are invented. No recording, face or measure of a real person was used to draw these clips.
