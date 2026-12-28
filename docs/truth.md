# The truth, and its limits

## How exact is the truth?

We bend one joint of the avatar by a known angle, run the full OpenSim chain, and compare. Ten people of different
sizes and builds:

![OpenSim minus imposed angle for ten people](truth.png)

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
  millimetres. When an arm goes up, the shoulder of the avatar rises by up to 10 cm, which the model cannot do: we remove
  this shift (`shoulder_shift_mm` in `clip.json`), so shoulder angles say how the arm is turned on the trunk. Use them with
  care. In the review video, skull and arms are placed on those of the avatar for the picture only.
- Loose clothes do not catch the wind yet. There is no motion blur and no lens distortion yet.
- The hands are on the hoods or on the extensions. Riding in the drops or on the tops is not there yet.
