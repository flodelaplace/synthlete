"""Names, units and limits of the settings, for the page and the documentation."""

# (group, key): (label, unit, lowest, highest, step, one line of help)
CYCLING = {
    ("body", "height"): ("Height", "m", 1.45, 2.05, .01, "Standing height"),
    ("body", "bmi"): ("Build (BMI)", "", 17, 36, .5, "Lean to heavy"),
    ("body", "figure"): ("Figure", "", -1.2, 1.2, .1, "-1 = typical man, 1 = typical woman"),
    ("body", "shape_spread"): ("Variety of proportions", "", 0, 2, .1, "0 = average body, 1 = natural differences in limb length and width"),
    ("bike", "crank_length"): ("Crank length", "m", .150, .185, .0025, ""),
    ("bike", "knee_flexion_min"): ("Knee at full extension", "°", 15, 55, 1, "Sets the saddle height: a small angle is a high saddle"),
    ("bike", "trunk_angle"): ("Trunk angle", "°", 20, 65, 1, "From horizontal"),
    ("bike", "elbow_flexion"): ("Elbow flexion", "°", 3, 90, 1, ""),
    ("bike", "saddle_setback"): ("Saddle setback", "m", .10, .30, .005, "Hips behind the bottom bracket"),
    ("bike", "hand_width"): ("Bar width", "m", .30, .48, .01, ""),
    ("bike", "toe_out"): ("Toes outwards", "°", -5, 20, 1, ""),
    ("motion", "cadence"): ("Cadence", "rpm", 45, 125, 1, ""),
    ("motion", "ankle_range"): ("Ankle movement", "°", 5, 45, 1, "Total movement during a turn"),
    ("motion", "ankle_phase"): ("Ankle timing", "°", 200, 340, 5, "Crank angle where the ankle is the most extended"),
    ("motion", "toe_down"): ("Toes down", "°", -5, 35, 1, "Mean pitch of the foot"),
    ("motion", "knee_out"): ("Knees outwards", "m", -.05, .08, .005, "Mean sideways position"),
    ("motion", "knee_sway"): ("Knee sway", "m", 0, .04, .002, "Sideways movement during a turn"),
    ("motion", "knee_sway_phase"): ("Knee sway timing", "°", 0, 360, 10, "Crank angle where the knee is the furthest out"),
    ("motion", "pelvis_rock"): ("Pelvis rocking", "°", 0, 8, .5, "Each way"),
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
CHOICES = {
    ("camera", "side"): ("Side filmed", ["left", "right"]),
    ("camera", "type"): ("Camera", ["tripod", "handheld", "car", "roadside", "drone"]),
    ("camera", "fps"): ("Frames per second", [25, 30, 50, 60]),
    ("look", "scene"): ("Scenery", ["studio", "lab", "clinic", "gym", "home", "workshop", "road"]),
    ("look", "skin"): ("Skin", ["very_light", "light", "medium", "dark", "very_dark"]),
    ("look", "hair"): ("Hair", ["bald", "shaved", "short", "curly", "bob", "ponytail", "bun", "long"]),
    ("look", "hair_colour"): ("Hair colour", ["black", "brown", "blond", "red", "grey"]),
    ("look", "outfit"): ("Outfit", ["black", "white", "bright", "long_sleeves"]),
    ("look", "fit"): ("Clothes", ["tight", "loose"]),
    ("look", "helmet"): ("Helmet", [True, False]),
    ("look", "helmet_colour"): ("Helmet colour", ["black", "white", "red", "blue", "green"]),
    ("bike", "colour"): ("Bike colour", ["black", "white", "red", "blue", "green"]),
}
GROUPS = {"body": "Body", "bike": "Position on the bike", "motion": "Movement", "camera": "Camera", "look": "Look"}


def page_settings() -> list[dict]:
    from ..motion.cycling import DEFAULTS
    out = []
    for g, title in GROUPS.items():
        rows = [{"key": k, "label": v[0], "unit": v[1], "low": v[2], "high": v[3], "step": v[4], "help": v[5], "default": DEFAULTS.get(g, {}).get(k)}
                for (group, k), v in CYCLING.items() if group == g]
        rows += [{"key": k, "label": v[0], "choices": v[1]} for (group, k), v in CHOICES.items() if group == g]
        out.append({"group": g, "title": title, "rows": rows})
    return out
