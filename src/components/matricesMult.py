from maya.api import OpenMaya

from src.components.component import Component
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.module.deferred_plug import MATRIX


class MatrixMult(Component):
    def __init__(self, name: Name):
        super().__init__(name)

        self.in_mtx = self.register_input("in_a", **MATRIX, multi=True)
        self.out_mtx = self.register_output("out", **MATRIX)

    def build(self):
        super().build()

        mmlt = Node(self.name.replace(suffix="mmlt")).create("multMatrix")

        for index in range(self.in_mtx.get_length()):
            mmlt.inMatrix[index].connect(self.in_mtx[index])
        self.out_mtx.connect(mmlt.matrixSum)


class MatricesMult(Component):

    def __init__(self, name: Name, a_is_multi=True, b_is_multi=False):
        super().__init__(name)

        self.in_a_mtx = self.register_input("in_a", **MATRIX, multi=a_is_multi)
        self.in_b_mtx = self.register_input("in_b", **MATRIX, multi=b_is_multi)
        self.out_mtx = self.register_output("out", **MATRIX, multi=a_is_multi or b_is_multi)

        self._multi = {self.in_a_mtx: a_is_multi, self.in_b_mtx: b_is_multi}

    def build(self):
        super().build()

        if not any(self._multi.values()):
            self._mult(self.name.replace(suffix="mmlt"), self.in_a_mtx, self.in_b_mtx, self.out_mtx)
            return

        indices = set()
        for plug, is_multi in self._multi.items():
            if is_multi:
                indices.update(plug.connected_indices())

        for i in sorted(indices):
            a, b = (plug[i] if is_multi else plug for plug, is_multi in self._multi.items())
            self._mult(self.name.replace(suffix="mmlt", index=i), a, b, self.out_mtx[i])

    @staticmethod
    def _mult(name: Name, a, b, out):
        mmlt = Node(name).create("multMatrix")
        mmlt.matrixIn[0].connect(a)
        mmlt.matrixIn[1].connect(b)
        out.connect(mmlt.matrixSum)


class OffsetMatrixMult(Component):
    def __init__(self, name: Name, sampler: MatrixSampler):
        super().__init__(name)
        self.in_mtx = self.register_input("in_mtx", **MATRIX)
        self.out_mtx = self.register_output("out_mtx", **MATRIX)

        self._sampler = sampler

    def build(self):
        super().build()

        target_mtx = self._sampler.sample()
        parent_mtx = OpenMaya.MMatrix(self.in_mtx.value)
        offset_mtx = target_mtx * parent_mtx.inverse()

        mmlt = Node(self.name.replace(suffix="mmlt")).create("multMatrix")
        mmlt.matrixIn[0].value = offset_mtx
        mmlt.matrixIn[1].connect(self.in_mtx)

        self.out_mtx.connect(mmlt.matrixSum)
