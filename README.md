# Synthlete

**Synthetic sports videos with true joint angles from OpenSim.**

Choose an athlete, a movement, a camera and a place. Synthlete makes the video and gives the joint angles that go with
it, computed by OpenSim on a skeleton sized for that athlete. Use it to measure how well software reads human movement
from video.

![A synthetic rider, the OpenSim skeleton inside the body, and the joint angles](docs/hero.gif)

*Left: the video to analyse. Right: the OpenSim skeleton of the same rider. Below: the true angles.*

- **True angles.** Joint angles in the conventions of a published OpenSim model, in a `.mot` file, for every picture.
- **One change at a time.** Same athlete, same movement: only the viewpoint, the clothes or the saddle height changes.
- **Real variety.** Body size and shape, skin, hair, clothes, places, light, fixed or moving cameras, up to 24 at once.
- **On your computer.** No account, no recording of a real person. Everything is drawn from a settings file and a seed.

[Install](#install) · [First clip](#first-clip) · [What you get](#what-you-get) · [Movements](docs/movements.md) ·
[Cameras and batches](docs/cameras_and_batches.md) · [All the settings](docs/settings.md) · [How exact is it?](docs/truth.md)

> **Early version.** Cycling, running and squats work from start to finish. Other sports will follow.

## What it can make

| Cycling | Running | Squats |
|---|---|---|
| On the hoods, time trial position, out of the saddle | Treadmill, laboratory, track, trail, road | Arms in front, overhead, barbell, one leg |
| `cycling` `cycling_aero` `cycling_standing` | `running` | `squat` `squat_overhead` `squat_barbell` `squat_single_leg` |

![On the hoods, on the pads, out of the saddle](docs/positions.jpg)
![Arms in front, overhead, barbell, one leg](docs/squats.jpg)
![Twelve runners drawn at random](docs/runners.jpg)

*Runners drawn at random with the default settings. None was picked or removed.*

## Install

You need Linux or Windows, **Python 3.13** (Blender's Python package asks for this exact version), 10 GB of free disk and,
better, a graphics card. Without one it works, but slowly.

**1. Get the code and Python 3.13.** With [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
git clone https://github.com/flodelaplace/synthlete
cd synthlete
uv venv --python 3.13 --seed
source .venv/bin/activate          # Windows: .venv\Scripts\activate
```

With conda instead of the last two lines: `conda create -n synthlete python=3.13`, then `conda activate synthlete`.

**2. Install.** The first line takes the small version of PyTorch. Pictures use the graphics card all the same.

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[generate]"
```

On a Linux server without a desktop, Blender also needs:
`sudo apt-get install libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6 libgl1 libegl1`

**3. Download the two models** (750 MB, once) and check:

```bash
synthlete setup
synthlete doctor
```

`doctor` ends with *Ready to make videos*, or says what is missing. The models go to `~/.cache/synthlete`. Set
`SYNTHLETE_ASSETS` to put them somewhere else.

Only want to score? Any Python from 3.10 is enough: `pip install -e .`

## First clip

```bash
synthlete generate examples/short.yaml --quality preview      # half a second of video, to check that everything works
synthlete generate cycling                                    # a real clip: 8 seconds, 720p
```

Open the folder in `clips/` and play `review.mp4`: the video, the skeleton and the curves together.

Or choose with the page, which runs on your computer only. It shows one athlete, one value per setting. The button
**Several…** next to a setting makes one clip per value, and *How many athletes* draws more people:

```bash
synthlete ui
```

![The page: settings on the left, live athlete on the right](docs/page.png)

A clip of 8 seconds takes about 5 to 10 minutes on a laptop with an RTX 3500 Ada (1 to 2 seconds per picture), and half as
much again with the review video. `--no-review` skips it, `--quality preview` is about three times faster.

More commands:

```bash
synthlete generate running -n 10 --seed 1                      # ten random runners
synthlete generate my_settings.yaml -n 10                      # with your own settings
synthlete photo squat_barbell -n 12                            # pictures only, to look before making videos
synthlete generate cycling --sweep camera.azimuth=30:90:15     # same rider, only the viewpoint changes
synthlete generate cycling --cameras 4 --desync 0.3            # four fixed cameras, not quite started together
```

The same command run again goes on where it stopped.

## What you get

Each clip is a folder:

| File | What it holds |
|---|---|
| `video.mp4` | The video to analyse |
| `angles.mot` | **The truth**: OpenSim angles in degrees, for every picture |
| `review.mp4` | Video, skeleton and curves together, to check with your own eyes |
| `model.osim`, `markers.trc` | The scaled OpenSim model and the landmarks, to run your own analysis |
| `points.npz` | Joint centres in 3D (metres) and in the picture (pixels), and whether the whole athlete is in the picture |
| `events.csv` | Running: when each foot lands and leaves the ground. Squats: start, lowest point, end |
| `camera.json` | Lens, position and orientation of the camera for every picture (one camera) |
| `videos/`, `calibration/`, `views.mp4` | With several cameras: one video each, the matrices (Pose2Sim, EasyMocap, Qualisys), all the views together |
| `settings.yaml` | Everything needed to make the same clip again |
| `clip.json` | Checks of the movement: angles really obtained, and `valid` |

Read the angles in Python:

```python
from synthlete.score import read_angles

time, angles = read_angles("clips/cycling_0_0000/angles.mot")
knee = angles["knee_angle_r"]          # degrees, one value per picture
```

## Score your method

Run your software on `video.mp4`, save its angles as a `.mot` or a `.csv` file with a `time` column and the same names, then:

```bash
synthlete score clips/cycling_0_0000/angles.mot my_estimate.mot
```

For many clips, give two folders: `synthlete score clips my_estimates`, with one file per clip, named like the clip
(`cycling_0_0000.mot`). Clips without an estimate are listed, never skipped in silence.

It reports the error (RMSE), the constant offset and the range of motion error of each angle, in degrees. It never shifts
a curve to improve a result.

## Why, and how far to trust it

Checking a markerless system in a laboratory takes cameras, markers and volunteers, and only a few conditions can be
tried. Here the truth is known by construction. Most synthetic datasets give the raw joint rotations of an animation
character. Synthlete gives biomechanical angles that compare directly with an OpenSim result.

When we bend one joint of the avatar by a known angle, OpenSim finds it back within 0.4° at the hip, 0.3° at the ankle, 1.7°
at the knee and 1.4° at the elbow, for ten people of different sizes. [How it works](docs/truth.md)

**An avatar is not a patient.** A good score here does not replace a comparison with laboratory motion capture on real
people. The knee is a plain hinge (no valgus), and shoulder angles need care. [All the limits](docs/truth.md#what-it-is-not)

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
- [x] A fixed public test set with a DOI: [156 videos on Zenodo](https://doi.org/10.5281/zenodo.25752537)
- [ ] Motion blur, lens distortion, phone compression

## Help and contributing

Something fails? Run `synthlete doctor` and open an issue with what it prints. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licences and thanks

The code is under Apache 2.0. The bike, the rooms, the road and the clothes are drawn by this code: no picture or 3D file
is taken from elsewhere. Two things are downloaded from their official sources by `synthlete setup`, and are not
redistributed here:

- [MHR](https://github.com/facebookresearch/MHR), the body model by Meta, Apache 2.0.
- The OpenSim model and its bones, from [opensim-models](https://github.com/opensim-org/opensim-models). If you publish results,
  please cite [Rajagopal 2016](https://doi.org/10.1109/TBME.2016.2586891), [Lai 2017](https://doi.org/10.1007/s10439-017-1920-7)
  and [Uhlrich 2022](https://doi.org/10.1038/s41598-022-13386-9).

Rendering uses [Blender](https://www.blender.org) (GPL) and angles use [OpenSim](https://opensim.stanford.edu) (Apache 2.0).

To cite Synthlete itself, use [CITATION.cff](CITATION.cff) (GitHub shows it as *Cite this repository*). To cite the fixed test
set, use its own [authors and DOI](benchmark/README.md#authors-and-licence).
