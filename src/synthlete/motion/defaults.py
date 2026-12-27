"""Values used when a setting is not given. Lengths in metres, angles in degrees."""

CYCLING = {
    "body": {"height": 1.75, "bmi": 23., "shape_spread": 1.0, "figure": 0.},
    "bike": {"crank_length": .1725, "knee_flexion_min": 32., "trunk_angle": 42., "elbow_flexion": 25., "arm_angle": 82.,
             "saddle_setback": .21, "hand_width": .40, "pedal_width": .125, "cleat_stack": .028, "toe_out": 5.,
             "position": "road",        # road: hands on the hoods. aero: forearms on the pads of a time trial bike
             "pad_width": .22,          # aero: between the elbows, m
             "forearm_tilt": 12.},      # aero: hands higher than the elbows, degrees
    "motion": {
        "cadence": 88., "duration": 8., "gaze": -20.,
        "ankle_range": 24.,        # total ankle movement during a turn, degrees
        "ankle_phase": 285.,       # crank angle where the ankle is the most extended (0 = top, 90 = forward)
        "toe_down": 18.,           # mean foot pitch, degrees
        "knee_out": 0.,            # mean sideways position of the knee, m, positive = outwards
        "knee_sway": .006,         # the knee moves sideways by this much each way during a turn, m
        "knee_sway_phase": 330.,   # crank angle where the knee is the furthest out
        "pelvis_rock": 2.,         # the pelvis tips from side to side by this much each way, degrees
        "asymmetry": 1.0,          # 0 = both legs alike, 1 = natural left/right differences
        "cycle_variability": 1.0,  # 0 = every turn identical, 1 = natural
        "standing": False,         # out of the saddle
        "standing_trunk": 48.,     # standing: trunk angle from horizontal, degrees
        "standing_forward": .17,   # standing: the hips move ahead of their place on the saddle by this much, m
        "standing_knee": 14.,      # standing: straightest knee of the turn, degrees
        "bike_lean": 6.,           # standing on the road: the bike leans to each side by this much, degrees. A home trainer does not lean
        "hip_sway": .025,          # standing: the hips move over the pushing leg by this much each way, m
        "hip_bounce": .018,        # standing: the hips rise and fall twice a turn by this much each way, m
        "fatigue": 0.,             # slow drift until the end of the clip: heels drop, knees open, pelvis rocks more
    },
    "camera": {"fps": 30},
}

# what changes when the forearms are on the pads. A value given by the user always wins
AERO = {"bike": {"trunk_angle": 14., "elbow_flexion": 92., "saddle_setback": .13, "hand_width": .12}, "motion": {"gaze": -12.}}
STANDING = {"motion": {"cadence": 68., "toe_down": 26., "pelvis_rock": 4.}}

RUNNING = {
    "body": {"height": 1.75, "bmi": 22., "shape_spread": 1.0, "figure": 0.},
    "motion": {
        "speed": 3.3, "cadence": 170., "duration": 8.,
        "foot_strike": "rearfoot",
        "contact_time": 1.0,       # 1 = usual for this speed, 1.1 = 10 % longer
        "bounce": 1.0,             # 1 = usual. 1.4 = short contacts, long flights, the body rises more
        "push_off": 1.0,           # 1.4 = the leg pushes far behind the body, 0.6 = small steps under the body
        "overstride": 0.,          # the foot lands further ahead of the body by this much, m
        "stance_knee": 42.,        # largest knee flexion while the foot is on the ground, degrees
        "heel_kick": 1.0,          # 1 = usual knee flexion of the swinging leg for this speed
        "knee_lift": 1.0,          # 1 = usual thigh lift for this speed
        "trunk_lean": 6.,          # from vertical, degrees
        "trunk_sway": 1.5,         # the chest leans over the foot on the ground by this much each way, degrees
        "trunk_rotation": 1.0,     # 1 = usual turn of the shoulders for this speed
        "pelvis_sway": .010,       # the pelvis moves over the foot on the ground by this much each way, m
        "pelvic_drop": 5.,         # on the side of the swinging leg, degrees
        "pelvis_rotation": 6.,     # each way, degrees
        "step_width": .05,         # between the two feet, m. Negative: the feet cross the middle line
        "toe_out": 5.,
        "knee_in": 0.,             # the knee moves inwards during stance, m
        "arm_swing": 1.0,
        "arms_across": 1.0,        # 0 = the hands move straight ahead, 1 = usual, 2 = they cross the middle of the body
        "elbows_out": 9.,          # angle between the upper arm and the trunk, seen from the front, degrees
        "elbow_flexion": 66., "gaze": -4.,
        "asymmetry": 1.0, "cycle_variability": 1.0,
        "run_length": 6.,         # when the runner crosses the picture: length of the run, m
    },
    "camera": {"fps": 60},
}
