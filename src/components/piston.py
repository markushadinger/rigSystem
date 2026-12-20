from maya.api import OpenMaya

from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node, Plug
from src.lib.sampler import Sampler

TWIST_ROTATION_ORDER_MAPPING = {
    "x": 1,
    "y": 0,
    "z": 2,
}

VECTOR_MAPPING = {
    'x': [1, 0, 0],
    'y': [0, 1, 0],
    'z': [0, 0, 1],
}


class Piston(Component):

    def __init__(self, name: naming.Name, a_sampler: Sampler, b_sampler: Sampler):
        super().__init__(name)

        # -- inputs
        self.input_a: Plug = self.register_input("input_a", dt="matrix")
        self.input_b: Plug = self.register_input("input_b", dt="matrix")
        self.input_a_up: Plug = self.register_input("input_a_up", dt="matrix")
        self.input_b_up: Plug = self.register_input("input_b_up", dt="matrix")

        # --- outputs
        self.output_mtxs: Plug = self.register_output("outputs", dt="matrix", multi=True)

        # --- settings
        self.sampler_a = a_sampler
        self.sampler_b = b_sampler
        self.sample_count: int = 5
        self.aim_axis: str = 'x'
        self.start_up_axis: str = "z"
        self.end_up_axis: str = "z"
        self.up_axis: str = 'z'
        self.factors: list | None = None

    def build(self):
        super().build()

        a_plug = self.get_matrix_plug(self.input_a, self.sampler_a.sample())
        b_plug = self.get_matrix_plug(self.input_b, self.sampler_b.sample())

        factors = self.factors or [i / (self.sample_count - 1.0) for i in range(self.sample_count)]
        aim_vector = OpenMaya.MVector(VECTOR_MAPPING[self.aim_axis])

        start_up_vec = Node(self.name(index="start", suffix="up")).create("axisFromMatrix")
        start_up_vec.axis.value = "xyz".index(self.start_up_axis)
        start_up_vec.input.connect(self.input_a_up if self.input_a_up.get_in_connection() else a_plug)

        end_up_vec = Node(self.name(index="end", suffix="up")).create("axisFromMatrix")
        end_up_vec.axis.value = "xyz".index(self.end_up_axis)
        end_up_vec.input.connect(self.input_b_up if self.input_b_up.get_in_connection() else b_plug)

        start_aim_mtx = Node(self.name(index="start", suffix="aim")).create("aimMatrix")
        start_aim_mtx.inputMatrix.connect(a_plug)
        start_aim_mtx.primaryTargetMatrix.connect(b_plug)
        start_aim_mtx.primaryInputAxis.value = aim_vector
        start_aim_mtx.primaryMode.value = 1
        start_aim_mtx.secondaryTargetVector.connect(start_up_vec.output)
        start_aim_mtx.secondaryInputAxis.value = VECTOR_MAPPING[self.up_axis]
        start_aim_mtx.secondaryMode.value = 2

        end_aim_mtx = Node(self.name(index="end", suffix="aim")).create("aimMatrix")
        end_aim_mtx.inputMatrix.connect(b_plug)
        end_aim_mtx.primaryTargetMatrix.connect(a_plug)
        end_aim_mtx.primaryInputAxis.value = -aim_vector
        end_aim_mtx.primaryMode.value = 1
        end_aim_mtx.secondaryTargetVector.connect(end_up_vec.output)
        end_aim_mtx.secondaryInputAxis.value = VECTOR_MAPPING[self.up_axis]
        end_aim_mtx.secondaryMode.value = 2

        for i, factor in enumerate(factors):
            blend = Node(self.name(index=str(i), suffix="blend")).create("blendMatrix")
            blend.inputMatrix.connect(start_aim_mtx.outputMatrix)
            blend.target[0].targetMatrix.connect(end_aim_mtx.outputMatrix)
            blend.target[0].weight.value = factor

            self.output_mtxs[i].connect(blend.outputMatrix)

    def get_matrix_plug(self, plug: Plug, matrix: OpenMaya.MMatrix) -> Plug:
        plug_mtx = OpenMaya.MMatrix(plug.value)

        if plug_mtx.isEquivalent(matrix):
            return plug

        offset_mtx = matrix * plug_mtx.inverse()

        mmlt = Node(self.name(extra="offset", suffix="mmlt")).create("multMatrix")
        mmlt.matrixIn[0].value = offset_mtx
        mmlt.matrixIn[1].connect(plug)
        return mmlt.matrixSum
