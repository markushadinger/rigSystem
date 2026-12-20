from dataclasses import dataclass
from typing import Sequence

from maya.api.OpenMaya import MVector, MMatrix, MPoint

from src.lib import transform
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.sampler import Sampler


@dataclass
class IkTPoseOffset:
    control: Node
    zero: Node
    sampler: Sequence[Sampler]
    t_pose_vector: MVector | None = None
    flip_aim: bool = False
    aim_axis: str = "x"
    up_axis: str = "y"
    world_aim_axis: str = "x"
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
            aim_axis=self.world_aim_axis,
            up_vector=up_vector,
            up_axis=self.world_up_axis,
            pos=matrix.get_point(mtx)
        )


@dataclass()
class FkTPoseOffset:
    controls: list[Node]
    zeros: list[Node]
    sampler: Sequence[Sampler]
    world_sampler: Sampler

    def build(self):
        bind_matrices = [s.sample() for s in self.sampler]

        world_matrix = self.world_sampler.sample()
        world_matrix = matrix.set_point(world_matrix, matrix.get_point(bind_matrices[0]))

        # set root
        transform.set_matrix(self.zeros[0], world_matrix)
        transform.set_matrix(self.controls[0], bind_matrices[0])

        for mtx, ctrl, zero in zip(bind_matrices[1:], self.controls[1:], self.zeros[1:]):
            transform.reset_rotation(zero, world_space=False)
            transform.set_matrix(ctrl, mtx)


@dataclass
class IkStraightOffset:
    control: Node
    zero: Node
    sampler: Sequence[Sampler]
    axis: str
    orientation_sampler: Sampler
    aim_axis: str = "x"
    orientation_aim_axis = "x"
    up_axis = "z"
    orientation_up_axis: str = "y"

    def build(self):
        matrices = [s.sample() for s in self.sampler]
        points = [matrix.get_point(m) for m in matrices]
        distances = [a.distanceTo(b) for a, b in zip(points[:-1], points[1:])]
        distance = sum(distances)

        orientation_mtx = self.orientation_sampler.sample()
        orientation_aim = matrix.get_axis(orientation_mtx, self.axis)

        oriented_vector = orientation_aim * distance
        oriented_point = points[0] + oriented_vector

        zero_mtx = matrix.get_matrix_from_aim_up_pos(
            aim_vector=matrix.get_axis(orientation_mtx, self.aim_axis),
            aim_axis=self.orientation_aim_axis,
            up_vector=matrix.get_axis(orientation_mtx, self.up_axis),
            up_axis=self.orientation_up_axis,
            pos=oriented_point
        )

        ctrl_mtx = matrices[-1]
        ctrl_mtx = matrix.get_matrix_from_aim_up_pos(
            aim_vector=matrix.get_axis(ctrl_mtx, self.aim_axis),
            aim_axis=self.orientation_aim_axis,
            up_vector=matrix.get_axis(ctrl_mtx, self.up_axis),
            up_axis=self.orientation_up_axis,
            pos=points[-1]
        )

        transform.set_matrix(self.zero, zero_mtx)
        transform.set_matrix(self.control, ctrl_mtx)


@dataclass
class MatchOrientationOffset:
    control: Node
    zero: Node
    sampler: Sampler
    orientation_sampler: Sampler
    aim_axis: str = "x"
    orientation_aim_axis: str = "x"
    up_axis: str = "z"
    orientation_up_axis: str = "y"

    def build(self):
        sample_matrix = self.sampler.sample()
        orientation_mtx = self.orientation_sampler.sample()

        zero_mtx = matrix.get_matrix_from_aim_up_pos(
            aim_vector=matrix.get_axis(orientation_mtx, self.aim_axis),
            aim_axis=self.orientation_aim_axis,
            up_vector=matrix.get_axis(orientation_mtx, self.up_axis),
            up_axis=self.orientation_up_axis,
            pos=matrix.get_point(sample_matrix)
        )

        ctrl_mtx = matrix.get_matrix_from_aim_up_pos(
            aim_vector=matrix.get_axis(sample_matrix, self.aim_axis),
            aim_axis=self.orientation_aim_axis,
            up_vector=matrix.get_axis(sample_matrix, self.up_axis),
            up_axis=self.orientation_up_axis,
            pos=matrix.get_point(sample_matrix)
        )

        transform.set_matrix(self.zero, zero_mtx)
        transform.set_matrix(self.control, ctrl_mtx)
