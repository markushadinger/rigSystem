from maya.api import OpenMaya

from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node, Plug
from src.lib.sampler import MatrixSampler
from src.rig.module.deferred_plug import MATRIX, INT8


class SpaceSwitchData:

    def __init__(self):
        self.targets: list[tuple[str, Plug]] = []
        self.default: str | None = None

    def to_enum(self) -> str:
        return ":".join(self.target_names())

    def default_index(self) -> int:
        if self.default is None:
            return 0

        return self.target_names().index(self.default)

    def target_names(self) -> list[str]:
        return [n for n, _ in self.targets]

    def attribute_kwargs(self):
        return {
            "name": "space",
            "at": "enum",
            "k": True,
            "dv": self.default_index(),
            "en": self.to_enum()
        }


class SpaceSwitch(Component):

    def __init__(self, name: naming.Name, sample: MatrixSampler):
        super().__init__(name)

        # --- io
        self.in_parent_mtx = self.register_input("parent_mtx", **MATRIX)
        self.in_target_mtxs = self.register_input("target_mtx", **MATRIX, multi=True)
        self.in_switch_int = self.register_input("switch_int", **INT8)
        self.out_mtx = self.register_output("end_orient", **MATRIX)

        # --- settings
        self.data: SpaceSwitchData = SpaceSwitchData()
        self.rotation: bool = False
        self.translation: bool = False
        self.scale: bool = False

        # ---- data
        self._sampler = sample

    def connect(self):
        for i, (_, plug) in enumerate(self.data.targets):
            self.in_target_mtxs[i].connect_deferred(plug)

        super().connect()

    def build(self):
        super().build()
        matrix = self._sampler.sample()

        choice = Node(self.name.replace(suffix="choice")).create("choice")
        choice.selector.connect(self.in_switch_int)

        for i, index in enumerate(self.data.target_names()):
            mtx_value = OpenMaya.MMatrix(self.in_target_mtxs[i].value)
            mmlt = Node(self.name.replace(index=index, suffix="mmlt")).create("multMatrix")
            mmlt.matrixIn[0].value = mtx_value.inverse()
            mmlt.matrixIn[1].connect(self.in_target_mtxs[i])
            choice.input[i].connect(mmlt.matrixSum)

        mtx_value = OpenMaya.MMatrix(self.in_parent_mtx.value)
        root_mmlt = Node(self.name.replace(index="root", suffix="mmlt")).create("multMatrix")
        root_mmlt.matrixIn[0].value = matrix
        root_mmlt.matrixIn[1].value = mtx_value.inverse()
        root_mmlt.matrixIn[2].connect(self.in_parent_mtx)

        parent_mmlt = Node(self.name.replace(suffix="mmlt")).create("multMatrix")
        parent_mmlt.matrixIn[0].value = matrix
        parent_mmlt.matrixIn[1].connect(choice.output)

        blend_mtx = Node(self.name.replace(suffix="blend")).create("blendMatrix")
        blend_mtx.inputMatrix.connect(root_mmlt.matrixSum)
        blend_mtx.target[0].targetMatrix.connect(parent_mmlt.matrixSum)
        blend_mtx.target[0].rotateWeight.value = self.rotation
        blend_mtx.target[0].translateWeight.value = self.translation
        blend_mtx.target[0].scaleWeight.value = self.scale

        self.out_mtx.connect(blend_mtx.outputMatrix)
