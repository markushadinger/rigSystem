from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node
from src.lib.constants import MATRIX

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


class Aim(Component):

    def __init__(self, name: naming.Name):
        super().__init__(name)

        # ---- io
        self.in_start_mtx = self.register_input("in_mtx", **MATRIX)
        self.in_end_mtx = self.register_input("target_mtx", **MATRIX)
        self.up_mtx = self.register_input("up_mtx", **MATRIX)
        self.out_mtx = self.register_output("out_mtx", **MATRIX)
        self.aim_axis: str = 'x'
        self.up_axis: str = "z"

    def build(self):
        up_axis = Node(self.name(suffix="axis")).create("axisFromMatrix")
        up_axis.input.connect(self.up_mtx)
        up_axis.axis.value = "xyz".index(self.up_axis)

        aim_mtx = Node(self.name(suffix="aim")).create("aimMatrix")
        aim_mtx.inputMatrix.connect(self.in_start_mtx)
        aim_mtx.primaryTargetMatrix.connect(self.in_end_mtx)
        aim_mtx.primaryInputAxis.value = VECTOR_MAPPING[self.aim_axis]
        aim_mtx.primaryMode.value = 1
        aim_mtx.secondaryTargetVector.connect(up_axis.output)
        aim_mtx.secondaryInputAxis.value = VECTOR_MAPPING[self.up_axis]
        aim_mtx.secondaryMode.value = 2
        self.out_mtx.connect(aim_mtx.outputMatrix)
