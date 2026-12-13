from maya.api import OpenMaya

from src.lib import transform
from src.lib.nodes import Plug, Node


class MatrixSampler:
    def __init__(self):
        pass

    def sample(self) -> OpenMaya.MMatrix:
        return OpenMaya.MMatrix()


class MatrixPlugSampler(MatrixSampler):
    def __init__(self, plug: Plug):
        super().__init__()
        self.plug = plug

    def sample(self) -> OpenMaya.MMatrix:
        return OpenMaya.MMatrix(self.plug.value)


class TransformSampler(MatrixSampler):
    def __init__(self, t: Node):
        super().__init__()
        self.transform = t

    def sample(self) -> OpenMaya.MMatrix:
        return transform.get_matrix(self.transform)
