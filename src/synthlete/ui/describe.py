"""Names, units and limits of the settings, for the page and the documentation."""

# (group, key): (label, unit, lowest, highest, step, one line of help)
CYCLING = {
    ("body", "height"): ("Height", "m", 1.45, 2.05, .01, "Standing height"),
    ("body", "bmi"): ("Build (BMI)", "", 17, 36, .5, "Lean to heavy"),
    ("body", "figure"): ("Figure", "", -1.2, 1.2, .1, "-1 = typical man, 1 = typical woman"),
    ("body", "shape_spread"): ("Variety of proportions", "", 0, 2, .1, "0 = average body, 1 = natural differences in limb length and width"),
    ("bike", "crank_length"): ("Crank length", "m", .150, .185, .0025, "Goes with the height unless you set it"),
    ("bike", "knee_flexion_min"): ("Knee at full extension", "°", 15, 55, 1, "Sets the saddle height: a small angle is a high saddle"),
    ("bike", "trunk_angle"): ("Trunk angle", "°", 5, 65, 1, "From horizontal. Usual values: 28 to 52 on the hoods, 8 to 22 on the pads"),
    ("bike", "back_rounding"): ("Back rounding", "°", 0, 65, 1, "The lower back bends from standing, the pelvis does the rest of the lean. Usual values: 24 to 44 on the hoods, 44 to 62 on the pads"),
    ("bike", "elbow_flexion"): ("Elbow flexion", "°", 3, 110, 1, "Usual values: 8 to 55 on the hoods, 80 to 100 on the pads"),
    ("bike", "saddle_setback"): ("Saddle setback", "m", .10, .30, .005, "Hips behind the bottom bracket. Goes with the height unless you set it"),
    ("bike", "hand_width"): ("Between the hands", "m", .06, .48, .01, "Usual values: 0.36 to 0.44 on the hoods, 0.08 to 0.16 on the pads"),
    ("bike", "pad_width"): ("Between the elbows", "m", .14, .34, .01, "Aero position only"),
    ("bike", "forearm_tilt"): ("Forearm tilt", "°", -5, 35, 1, "Aero position only. Hands higher than the elbows"),
    ("bike", "toe_out"): ("Toes outwards", "°", -5, 20, 1, ""),
    ("motion", "cadence"): ("Cadence", "rpm", 45, 125, 1, ""),
    ("motion", "ankle_range"): ("Ankle movement", "°", 5, 45, 1, "Total movement during a turn"),
    ("motion", "ankle_phase"): ("Ankle timing", "°", 200, 340, 5, "Crank angle where the ankle is the most extended"),
    ("motion", "toe_down"): ("Toes down", "°", -5, 35, 1, "Mean pitch of the foot"),
    ("motion", "knee_out"): ("Knees outwards", "m", -.05, .08, .005, "Mean sideways position"),
    ("motion", "knee_sway"): ("Knee sway", "m", 0, .04, .002, "Sideways movement during a turn"),
    ("motion", "knee_sway_phase"): ("Knee sway timing", "°", 0, 360, 10, "Crank angle where the knee is the furthest out"),
    ("motion", "pelvis_rock"): ("Pelvis rocking", "°", 0, 8, .5, "Each way"),
    ("motion", "standing_trunk"): ("Standing: trunk angle", "°", 35, 65, 1, "From horizontal"),
    ("motion", "standing_forward"): ("Standing: hips forward", "m", .08, .26, .01, "Ahead of their place on the saddle"),
    ("motion", "standing_knee"): ("Standing: straightest knee", "°", 8, 35, 1, ""),
    ("motion", "bike_lean"): ("Standing: bike lean", "°", 0, 14, .5, "Each way, on the road only: a home trainer does not lean"),
    ("motion", "hip_sway"): ("Standing: hip sway", "m", 0, .05, .005, "Over the pushing leg, each way"),
    ("motion", "hip_bounce"): ("Standing: hip rise", "m", 0, .035, .002, "Each way, twice a turn"),
    ("motion", "gaze"): ("Gaze", "°", -60, 10, 5, "0 = straight ahead, negative = down"),
    ("motion", "asymmetry"): ("Left / right difference", "", 0, 3, .1, "1 = natural"),
    ("motion", "cycle_variability"): ("Turn to turn variation", "", 0, 3, .1, "1 = natural"),
    ("motion", "fatigue"): ("Fatigue", "", 0, 2, .1, "Drift until the end of the clip"),
    ("motion", "duration"): ("Duration", "s", 2, 30, 1, ""),
    ("camera", "azimuth"): ("Viewpoint", "°", 10, 170, 1, "0 = from the front, 90 = from the side, 180 = from behind"),
    ("camera", "height"): ("Camera height", "m", .3, 2.5, .05, ""),
    ("camera", "distance"): ("Distance", "m", 2.4, 6, .1, ""),
    ("camera", "field_of_view"): ("Field of view", "°", 35, 90, 1, "Phone: about 60 to 70"),
}
RUNNING = {
    **{k: v for k, v in CYCLING.items() if k[0] in ("body", "camera")},
    ("motion", "speed"): ("Speed", "m/s", 1.8, 8, .1, "3.3 m/s = 12 km/h"),
    ("motion", "cadence"): ("Cadence", "steps/min", 140, 220, 1, "At the same speed, more steps are shorter steps"),
    ("motion", "push_off"): ("Push-off", "", .6, 1.4, .05, "Low: small steps under the body. High: the leg pushes far behind"),
    ("motion", "contact_time"): ("Contact time", "", .8, 1.25, .01, "1 = usual for this speed"),
    ("motion", "bounce"): ("Bounce", "", .6, 1.6, .05, "High: short contacts, long flights, the body rises more. A low cadence adds to it"),
    ("motion", "overstride"): ("Overstride", "m", -.05, .12, .01, "The foot lands further ahead of the body"),
    ("motion", "stance_knee"): ("Knee during stance", "°", 30, 55, 1, "Largest flexion with the foot on the ground, about. More if the leg would be too short"),
    ("motion", "heel_kick"): ("Heel kick", "", .7, 1.3, .02, "Knee flexion of the swinging leg, 1 = usual for this speed"),
    ("motion", "knee_lift"): ("Knee lift", "", .7, 1.4, .02, "1 = usual for this speed"),
    ("motion", "trunk_lean"): ("Trunk lean", "°", -3, 20, 1, "Forwards, from vertical"),
    ("motion", "trunk_sway"): ("Trunk sway", "°", 0, 8, .5, "The chest leans from side to side, each way"),
    ("motion", "trunk_rotation"): ("Shoulder rotation", "", .3, 2, .1, "1 = usual"),
    ("motion", "pelvis_sway"): ("Hip sway", "m", 0, .05, .002, "The hips move from side to side, each way"),
    ("motion", "pelvic_drop"): ("Pelvic drop", "°", 0, 14, .5, "On the side of the swinging leg"),
    ("motion", "pelvis_rotation"): ("Pelvis rotation", "°", 0, 15, .5, "Each way"),
    ("motion", "pelvis_tilt_range"): ("Pelvis tilt", "°", 0, 20, .5, "Forwards and back twice a stride, from end to end"),
    ("motion", "step_width"): ("Step width", "m", -.06, .18, .01, "Negative: the feet cross the middle line"),
    ("motion", "toe_out"): ("Toes outwards", "°", -8, 25, 1, ""),
    ("motion", "knee_in"): ("Knees inwards", "m", -.02, .05, .005, "During stance"),
    ("motion", "arm_swing"): ("Arm swing", "", .2, 1.8, .05, "1 = usual for this speed"),
    ("motion", "arms_across"): ("Arms across", "", 0, 2, .1, "0 = hands straight ahead, 2 = they cross the middle of the body"),
    ("motion", "elbows_out"): ("Elbows out", "°", 0, 35, 1, "Arm away from the trunk"),
    ("motion", "elbow_flexion"): ("Elbow flexion", "°", 10, 130, 1, "Mean over a stride. Usual values: 60 to 110"),
    ("motion", "gaze"): ("Gaze", "°", -40, 10, 2, "0 = straight ahead, negative = down"),
    ("motion", "asymmetry"): ("Left / right difference", "", 0, 3, .1, "1 = natural"),
    ("motion", "cycle_variability"): ("Step to step variation", "", 0, 3, .1, "1 = natural"),
    ("motion", "duration"): ("Duration", "s", 2, 30, 1, ""),
    ("motion", "run_length"): ("Length of the run", "m", 3, 14, .5, "When the runner crosses the picture: laboratory, or a fixed camera outdoors"),
}
SQUAT = {
    **{k: v for k, v in CYCLING.items() if k[0] in ("body", "camera")},
    ("motion", "depth"): ("Depth", "°", 30, 140, 1, "Knee flexion at the lowest point. 100 to 110: thighs almost horizontal"),
    ("motion", "trunk_lean"): ("Trunk lean", "°", 0, 65, 1, "At the lowest point, from vertical"),
    ("motion", "back_rounding"): ("Back rounding", "°", 0, 40, 1, "The lower back, at the lowest point. The pelvis does the rest of the lean"),
    ("motion", "stance_width"): ("Between the feet", "m", .14, .80, .01, ""),
    ("motion", "toe_out"): ("Toes outwards", "°", -8, 45, 1, ""),
    ("motion", "knees_in"): ("Knees inwards", "m", -.04, .08, .005, "At the lowest point. 0 = in line with the feet"),
    ("motion", "heel_rise"): ("Heel rise", "°", 0, 25, 1, "At the lowest point"),
    ("motion", "hip_shift"): ("Shift to one side", "m", -.06, .06, .005, "At the lowest point. Positive = to the left"),
    ("motion", "balance"): ("Weight forwards", "m", -.04, .06, .005, "0 = above the middle of the feet"),
    ("motion", "pelvic_drop"): ("Pelvic drop", "°", -6, 14, .5, "One leg only. On the side of the free leg"),
    ("motion", "arms_front"): ("Arms in front", "°", 15, 110, 1, "90 = horizontal"),
    ("motion", "arms_apart"): ("Arms apart", "°", 0, 35, 1, "Overhead only"),
    ("motion", "arm_drop"): ("Arms falling forwards", "°", 0, 45, 1, "Overhead only, at the lowest point"),
    ("motion", "grip_width"): ("Between the hands", "m", .60, 1.05, .01, "Barbell only"),
    ("motion", "load"): ("Barbell", "kg", 20, 140, 5, "Bar and plates. A heavy bar moves the hips forwards"),
    ("motion", "down_time"): ("Way down", "s", .4, 4, .1, ""),
    ("motion", "pause"): ("Pause at the bottom", "s", 0, 2, .1, ""),
    ("motion", "up_time"): ("Way up", "s", .4, 4, .1, ""),
    ("motion", "rest"): ("Rest between squats", "s", 0, 3, .1, ""),
    ("motion", "gaze"): ("Gaze", "°", -50, 15, 1, "0 = straight ahead, negative = down"),
    ("motion", "asymmetry"): ("Left / right difference", "", 0, 3, .1, "1 = natural"),
    ("motion", "cycle_variability"): ("Squat to squat variation", "", 0, 3, .1, "1 = natural"),
    ("motion", "fatigue"): ("Fatigue", "", 0, 2, .1, "Each squat is a little less deep"),
    ("motion", "duration"): ("Duration", "s", 2, 30, 1, ""),
}
SETTINGS = {"cycling": CYCLING, "running": RUNNING, "squat": SQUAT}
CHOICES = {
    ("camera", "side"): ("Side filmed", ["left", "right"]),
    ("camera", "type"): ("Camera", ["tripod", "handheld", "car", "roadside", "drone"]),
    ("camera", "fps"): ("Frames per second", [25, 30, 50, 60]),
    ("look", "scene"): ("Scenery", ["studio", "lab", "clinic", "gym", "home", "workshop", "road", "track", "path"]),
    ("look", "treadmill"): ("Treadmill in the laboratory", [False, True]),
    ("motion", "kind"): ("Kind of squat", ["two_legs", "overhead", "barbell", "single_leg"]),
    ("motion", "leg"): ("Leg on the ground", ["left", "right"]),
    ("motion", "free_leg"): ("Other leg", ["behind", "front"]),
    ("motion", "stick"): ("Stick in the hands", [True, False]),
    ("motion", "foot_strike"): ("Foot strike", ["rearfoot", "midfoot", "forefoot"]),
    ("look", "shoes"): ("Shoes", ["white", "black", "red", "blue", "yellow", "orange"]),
    ("look", "skin"): ("Skin", ["very_light", "light", "medium", "dark", "very_dark"]),
    ("look", "hair"): ("Hair", ["bald", "shaved", "short", "curly", "bob", "ponytail", "bun", "long"]),
    ("look", "hair_colour"): ("Hair colour", ["black", "brown", "blond", "red", "grey"]),
    ("look", "outfit"): ("Outfit", ["black", "white", "bright", "long_sleeves"]),
    ("look", "fit"): ("Clothes", ["tight", "loose"]),
    ("look", "glasses"): ("Sports glasses", ["outdoors", True, False]),
    ("look", "lens"): ("Lens colour", ["smoke", "orange", "blue", "green", "pink"]),
    ("look", "helmet"): ("Helmet", [True, False]),
    ("look", "helmet_colour"): ("Helmet colour", ["black", "white", "red", "blue", "green"]),
    ("bike", "position"): ("Hands", ["road", "aero"]),
    ("motion", "standing"): ("Out of the saddle", [False, True]),
    ("bike", "colour"): ("Bike colour", ["black", "white", "red", "blue", "green"]),
}
_BIKE = {("look", "helmet"), ("look", "helmet_colour"), ("bike", "colour"), ("bike", "position"), ("motion", "standing")}
_SQUAT = {("motion", "kind"), ("motion", "leg"), ("motion", "free_leg"), ("motion", "stick")}
NOT_FOR = {"cycling": _SQUAT | {("look", "treadmill"), ("motion", "foot_strike"), ("look", "shoes")}, "running": _BIKE | _SQUAT,
           "squat": _BIKE | {("look", "treadmill"), ("motion", "foot_strike")}}
GROUPS = {"body": "Body", "bike": "Position on the bike", "motion": "Movement", "camera": "Camera", "look": "Look"}


def check(settings: dict) -> dict:
    """Refuse a setting or a choice that does not exist, so a typo never goes unnoticed. Takes a config or one draw of it."""
    import difflib
    from ..motion import defaults
    known = {place for sport in SETTINGS.values() for place in sport} | set(CHOICES)
    known |= {(g, k) for sport in (defaults.CYCLING, defaults.RUNNING, defaults.SQUAT) for g, rows in sport.items() if isinstance(rows, dict) for k in rows}
    for g in GROUPS:
        rows = settings.get(g) or {}
        if not isinstance(rows, dict):
            raise ValueError(f"{g} holds several settings, for example {g}: {{{next(k for group, k in known if group == g)}: ...}}")
        for k, value in rows.items():
            if (g, k) not in known:
                near = difflib.get_close_matches(k, [key for group, key in known if group == g], 1)
                raise ValueError(f"unknown setting: {g}.{k}" + (f". Did you mean {g}.{near[0]}?" if near else ""))
            if (g, k) in CHOICES and k != "fps":
                values = next((value[w] for w in ("choice", "each") if w in value), []) if isinstance(value, dict) else [value]
                for v in values:
                    if v not in CHOICES[g, k][1]:
                        raise ValueError(f"{g}.{k} is one of {', '.join(str(c).lower() if isinstance(c, bool) else c for c in CHOICES[g, k][1])}, not {v}")
    return settings


def page_settings(sport: str = "cycling") -> list[dict]:
    from ..motion import defaults
    values = getattr(defaults, sport.upper())
    out = []
    for g, title in GROUPS.items():
        rows = [{"key": k, "label": v[0], "unit": v[1], "low": v[2], "high": v[3], "step": v[4], "help": v[5], "default": values.get(g, {}).get(k)}
                for (group, k), v in SETTINGS[sport].items() if group == g]
        rows += [{"key": k, "label": v[0], "choices": v[1]} for (group, k), v in CHOICES.items() if group == g and (group, k) not in NOT_FOR[sport]]
        if rows:
            out.append({"group": g, "title": title, "rows": rows})
    return out
