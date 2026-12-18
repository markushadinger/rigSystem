from maya.api import OpenMaya

from src.components.component import Component
from src.lib import guide
from src.lib.naming import Name
from src.lib.nodes import Node, Plug
from src.lib.sampler import MatrixSampler


class MatrixBlend(Component):

    def __init__(self, name: Name):
        super().__init__(name)

        # --- io
        self.in_a = self.register_input("in_a", dt="matrix")
        self.in_b = self.register_input("in_b", dt="matrix")
        self.in_blend = self.register_input("in_blend", at="float", dv=1)
        self.in_blend_rotate = self.register_input("in_blend_rotate", at="float", dv=1)
        self.in_blend_scale = self.register_input("in_blend_scale", at="float", dv=1)
        self.in_blend_translate = self.register_input("in_blend_translate", at="float", dv=1)
        self.in_blend_shear = self.register_input("in_blend_shear", at="float", dv=0)
        self.out = self.register_output("out", dt="matrix")

        # --- settings
        self.sampler: MatrixSampler | None = None

    def build(self):
        super().build()
        a_plug, b_plug = self.get_ab_plug()
        blend_mtx = Node(self.name.replace(index="local", suffix="mblend")).create("blendMatrix")
        blend_mtx.inputMatrix.connect(a_plug)
        blend_mtx.target[0].targetMatrix.connect(b_plug)
        blend_mtx.target[0].weight.connect(self.in_blend)
        blend_mtx.target[0].rotateWeight.connect(self.in_blend_rotate)
        blend_mtx.target[0].translateWeight.connect(self.in_blend_translate)
        blend_mtx.target[0].scaleWeight.connect(self.in_blend_scale)
        blend_mtx.target[0].shearWeight.connect(self.in_blend_shear)
        self.out.connect(blend_mtx.outputMatrix)

    def get_ab_plug(self) -> tuple[Plug, Plug]:
        if self.sampler is None:
            return self.in_a, self.in_b

        mtx = self.sampler.sample()
        a_mtx = OpenMaya.MMatrix(self.in_a.value)
        b_mtx = OpenMaya.MMatrix(self.in_b.value)

        a_offset_mtx = a_mtx * mtx.inverse()
        b_offset_mtx = b_mtx * mtx.inverse()

        a_mmlt = Node(self.name.replace(index="a", suffix="mmlt")).create("multMatrix")
        a_mmlt.matrixIn[0].value = a_offset_mtx.inverse()
        a_mmlt.matrixIn[1].connect(self.in_a)

        b_mmlt = Node(self.name.replace(index="b", suffix="mmlt")).create("multMatrix")
        b_mmlt.matrixIn[0].value = b_offset_mtx.inverse()
        b_mmlt.matrixIn[1].connect(self.in_b)

        return a_mmlt.matrixSum, b_mmlt.matrixSum


class MatrixLocalBlend(MatrixBlend):

    def __init__(self, name: Name):
        super().__init__(name)

        self.maintain_offset: bool = True

    def build(self):
        super(Component).build()
        inverse_mtx = Node(self.name.replace(index="local", suffix="minv")).create("inverseMatrix")
        inverse_mtx.inputMatrix.connect(self.in_mtx.plug)

        local_mtx = Node(self.name.replace(index="local", suffix="mmlt")).create("multMatrix")
        local_mtx.matrixIn[0].connect(self.in_blend.plug)
        local_mtx.matrixIn[1].connect(inverse_mtx.outputMatrix)

        blend_mtx = Node(self.name.replace(index="local", suffix="mblend")).create("blendMatrix")
        blend_mtx.inputMatrix.value = local_mtx.matrixSum.value if self.maintain_offset else OpenMaya.MMatrix.kIdentity
        blend_mtx.target[0].targetMatrix.connect(local_mtx.matrixSum)
        blend_mtx.target[0].rotateWeight.connect(self.in_blend_rotate.plug)
        blend_mtx.target[0].translateWeight.connect(self.in_blend_translate.plug)
        blend_mtx.target[0].scaleWeight.connect(self.in_blend_scale.plug)

        global_mtx = Node(self.name.replace(index="local", suffix="mmlt")).create("multMatrix")
        global_mtx.matrixIn[0].connect(blend_mtx.outputMatrix)
        global_mtx.matrixIn[1].connect(self.in_mtx.plug)

        self.out_mtx.plug.connect(global_mtx.matrixSum)


class MatrixNormalBlend(MatrixBlend):

    def __init__(self, name: Name):
        super().__init__(name)

        self.index: bool = True

    def build(self):
        guide_mtx = guide.get_world_matrix(self.name.replace(index=self.index))

        base_mtx = Node(self.name.replace(index="local", suffix="mmlt")).create("multMatrix")
        base_mtx.matrixIn[0].value = guide_mtx
        base_mtx.matrixIn[1].connect(self.in_mtx.plug)

        target_mtx = Node(self.name.replace(index="local", suffix="mmlt")).create("multMatrix")
        target_mtx.matrixIn[0].value = guide_mtx
        target_mtx.matrixIn[1].connect(self.in_blend.plug)

        blend_mtx = Node(self.name.replace(index="local", suffix="mblend")).create("blendMatrix")
        blend_mtx.inputMatrix.connect(base_mtx.matrixSum)
        blend_mtx.target[0].targetMatrix.connect(target_mtx.matrixSum)
        blend_mtx.target[0].rotateWeight.connect(self.in_blend_rotate.plug)
        blend_mtx.target[0].translateWeight.connect(self.in_blend_translate.plug)
        blend_mtx.target[0].scaleWeight.connect(self.in_blend_scale.plug)

        global_mtx = Node(self.name.replace(index="local", suffix="mmlt")).create("multMatrix")
        global_mtx.matrixIn[0].value = guide_mtx.inverse()
        global_mtx.matrixIn[1].connect(blend_mtx.outputMatrix)

        self.out_mtx.plug.connect(global_mtx.matrixSum)
