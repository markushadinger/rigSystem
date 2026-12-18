from dataclasses import dataclass
from typing import Sequence

from maya.api import OpenMaya
from maya.api.OpenMaya import MVector, MMatrix, MPoint

from src.lib import transform
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler


@dataclass
class IkTPoseOffset:
    control: Node
    zero: Node
    sampler: Sequence[MatrixSampler]
    t_pose_vector: MVector | None = None
    flip_aim: bool = False
    aim_axis: str = "x"
    up_axis: str = "y"
    world_up_vector: MVector = MVector(0, 1, 0)
    world_up_axis: str = "y"

    def build(self):
        bind_matrix = transform.get_matrix(self.zero)
        zero_point = self.get_t_pose_point() if self.t_pose_vector else matrix.get_point(bind_matrix)

        transform.reset_matrix(self.zero)
        transform.set_position(self.zero, zero_point)

        control_matrix = self.get_control_matrix(bind_matrix)
        transform.set_matrix(self.control, control_matrix)

    def get_t_pose_point(self) -> MPoint:
        matrices = [s.sample() for s in self.sampler]
        points = [matrix.get_point(m) for m in matrices]
        distances = [a.distanceTo(b) for a, b in zip(points[:-1], points[1:])]

        return points[0] + (self.t_pose_vector * sum(distances))

    def get_control_matrix(self, mtx: MMatrix) -> MMatrix:
        aim_vector = matrix.get_axis(mtx, self.aim_axis) * (-1 if self.flip_aim else 1)
        up_vector = matrix.get_axis(mtx, self.up_axis)

        return matrix.get_matrix_from_aim_up_pos(
            aim_vector=aim_vector,
            aim_axis=self.aim_axis,
            up_vector=up_vector,
            up_axis=self.world_up_axis,
            pos=matrix.get_point(mtx)
        )


@dataclass()
class FkTPoseOffset:
    controls: list[Node]
    zeros: list[Node]
    sampler: Sequence[MatrixSampler]
    t_pose_vector: MVector | None = None
    aim_axis: str = "x"
    up_axis: str = "y"
    world_aim_vector: MVector = MVector(1, 0, 0)
    world_up_vector: MVector = MVector(0, 1, 0)
    flip_aim: bool = False

    def build(self):
        bind_matrices = [s.sample() for s in self.sampler]

        t_pose_matrix = matrix.get_matrix_from_aim_up_pos(
            aim_axis=self.aim_axis,
            up_axis=self.up_axis,
            aim_vector=self.world_aim_vector,
            up_vector=self.world_up_vector,
            pos=matrix.get_point(bind_matrices[0])
        )

        flipped_aim_vector = matrix.get_axis(t_pose_matrix, self.aim_axis) * (-1 if self.flip_aim else 1)
        t_pose_matrix = matrix.set_axis(t_pose_matrix, self.aim_axis, flipped_aim_vector)

        # set root
        transform.set_matrix(self.zeros[0], t_pose_matrix)
        transform.set_matrix(self.controls[0], bind_matrices[0])

        for mtx, ctrl, zero in zip(bind_matrices[1:], self.controls[1:], self.zeros[1:]):
            transform.reset_rotation(zero, world_space=False)
            transform.set_matrix(ctrl, mtx)
