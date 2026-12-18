from src.lib import transform
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.snippets import ik


class PoleVectorOffsetSystem:

    def __init__(
            self,
            zero: Node,
            control: Node,
            start: MatrixSampler,
            end: MatrixSampler,
            pole: MatrixSampler,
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

    def build(self):
        matrices = [self.start.sample(), self.pole.sample(), self.end.sample()]
        pnt = ik.get_pole_point(*matrices, self.distance)
        transform.set_position(self.zero, pnt)

        bind_mtx = transform.get_matrix(self.control)

        if self.t_pose_match_axis:
            match_index = "xyz".index(self.t_pose_match_axis)
            target_point = matrix.get_point(matrices[0])
            pnt[match_index] = target_point[match_index]
            transform.set_position(self.zero, pnt)

        transform.set_matrix(self.control, bind_mtx)
