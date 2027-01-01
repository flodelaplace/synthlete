# Synthlete benchmark v1

156 videos of 87 synthetic athletes, with their OpenSim joint angles: 100 filmed by one camera, and 7 athletes filmed by 8
synchronised cameras in a laboratory.

**Download it on Zenodo:** [10.5281/zenodo.25752536](https://doi.org/10.5281/zenodo.25752536) (this link always opens the latest version)

This is version 1.1. [What changed](#versions)

| | One camera | Laboratory, 8 cameras |
|---|---|---|
| Cycling: on the hoods, time trial, out of the saddle | 40 | 16 |
| Running: treadmill, laboratory, track, trail, road | 30 | 24 |
| Squats: arms in front, overhead, barbell, one leg | 30 | 16 |
| Different athletes | 80 | 7 |

Videos are 1280 × 720, 30 pictures per second (some running at 60), 8 seconds, or 6 for cycling and the treadmill in the
laboratory. Runners who cross the picture in front of a fixed camera are seen for one or two seconds, and leave it at the
end. In `running_random_04` and `running_more_05` the camera stands at the roadside: the runner comes from far away, passes
and leaves. `in_picture` in `points.npz` says in which pictures the athlete is whole.

## Why it was made

Synkro SRL develops software that measures human movement from ordinary video. This set was built as a benchmark to
validate it, first on cycling and running, where the true joint angles are hard to obtain outside a laboratory. Squats and
a multi-camera laboratory were then added. It is shared so that anyone can test their own method on the same videos and
compare the results.

## What is in the set

| Parts of [v1.yaml](v1.yaml) | Question |
|---|---|
| `*_random`, `*_more`, `cycling_aero`, `cycling_standing`, `squat_two_legs`... | How good is the method on varied people, places and cameras? |
| `*_view` | Same person, same movement: what does the viewpoint change? |
| `*_clothes` | Same person, same movement: what do loose clothes change? |
| `lab_*` | 8 fixed cameras, same instant: how good is triangulation, and how many cameras are enough? |

Each clip is a folder with `video.mp4`, `angles.mot` (the truth), `markers.trc`, `points.npz` (joint centres in 3D and in
the picture), `camera.json`, `settings.yaml`, and `events.csv` for running and squats. `index.csv` lists all the clips.
`settings.yaml` holds what was asked for. The body cannot always reach it: with short arms, a trunk asked at 50° may stay at
42°. The truth is always `angles.mot`, computed on the body in the picture.
The scaled OpenSim model is not in the set: `synthlete generate` makes it again from the settings.

## The laboratory

![Eight cameras around a cyclist](laboratory.jpg)

Eight fixed cameras film the same instant, 45° apart. They hold two set-ups of four, to compare on the same movement:

| Set-up | Cameras |
|---|---|
| Diagonal, three-quarter front and back | `front_left`, `front_right`, `back_left`, `back_right` |
| Frontal and sagittal planes | `front`, `back`, `left`, `right` |

These clips have a `videos/` folder instead of `video.mp4`, and a `calibration/` folder for Pose2Sim, EasyMocap, Qualisys
readers, and plain matrices. The cameras start together. Two runners cross the volume over the ground, one is on a treadmill.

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
- the version of the set;
- whether your method, or a model inside it, saw these clips or other Synthlete clips during its training.

Do not shift the curves in time or in value before scoring. If you do, say so and give both results.

## Everything is open

The angles of all the clips are given, so nothing stops a method from being tuned on them. That is why we ask whether it
saw them. To test on athletes nobody has seen, make new ones: `synthlete generate cycling -n 20 --seed <your number>`.

## Limits

An avatar is not a patient: a good score does not replace a comparison with laboratory motion capture. The knee is a plain
hinge, shoulder angles need care, and there is no motion blur, lens distortion or phone compression.
[All the limits](../docs/truth.md)

All athletes are invented. The clips show no real person, and no recording of a movement is replayed in them: the
movements are written in code. Their size and timing were set by comparison with averages of groups of people measured by
motion capture.

## Versions

- **1.1** (January 2027). All the clips were made again, with the same athletes, clothes and places. The movements are
  closer to those of real people: how the pelvis and the back share the lean on the bike and in the squats, and the pelvis,
  trunk, arms and foot contacts of the runners. At the roadside the camera stands further away, with a longer lens.
- **1.0** (December 2026): [10.5281/zenodo.25752537](https://doi.org/10.5281/zenodo.25752537).

The angles are not the same in both versions, so scores cannot be compared from one to the other.

## Authors and licence

[Florian Delaplace](https://orcid.org/0009-0005-9139-7684) (Université Côte d'Azur, LAMHESS, Nice, France, and Synkro SRL), Sacha Theben and Thomas Theben (Synkro SRL, Brussels, Belgium).

The clips are under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): use them for anything, also commercial, and cite the authors.
The code that makes them is under Apache 2.0.

> Delaplace F., Theben S., Theben T. (2027). *Synthlete benchmark v1: 156 synthetic sports videos with OpenSim joint angles
> as ground truth* (version 1.1). Zenodo. https://doi.org/10.5281/zenodo.25752536

The true angles come from an OpenSim model: please also cite
[Rajagopal 2016](https://doi.org/10.1109/TBME.2016.2586891), [Lai 2017](https://doi.org/10.1007/s10439-017-1920-7) and
[Uhlrich 2022](https://doi.org/10.1038/s41598-022-13386-9).
