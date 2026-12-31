"""Values used when a setting is not given. Lengths in metres, angles in degrees."""

CYCLING = {
    "body": {"height": 1.75, "bmi": 23., "shape_spread": 1.0, "figure": 0.},
    "bike": {"crank_length": .1725, "knee_flexion_min": 32., "trunk_angle": 42., "elbow_flexion": 25.,
             "back_rounding": 34.,      # the lower back bends forwards by this much from standing, degrees. The pelvis does the rest of the lean
             "arm_angle": None,         # between trunk and arms, degrees. None: whatever puts the hands on a real bar
             "saddle_setback": .21,     # for 1.75 m. Like the cranks, it goes with the height unless it is given
             "hand_width": .40, "pedal_width": .125, "cleat_stack": .028, "toe_out": 5.,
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
AERO = {"bike": {"trunk_angle": 14., "back_rounding": 54., "elbow_flexion": 92., "saddle_setback": .13, "hand_width": .12}, "motion": {"gaze": -12.}}
STANDING = {"bike": {"back_rounding": 22.}, "motion": {"cadence": 68., "toe_down": 26., "pelvis_rock": 4.}}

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
        "pelvic_drop": 6.,         # on the side of the swinging leg, degrees
        "pelvis_rotation": 4.,     # each way, degrees
        "pelvis_tilt_range": 9.,   # the pelvis tips forwards and back twice a stride, from end to end, degrees
        "step_width": .05,         # between the two feet, m. Negative: the feet cross the middle line
        "toe_out": 5.,
        "knee_in": 0.,             # the knee moves inwards during stance, m
        "arm_swing": 1.0,
        "arms_across": 1.0,        # 0 = the hands move straight ahead, 1 = usual, 2 = they cross the middle of the body
        "elbows_out": 9.,          # angle between the upper arm and the trunk, seen from the front, degrees
        "elbow_flexion": 85., "gaze": -4.,
        "asymmetry": 1.0, "cycle_variability": 1.0,
        "run_length": 6.,         # when the runner crosses the picture: length of the run, m
    },
    "camera": {"fps": 60},
}

SQUAT = {
    "body": {"height": 1.75, "bmi": 23.5, "shape_spread": 1.0, "figure": 0.},
    "motion": {
        "kind": "two_legs",        # two_legs, overhead, barbell or single_leg
        "leg": "left",             # single_leg: the leg on the ground
        "free_leg": "behind",      # single_leg: the other leg is held behind or in front
        "depth": 105.,             # knee flexion at the lowest point, degrees
        "trunk_lean": 38.,         # at the lowest point, from vertical, degrees
        "standing_knee": 6., "standing_lean": 3.,
        "back_rounding": 19.,      # the lower back bends forwards at the lowest point, degrees
        "stance_width": .36,       # between the middle of the feet, m
        "toe_out": 14.,
        "knees_in": 0.,            # the knees move inwards at the lowest point, m
        "heel_rise": 0.,           # the heels leave the ground at the lowest point, degrees
        "hip_shift": 0.,           # the body moves to one side at the lowest point, m, positive = left
        "pelvic_drop": 0.,         # single_leg: the pelvis drops on the side of the free leg, degrees
        "balance": 0.,             # the weight is ahead of the middle of the feet by this much, m
        "arms_front": 85.,         # arms in front of the body, 90 = horizontal, degrees
        "arms_apart": 16.,         # overhead: angle of the arms from the front, degrees
        "arm_drop": 8.,            # overhead: the arms fall forwards at the lowest point, degrees
        "stick": True,             # overhead: a stick in the hands
        "grip_width": .88,         # barbell: between the hands, m
        "load": 40.,               # barbell: bar and plates, kg
        "gaze": -8.,
        "down_time": 1.4, "pause": .25, "up_time": 1.1, "rest": .6,        # seconds
        "asymmetry": 1.0, "cycle_variability": 1.0,
        "fatigue": 0.,             # each squat is less deep than the one before
        "duration": 8.,
    },
    "camera": {"fps": 60},
}
# what changes with the kind of squat. A value given by the user always wins
SQUAT_KINDS = {"two_legs": {}, "overhead": {"depth": 100., "trunk_lean": 30., "stance_width": .40},
               "barbell": {"depth": 108., "trunk_lean": 40., "stance_width": .42, "toe_out": 18., "back_rounding": 13.},
               "single_leg": {"depth": 72., "trunk_lean": 28., "toe_out": 5., "arms_front": 70., "pelvic_drop": 3.}}
