import math
from typing import Sequence

from maya.api import OpenMaya

from src.components.component import Component
from src.lib import joint
from src.lib import tree, transform
from src.lib.math import matrix
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.module.deferred_plug import MATRIX, FLOAT
from src.rig.snippets import ik


class IK(Component):

    def __init__(self, name: Name, sampler: Sequence[MatrixSampler]):
        super().__init__(name)

        # --- io
        self.in_parent_mtx = self.register_input("parent_mtx", **MATRIX)
        self.in_driver_mtx = self.register_input("driver_mtx", **MATRIX)
        self.in_pole_mtx = self.register_input("pole_mtx", **MATRIX)
        self.in_stretch_flt = self.register_input("stretch_flt", **FLOAT, multi=True, dv=1)

        self.out_mtx = self.register_output("out_mtx", **MATRIX, multi=True)

        # --- settings
        self.parent_node: Node | None = None

        self.pole_vector_distance = 10.0
        self.pole_index: str | None = None
        self._additions = []

        # --- data
        self._sampler = sampler
        self._joints: list[Node] = []

    def build(self):
        super().build()
        matrices = [s.sample() for s in self._sampler]

        # build chain
        self._joints = joint.create_chain(
            matrices=matrices,
            name=self.name.replace(suffix="jnt"),
            skin_joint=False
        )
        self._joints[0].offsetParentMatrix.connect(self.in_parent_mtx)
        transform.set_matrix(self._joints[0], matrices[0])

        # setup ik
        ik_handle, pole_constraint = ik.build_pole_ik(
            name=self.name.replace(suffix="ikh"),
            chain=self._joints,
            driver_plug=self.in_driver_mtx,
            pole_plug=self.in_pole_mtx
        )

        transform.set_matrix(ik_handle, matrices[-1])

        self._setup_stretch()

        if self.parent_node:
            tree.parent(self._joints[0], self.parent_node)
            tree.parent(ik_handle, self.parent_node)
            tree.parent(pole_constraint, self.parent_node)

        for i, jnt in enumerate(self._joints):
            self.out_mtx[i].connect(jnt.worldMatrix[0])

    def _setup_stretch(self):
        """
        connect the stretch attributes to the joints.
        ignore inputs that are not connected
        :return:
        """
        stretch_indices = self.in_stretch_flt.connected_indices()
        for i in stretch_indices:
            jnt = self._joints[i + 1]
            stretch_node = Node(self.name.replace(suffix="div", index=i)).create("multiplyDivide")
            stretch_node.input1.value = jnt.t.value[0]
            stretch_node.input2X.connect(self.in_stretch_flt[i])
            stretch_node.input2Y.connect(self.in_stretch_flt[i])
            stretch_node.input2Z.connect(self.in_stretch_flt[i])
            jnt.t.connect(stretch_node.output)


class Stretch(Component):

    def __init__(self, name: Name, sampler: Sequence[MatrixSampler]):
        super().__init__(name)

        # ----- io
        self.in_start_mtx = self.register_input("in_start_mtx", **MATRIX)
        self.in_end_mtx = self.register_input("in_end_mtx", **MATRIX)
        self.in_inv_scale_mtx = self.register_input("in_inverse_mtx", **MATRIX)
        self.in_custom_stretch = self.register_input("in_custom_stretch", **FLOAT, multi=True, dv=1)
        self.in_soft_radius = self.register_input("in_soft_radius", **FLOAT)
        self.out_length_flts = self.register_output("out_flts", **FLOAT, multi=True)

        # ---- settings
        self.enable_soft_ik = True

        # ---- data
        self._sampler = sampler

    def build(self):
        super().build()

        guide_matrices = [s.sample() for s in self._sampler]
        points = [matrix.get_point(m) for m in guide_matrices]
        distances = [p1.distanceTo(p2) for p1, p2 in zip(points, points[1:])]
        chain_length = Node(self.name.replace(suffix="sum")).create("sum")

        segment_count = len(distances)

        start_mtx = OpenMaya.MMatrix(self.in_start_mtx.value)
        start_offset = guide_matrices[0] * start_mtx.inverse()

        end_mtx = OpenMaya.MMatrix(self.in_end_mtx.value)
        end_offset = guide_matrices[-1] * end_mtx.inverse()

        start_mmlt = Node(self.name.replace(suffix="mmlt", index="start")).create("multMatrix")
        start_mmlt.matrixIn[0].value = start_offset
        start_mmlt.matrixIn[1].connect(self.in_start_mtx)
        start_mmlt.matrixIn[2].connect(self.in_inv_scale_mtx)

        end_mmlt = Node(self.name.replace(suffix="mmlt", index="end")).create("multMatrix")
        end_mmlt.matrixIn[0].value = end_offset
        end_mmlt.matrixIn[1].connect(self.in_end_mtx)
        end_mmlt.matrixIn[2].connect(self.in_inv_scale_mtx)

        # set default length values
        for i, d in enumerate(distances):
            chain_length.input[i].value = d

        for i in range(segment_count):
            mult = Node(self.name.replace(suffix="mult", index=i)).create("multiply")
            mult.input[0].value = distances[i]
            mult.input[1].connect(self.in_custom_stretch[i])
            chain_length.input[i].connect(mult.output)

        control_distance = Node(self.name.replace(suffix="distance")).create("distanceBetween")
        control_distance.inMatrix1.connect(start_mmlt.matrixSum)
        control_distance.inMatrix2.connect(end_mmlt.matrixSum)

        if self.enable_soft_ik:
            soft_start = Node(self.name.replace(index="soft", suffix="minus")).create("subtract")
            soft_start.input1.connect(chain_length.output)
            soft_start.input2.connect(self.in_soft_radius)

            exp_length = Node(self.name.replace(index="soft", suffix="minus")).create("subtract")
            exp_length.input1.connect(control_distance.distance)
            exp_length.input2.connect(soft_start.output)

            exp_divide = Node(self.name.replace(index="soft", suffix="div")).create("divide")
            exp_divide.input1.connect(exp_length.output)
            exp_divide.input2.connect(self.in_soft_radius)

            neg_mult = Node(self.name.replace(index="soft", suffix="mult")).create("multiply")
            neg_mult.input[0].connect(exp_divide.output)
            neg_mult.input[1].value = -1

            power = Node(self.name.replace(index="soft", suffix="pow")).create("power")
            power.input.value = math.e
            power.exponent.connect(neg_mult.output)

            one_minus = Node(self.name.replace(index="soft", suffix="minus")).create("subtract")
            one_minus.input1.value = 1
            one_minus.input2.connect(power.output)

            neg_mult = Node(self.name.replace(index="soft", suffix="mult")).create("multiply")
            neg_mult.input[0].connect(one_minus.output)
            neg_mult.input[1].connect(self.in_soft_radius)

            soft_distance = Node(self.name.replace(index="soft", suffix="sum")).create("sum")
            soft_distance.input[0].connect(neg_mult.output)
            soft_distance.input[1].connect(soft_start.output)

            condition = Node(self.name.replace(index="soft", suffix="cond")).create("condition")
            condition.firstTerm.connect(control_distance.distance)
            condition.secondTerm.connect(soft_start.output)
            condition.operation.value = 4  # <
            condition.colorIfTrueR.connect(control_distance.distance)
            condition.colorIfFalseR.connect(soft_distance.output)

            factor = Node(self.name.replace(suffix="div")).create("divide")
            factor.input1.connect(control_distance.distance)
            factor.input2.connect(condition.outColorR)
            stretch_plug = factor.output

        else:
            factor = Node(self.name.replace(suffix="div")).create("divide")
            factor.input1.connect(control_distance.distance)
            factor.input2.connect(chain_length.output)
            stretch_plug = factor.output

        maximum = Node(self.name.replace(suffix="max")).create("max")
        maximum.input[0].value = 1
        maximum.input[1].connect(stretch_plug)

        for i in range(segment_count):
            final_mult = Node(self.name.replace(index=i, suffix="mult")).create("multiply")
            final_mult.input[0].connect(maximum.output)
            final_mult.input[1].connect(self.in_custom_stretch[i])
            out_plug = final_mult.output

            self.out_length_flts[i].connect(out_plug)
