"""Joint angles as a motion laboratory computes them: a standing trial sizes the model, then inverse kinematics.

1. Every segment of the Rajagopal model is scaled with distances between landmarks of the standing avatar.
2. The scaled model is fitted to the standing avatar and the landmarks are attached to its bones.
3. Inverse kinematics is solved for every frame. The distance between landmarks and model is always reported.
"""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree

import numpy as np

from .landmarks import CENTRES, MHR_LOD1

# The model has one joint in the back and no shoulder blades. What it cannot follow there must not reach the pelvis and the
# legs, so their landmarks count far more than those of the trunk and the arms.
WEIGHTS = {**{f"{s}{n}": w for s in "RL" for n, w in (("ASI", 60), ("PSI", 60), ("HJC", 60), ("KJC", 60), ("AJC", 60), ("LFC", 20), ("MFC", 20), ("LMAL", 20),
                                                      ("MMAL", 20), ("CAL", 20), ("TOE", 20), ("MT5", 20), ("ACR", 3), ("SJC", 1), ("EJC", 1))}, "C7": 3}
# the bike and the run bend more than the ranges of the published model
_RANGES = {"hip_flexion": (-40, 150), "knee_angle": (0, 150), "ankle_angle": (-50, 60), "elbow_flex": (0, 155), "lumbar_extension": (-100, 60),
           "arm_flex": (-90, 215), "arm_add": (-120, 90), "arm_rot": (-150, 120), "pro_sup": (-20, 160), "hip_adduction": (-50, 40), "hip_rotation": (-50, 50)}


def to_opensim(points: np.ndarray) -> np.ndarray:
    """Synthlete axes (left, up, forward) to OpenSim axes (forward, up, right)."""
    return np.stack([points[..., 2], points[..., 1], -points[..., 0]], -1)


def skin_landmarks(vertices: np.ndarray) -> dict[str, np.ndarray]:
    return {name: vertices[..., i, :] for name, i in MHR_LOD1.items()}


def write_trc(path, markers: dict[str, np.ndarray], fps: float) -> None:
    names, n = list(markers), len(next(iter(markers.values())))
    rows = np.concatenate([to_opensim(markers[k]) for k in names], 1)
    with open(path, "w") as f:
        f.write(f"PathFileType\t4\t(X/Y/Z)\t{Path(path).name}\nDataRate\tCameraRate\tNumFrames\tNumMarkers\tUnits\tOrigDataRate\tOrigDataStartFrame\tOrigNumFrames\n")
        f.write(f"{fps}\t{fps}\t{n}\t{len(names)}\tm\t{fps}\t1\t{n}\nFrame#\tTime\t" + "\t\t\t".join(names) + "\t\t\n\t\t")
        f.write("\t".join(f"{a}{i + 1}" for i in range(len(names)) for a in "XYZ") + "\n\n")
        for i, row in enumerate(rows):
            f.write(f"{i + 1}\t{i / fps:.6f}\t" + "\t".join(f"{x:.6f}" for x in row) + "\n")


def _rotation_between(a, b):
    v, c = np.cross(a, b), float(a @ b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def _to_xyz(r):
    """Body fixed X-Y-Z angles, the convention of OpenSim offset frames."""
    return np.array([np.arctan2(-r[1, 2], r[2, 2]), np.arcsin(np.clip(r[0, 2], -1, 1)), np.arctan2(-r[0, 1], r[0, 0])])


class Skeleton:
    """The Rajagopal model at the size of one avatar."""

    def __init__(self, model_file, standing: dict[str, np.ndarray], axes: dict[str, np.ndarray] | None = None):
        import opensim as osim
        self.osim = osim
        osim.Logger.setLevelString("Error")
        model = osim.Model(str(model_file))
        model.updForceSet().clearAndDestroy()
        coords = model.updCoordinateSet()
        for i in range(coords.getSize()):
            c = coords.get(i)
            for name, (a, b) in _RANGES.items():
                if c.getName().startswith(name) and not c.getName().endswith("beta"):
                    c.setRangeMin(np.radians(a)); c.setRangeMax(np.radians(b))
            if c.getName().startswith(("subtalar", "mtp", "wrist", "pro_sup")):
                c.setDefaultLocked(c.getName().startswith(("mtp", "wrist")))
        for side in "rl":
            self._plain_hinge(model, f"walker_knee_{side}")
        model.finalizeConnections()
        self.names = [n for n in [*MHR_LOD1, *CENTRES] if model.getMarkerSet().contains(n)]
        target = {n: to_opensim(np.asarray(standing[n])) for n in self.names}
        self.standing = target
        self.model = self._scale(model, target)
        self._place_joints(target)
        self._align_axes(target, {k: to_opensim(np.asarray(v)) for k, v in (axes or {}).items()})
        self._attach(target)

    def _plain_hinge(self, model, name):
        """The published knee twists and slides the shin as it bends. The knee of the avatar is a hinge, so is this one.

        With the coupling left in, the foot joints have to undo it and show 20 degrees of motion that never happened.
        """
        osim = self.osim
        moves = osim.CustomJoint.safeDownCast(model.updJointSet().get(name)).upd_SpatialTransform()
        for axis in ("rotation2", "rotation3", "translation1", "translation2", "translation3"):
            one = getattr(moves, f"upd_{axis}")()
            straight = one.getFunction().calcValue(osim.Vector(1, 0.0))
            one.set_function(osim.Constant(straight))

    def _positions(self, model, state):
        model.realizePosition(state)
        out = {}
        for n in self.names:
            p = model.getMarkerSet().get(n).getLocationInGround(state)
            out[n] = np.array([p[0], p[1], p[2]])
        return out

    def _scale(self, model, target):
        osim = self.osim
        state = model.initSystem()
        generic = self._positions(model, state)
        mid = lambda p, *n: np.mean([p[k] for k in n], 0)
        gap = lambda p, a, b: np.linalg.norm(mid(p, *a) - mid(p, *b))
        ratio = lambda a, b: gap(target, a, b) / gap(generic, a, b)
        both = lambda a, b: np.mean([ratio([s + x for x in a], [s + x for x in b]) for s in "RL"])
        pelvis = ratio(["RASI", "LASI"], ["RPSI", "LPSI"]), ratio(["RHJC"], ["LHJC"])
        trunk = ratio(["C7"], ["RPSI", "LPSI"])
        thigh, shin, foot = both(["HJC"], ["KJC"]), both(["KJC"], ["AJC"]), both(["CAL"], ["TOE", "MT5"])
        arm, fore = both(["SJC"], ["EJC"]), both(["EJC"], ["FAradius", "FAulna"])
        knee, ankle, wide = both(["LFC"], ["MFC"]), both(["LMAL"], ["MMAL"]), ratio(["RSJC"], ["LSJC"])
        factors = {"pelvis": (pelvis[0], np.mean(pelvis), pelvis[1]), "torso": (trunk, trunk, wide)}
        for s in "rl":
            factors |= {f"femur_{s}": (knee, thigh, knee), f"patella_{s}": (knee, thigh, knee), f"tibia_{s}": (ankle, shin, ankle),
                        **{f"{b}_{s}": (foot, foot, foot) for b in ("talus", "calcn", "toes")}, f"humerus_{s}": (arm,) * 3,
                        **{f"{b}_{s}": (fore,) * 3 for b in ("ulna", "radius", "hand")}}
        scales = osim.ScaleSet()
        for body, f in factors.items():
            if not model.getBodySet().contains(body):
                continue
            one = osim.Scale()
            one.setSegmentName(body); one.setScaleFactors(osim.Vec3(*[float(x) for x in f])); one.setApply(True)
            scales.cloneAndAppend(one)
        model.scale(state, scales, True)
        self.scale_factors = {k: tuple(round(float(x), 3) for x in v) for k, v in factors.items()}
        return model

    def _solve(self, table, accuracy=1e-6):
        """Inverse kinematics on {name: (frames, 3)} in OpenSim axes. Returns the angles and the landmark distances."""
        osim = self.osim
        n = len(next(iter(table.values())))
        t = osim.TimeSeriesTableVec3()
        t.setColumnLabels(self.names)
        for i in range(n):
            t.appendRow(i * .01, osim.RowVectorVec3([osim.Vec3(*[float(x) for x in table[k][i]]) for k in self.names]))
        weights = osim.SetMarkerWeights()
        for k in self.names:
            weights.cloneAndAppend(osim.MarkerWeight(k, float(WEIGHTS.get(k, .5))))
        state = self.model.initSystem()
        solver = osim.InverseKinematicsSolver(self.model, osim.MarkersReference(t, weights), osim.SimTKArrayCoordinateReference(), float("inf"))
        solver.setAccuracy(accuracy)
        coords = self.model.getCoordinateSet()
        values, errors, self.transforms = np.zeros((n, coords.getSize())), np.zeros((n, len(self.names))), []
        for i in range(n):
            state.setTime(i * .01)
            self._first(solver, state, {k: v[0] for k, v in table.items()}) if i == 0 else solver.track(state)
            self.model.realizePosition(state)
            values[i] = [coords.get(j).getValue(state) for j in range(coords.getSize())]
            p = self._positions(self.model, state)
            errors[i] = [np.linalg.norm(p[k] - table[k][i]) for k in self.names]
            self.transforms.append(self._bodies(state))
        self.state = state
        return values, errors

    def _first(self, solver, state, wanted):
        """The first picture. Started with the arms down, the solver never finds arms that are overhead: try several starts."""
        coords, best, arms = self.model.getCoordinateSet(), None, [k for k in self.names if k[1:3] in ("SJ", "EJ", "FA")]
        start = [coords.get(j).getValue(state) for j in range(coords.getSize())]
        for pose in (None, (90, 0, 0, 30), (160, -10, 0, 20), (160, -10, -60, 20), (160, -10, 60, 20)):
            for j, value in enumerate(start):
                if not coords.get(j).getLocked(state):
                    coords.get(j).setValue(state, value, False)
            for s in "rl" if pose else "":
                for name, value in zip(("arm_flex", "arm_add", "arm_rot", "elbow_flex"), pose):
                    coords.get(f"{name}_{s}").setValue(state, float(np.radians(value)), False)
            solver.assemble(state)
            at = self._positions(self.model, state)
            error = float(np.mean([np.linalg.norm(at[k] - wanted[k]) for k in arms]))
            if best is None or error < best[0] - .003:         # the usual start wins unless another is clearly closer
                best = error, [coords.get(j).getValue(state) for j in range(coords.getSize())]
            if best[0] < .015:
                break
        for j, value in enumerate(best[1]):
            if not coords.get(j).getLocked(state):
                coords.get(j).setValue(state, value, False)
        solver.assemble(state)

    def _bodies(self, state):
        out = []
        bodies = self.model.getBodySet()
        for j in range(bodies.getSize()):
            x = bodies.get(j).getTransformInGround(state)
            r, p = x.R(), x.p()
            out.append([[r.get(a, b) for b in range(3)] + [p[a]] for a in range(3)])
        return out

    def _place_joints(self, target, rounds=6):
        """Move the hips in the pelvis and the shoulders in the trunk to the joint centres of the avatar.

        Pelvis and trunk then follow their own landmarks, not a compromise with the width of a generic pelvis.
        """
        osim, joints = self.osim, self.model.getJointSet()
        moves = [(j, f"{s.upper()}{c}") for s in "rl" for j, c in ((f"hip_{s}", "HJC"), (f"acromial_{s}", "SJC"))]
        for _ in range(rounds):
            self._solve({k: v[None] for k, v in target.items()})
            ground = self.model.getGround()
            found = []
            for joint, centre in moves:
                frame = joints.get(joint).get_frames(0)
                here = ground.findStationLocationInAnotherFrame(self.state, osim.Vec3(*[float(x) for x in target[centre]]), frame.findBaseFrame())
                found.append([here.get(i) for i in range(3)])
            for (joint, centre), here in zip(moves, found):
                self.model.updJointSet().get(joint).upd_frames(0).set_translation(osim.Vec3(*here))
                marker = self.model.updMarkerSet().get(centre)
                if marker.getParentFrame().getName() == self.model.getJointSet().get(joint).get_frames(0).findBaseFrame().getName():
                    marker.set_location(osim.Vec3(*here))
            self.model.finalizeConnections()

    def _align_axes(self, target, axes):
        """Turn the knee and ankle hinges of the model onto those of the avatar, without moving the standing pose."""
        if not axes:
            return
        osim = self.osim
        self._solve({k: v[None] for k, v in target.items()})
        world = lambda frame: np.array([[frame.getTransformInGround(self.state).R().get(a, b) for b in range(3)] for a in range(3)])
        changes, self.axis_corrections = [], {}
        for name, axis in axes.items():
            joint = self.model.getJointSet().get(("walker_" if name.startswith("knee") else "") + name)
            hinge = world(joint.get_frames(0))[:, 0 if name.startswith("knee") else 2]
            axis = axis * np.sign(axis @ hinge)
            turn = _rotation_between(hinge, axis)
            self.axis_corrections[name] = round(float(np.degrees(np.arccos(np.clip(hinge @ axis, -1, 1)))), 1)
            for i in (0, 1):
                frame = joint.get_frames(i)
                changes.append((joint.getName(), i, _to_xyz(world(frame.findBaseFrame()).T @ turn @ world(frame))))
        for name, i, angles in changes:
            self.model.updJointSet().get(name).upd_frames(i).set_orientation(osim.Vec3(*[float(x) for x in angles]))
        self.model.finalizeConnections()

    def _attach(self, target):
        self._solve({k: v[None] for k, v in target.items()})
        ground = self.model.getGround()
        for k in self.names:
            if k in CENTRES:                       # the centres belong to the model, they stay where its joints are
                continue
            marker = self.model.updMarkerSet().get(k)
            frame = marker.getParentFrame()
            here = ground.findStationLocationInAnotherFrame(self.state, self.osim.Vec3(*[float(x) for x in target[k]]), frame)
            marker.set_location(here)
        self.model.finalizeConnections()

    def _shoulders(self, marks: dict[str, np.ndarray]) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """How far each shoulder leaves its place on the trunk, and the landmarks without that.

        A shoulder rises by up to 10 cm when the arm goes overhead. The model has no shoulder blade: it would pull on the
        trunk and bend the arm to follow. Without the shift, the arm angles say how the arm is turned on the trunk.
        """
        trunk = ("C7", "RACR", "LACR")
        if any(k not in marks for k in trunk):
            return marks, {}
        rest, now = np.stack([self.standing[k] for k in trunk]), np.stack([marks[k] for k in trunk], 1)
        u, _, vt = np.linalg.svd(np.einsum("ki,fkj->fij", rest - rest.mean(0), now - now.mean(1, keepdims=True)))
        flip = np.repeat(np.eye(3)[None], len(now), 0)
        flip[:, 2, 2] = np.sign(np.linalg.det(np.swapaxes(u @ vt, 1, 2)))
        turn = np.swapaxes(vt, 1, 2) @ flip @ np.swapaxes(u, 1, 2)
        shifts = {s: marks[f"{s}SJC"] - (np.einsum("fij,j->fi", turn, self.standing[f"{s}SJC"] - rest.mean(0)) + now.mean(1)) for s in "RL"}
        arm = lambda k: k[1:] in ("SJC", "EJC", "LEL", "MEL", "FAradius", "FAulna")
        return {k: v - shifts[k[0]] if arm(k) else v for k, v in marks.items()}, shifts

    def angles(self, marks: dict[str, np.ndarray], fps: float) -> dict:
        marks, shifts = self._shoulders({k: to_opensim(np.asarray(v)) for k, v in marks.items() if k in self.names})
        values, errors = self._solve(marks)
        first = self.transforms
        if errors[0].max() > .05:                  # arms far from the standing pose can lock at the first picture: go there step by step
            steps, there = np.linspace(0, 1, 16)[:-1, None], np.mean([marks[k][0] - self.standing[k] for k in ("RHJC", "LHJC")], 0)
            way = {k: np.concatenate([(1 - steps) * (self.standing[k] + there) + steps * v[0], v]) for k, v in marks.items()}
            again, better = self._solve(way)
            if better[len(steps):].mean() < errors.mean():
                values, errors, first = again[len(steps):], better[len(steps):], self.transforms[len(steps):]
        self.transforms = first
        coords = self.model.getCoordinateSet()
        names = [coords.get(j).getName() for j in range(coords.getSize())]
        turning = [coords.get(j).getMotionType() == 1 for j in range(coords.getSize())]
        data = {n: np.degrees(values[:, j]) if turning[j] else values[:, j] for j, n in enumerate(names)}
        bodies = self.model.getBodySet()
        return {"angles": data, "time": np.arange(len(values)) / fps, "landmark_error_mm": 1000 * errors, "shoulder_shift": shifts,
                "bodies": [bodies.get(j).getName() for j in range(bodies.getSize())], "transforms": np.array(self.transforms)}


def read_vtp(path) -> tuple[np.ndarray, list[list[int]]]:
    """Points and polygons of an OpenSim bone file."""
    piece = ElementTree.parse(path).getroot().find(".//Piece")
    points = np.array(piece.find("Points/DataArray").text.split(), float).reshape(-1, 3)
    arrays = {a.get("Name"): np.array((a.text or "").split(), int) for a in piece.findall("Polys/DataArray")}
    ends = arrays["offsets"]
    return points, [arrays["connectivity"][a:b].tolist() for a, b in zip(np.r_[0, ends[:-1]], ends)]


def bone_meshes(skeleton: Skeleton, folder) -> list[dict]:
    """The bones of the scaled model: body index, points in the frame of that body, polygons."""
    bodies, out = skeleton.model.getBodySet(), []
    for j in range(bodies.getSize()):
        body = bodies.get(j)
        for i in range(body.getPropertyByName("attached_geometry").size()):
            mesh = skeleton.osim.Mesh.safeDownCast(body.get_attached_geometry(i))
            path = Path(folder) / mesh.get_mesh_file() if mesh is not None else None
            if path is None or not path.exists():
                continue
            points, polygons = read_vtp(path)
            scale = mesh.get_scale_factors()
            out.append({"body": j, "name": path.stem, "points": points * [scale.get(a) for a in range(3)], "polygons": polygons})
    return out


def write_mot(path, result: dict) -> None:
    names = [n for n in result["angles"] if not n.endswith("_beta")]
    rows = np.column_stack([result["time"], *[result["angles"][n] for n in names]])
    with open(path, "w") as f:
        f.write(f"Coordinates\nversion=1\nnRows={len(rows)}\nnColumns={rows.shape[1]}\ninDegrees=yes\nendheader\ntime\t" + "\t".join(names) + "\n")
        for row in rows:
            f.write("\t".join(f"{x:.6f}" for x in row) + "\n")
