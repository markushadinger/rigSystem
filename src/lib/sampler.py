from maya.api import OpenMaya

from src.lib import transform
from src.lib.nodes import Plug, Node


class Sampler:
    def sample(self) -> OpenMaya.MMatrix:
        return OpenMaya.MMatrix()


class MatrixSampler(Sampler):
    def __init__(self, matrix: OpenMaya.MMatrix):
        self.matrix = matrix

    def sample(self) -> OpenMaya.MMatrix:
        return self.matrix


class MatrixPlugSampler(Sampler):
    def __init__(self, plug: Plug):
        self.plug = plug

    def sample(self) -> OpenMaya.MMatrix:
        return OpenMaya.MMatrix(self.plug.value)


class TransformSampler(Sampler):
    def __init__(self, t: Node):
        self.transform = t

    def sample(self) -> OpenMaya.MMatrix:
        return transform.get_matrix(self.transform)
