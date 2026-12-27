"""Anatomical landmarks on the MHR mesh (level of detail 1, 18439 vertices).

The topology is the same for every person, so one vertex is the same landmark on every body. Names follow the marker set
of the Rajagopal model.
"""
MHR_LOD1 = {
    "RACR": 7878, "LACR": 6620, "C7": 5768,
    "RLEL": 13494, "RMEL": 13511, "RFAradius": 14022, "RFAulna": 14035,
    "LLEL": 8346, "LMEL": 8329, "LFAradius": 8842, "LFAulna": 8854,
    "RASI": 7835, "LASI": 6663, "RPSI": 7318, "LPSI": 6217,
    "RLFC": 16741, "RMFC": 16760, "RLMAL": 17370, "RMMAL": 17357, "RCAL": 17455, "RTOE": 18166, "RMT5": 18048,
    "LLFC": 11547, "LMFC": 11593, "LLMAL": 12201, "LMMAL": 12187, "LCAL": 12302, "LTOE": 13007, "LMT5": 12866,
}

# The bone of the avatar that carries each landmark. Skin slides over the bones when a joint bends, by several centimetres
# around the pelvis. Attached to the bone, a landmark moves as a pin screwed into it would.
BONES = {
    "RASI": "root", "LASI": "root", "RPSI": "root", "LPSI": "root", "C7": "c_spine3", "RACR": "c_spine3", "LACR": "c_spine3",
    **{f"{s}{n}": f"{s.lower()}_{bone}" for s in "RL" for n, bone in (
        ("LFC", "upleg"), ("MFC", "upleg"), ("LMAL", "lowleg"), ("MMAL", "lowleg"), ("CAL", "subtalar"), ("TOE", "transversetarsal"),
        ("MT5", "transversetarsal"), ("LEL", "uparm"), ("MEL", "uparm"), ("FAradius", "wrist_twist"), ("FAulna", "wrist_twist"))},
}

# Joint centres, known exactly on an avatar. They size and place the bones of the OpenSim model on the standing body.
CENTRES = {f"{s}{n}": f"{s.lower()}_{j}" for s in "RL" for n, j in (
    ("HJC", "upleg"), ("KJC", "lowleg"), ("AJC", "talocrural"), ("SJC", "uparm"), ("EJC", "lowarm"))}
