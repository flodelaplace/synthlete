# Cameras and batches

## Several cameras, as in a laboratory

![Four fixed cameras in a laboratory](multicamera.jpg)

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

## Make a batch

Random draws and grids can be mixed. This makes 5 athletes × 3 viewpoints × 2 kinds of clothes = 30 clips:

```bash
synthlete generate cycling -n 5 --sweep camera.azimuth=30,60,90 --sweep look.fit=tight,loose
```

The same in a settings file is `azimuth: {each: [30, 60, 90]}`, and in the page the button **Several…** next to a setting. Each athlete keeps
the same body, movement and place through all the variants, so a difference comes from the setting alone. `index.csv` lists
every clip with its settings. Stop when you like: the same command goes on where it stopped.
