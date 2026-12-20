from maya.api import OpenMaya

from src.lib import transform
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.sampler import Sampler
from src.rig.snippets import ik


class PoleVectorOffsetSystem:

    def __init__(
            self,
            zero: Node,
            control: Node,
            start: Sampler,
            end: Sampler,
            pole: Sampler,
            distance: float,
            t_pose_match_axis: str | None = None
    ):
        self.zero = zero
        self.control = control
        self.distance = distance
        self.start = start
        self.end = end
        self.pole = pole
        self.t_pose_match_axis = t_pose_match_axis

        self._relative_to_pose = None

    def build(self):
        # TODO: this needs a refactor. all offset systems should have a dedicated tpose branch
        if self._relative_to_pose:
            self.tpose()
            return

        matrices = [self.start.sample(), self.pole.sample(), self.end.sample()]
        pnt = ik.get_pole_point(*matrices, self.distance)
        transform.set_position(self.zero, pnt)

        bind_mtx = transform.get_matrix(self.control)

        self.set_tpose_point(matrices[0])

        transform.set_matrix(self.control, bind_mtx)

        self._relative_to_pose = transform.get_position(self.control) - matrix.get_point(matrices[1])

    def tpose(self):
        tpose_pnt = matrix.get_point(self.pole.sample()) + self._relative_to_pose
        transform.set_position(self.zero, tpose_pnt)
        self.set_tpose_point(self.start.sample())

    def set_tpose_point(self, root_mtx: OpenMaya.MMatrix):
        if not self.t_pose_match_axis:
            return

        pnt = transform.get_position(self.zero)
        match_index = "xyz".index(self.t_pose_match_axis)
        target_point = matrix.get_point(root_mtx)
        pnt[match_index] = target_point[match_index]
        transform.set_position(self.zero, pnt)
