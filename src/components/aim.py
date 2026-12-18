from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node
from src.rig.module.deferred_plug import DeferredPlug, MATRIX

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
        self.in_mtx = self.register_input("in_mtx", **MATRIX)
        self.target_mtx = self.register_input("target_mtx", **MATRIX)
        self.up_mtx = self.register_input("up_mtx", **MATRIX)
        self.out_mtx = self.register_output("out_mtx", **MATRIX)
        self.aim_vector: str = 'x'
        self.up_vector: str = "z"

    def build(self):
        up_axis = Node(self.name.replace(suffix="axis")).create("axisFromMatrix")
        up_axis.input.connect(self.up_mtx)
        up_axis.axis.value = "xyz".index(self.up_vector)

        aim_mtx = Node(self.name.replace(suffix="aim")).create("aimMatrix")
        aim_mtx.inputMatrix.connect(self.in_mtx)
        aim_mtx.primaryTargetMatrix.connect(self.target_mtx)
        aim_mtx.primaryInputAxis.value = VECTOR_MAPPING[self.aim_vector]
        aim_mtx.primaryMode.value = 1
        aim_mtx.secondaryTargetVector.connect(up_axis.output)
        aim_mtx.secondaryInputAxis.value = VECTOR_MAPPING[self.up_vector]
        aim_mtx.secondaryMode.value = 2
        self.out_mtx.connect(aim_mtx.outputMatrix)
