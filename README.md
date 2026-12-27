# Synthlete

Synthetic sports videos with OpenSim joint angles as ground truth.

Synthlete is meant to measure how accurately software reads human movement from video. It will generate a realistic
clip of an athlete, together with the exact joint angles, computed by OpenSim from anatomical markers on the body. Two
sports come first: cycling and running.

> **Early development.** Drawing parameters and scoring work today. Generating videos does not yet.

## What works today

```bash
pip install -e .
synthlete doctor                       # what is ready on this machine
synthlete sample cycling -n 3 --seed 1 # three random cyclists, as parameters
synthlete score truth.mot estimate.mot # error for each joint angle
```

`score` reads OpenSim `.mot` files and CSV files with a `time` column in seconds. It reports the RMSE, the constant
offset and the range of motion error. It never shifts a curve to improve a result.

Every parameter can be fixed, drawn from a range or picked from a list. The same seed always gives the same clip, and
changing one parameter leaves the others untouched. See `src/synthlete/configs/`.

## Roadmap

- [x] Parameters, seeds and one-factor sweeps
- [x] Scoring
- [x] Cycling: body and movement
- [ ] Cycling: bike and rendering
- [ ] OpenSim ground truth and its own measured precision
- [ ] Running
- [ ] Skin, clothing, places, light, handheld phone, second body model
- [ ] Fixed public test set with a DOI

## What the ground truth is, and is not

An avatar has no bones. The angles are exact for the avatar, in the conventions of the OpenSim model. They are not a
medical image, and a good score here does not replace a comparison with laboratory motion capture on real people.

## Licence

Code: Apache 2.0. Body models, bikes and scenery keep their own licences and are downloaded from their sources.
