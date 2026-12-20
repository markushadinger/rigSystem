from maya.api import OpenMaya

from src.components.component import Component
from src.lib import naming
from src.lib.nodes import Node, Plug
from src.lib.sampler import Sampler
from src.lib.constants import MATRIX, INT8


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

    def __init__(self, name: naming.Name, sample: Sampler):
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

        # ---- nodes
        self._choice = Node(self.name(suffix="choice"))
        self._root_mmlt = Node(self.name(index="outNorm", suffix="mmlt"))
        self._parent_mmlt = Node(self.name(suffix="mmlt"))
        self._blend = Node(self.name(suffix="blend"))

    def _target_mmlts(self) -> list[Node]:
        # targets are set after __init__, so the nodes are derived from the current data
        return [Node(self.name(index=f"target{n.title()}", suffix="mmlt")) for n in self.data.target_names()]

    def connect(self):
        for i, (_, plug) in enumerate(self.data.targets):
            self.in_target_mtxs[i].connect_deferred(plug)

        super().connect()

    def build(self):
        """
        Creates and connects the network once. Pose dependent offsets are set by update_offsets.
        """
        super().build()

        self._choice.create("choice")
        self._choice.selector.connect(self.in_switch_int)

        for i, mmlt in enumerate(self._target_mmlts()):
            mmlt.create("multMatrix")
            mmlt.matrixIn[1].connect(self.in_target_mtxs[i])
            self._choice.input[i].connect(mmlt.matrixSum)

        self._root_mmlt.create("multMatrix")
        self._root_mmlt.matrixIn[2].connect(self.in_parent_mtx)

        self._parent_mmlt.create("multMatrix")
        self._parent_mmlt.matrixIn[1].connect(self._choice.output)

        self._blend.create("blendMatrix")
        self._blend.inputMatrix.connect(self._root_mmlt.matrixSum)
        self._blend.target[0].targetMatrix.connect(self._parent_mmlt.matrixSum)
        self._blend.target[0].rotateWeight.value = self.rotation
        self._blend.target[0].translateWeight.value = self.translation
        self._blend.target[0].scaleWeight.value = self.scale

        self.out_mtx.connect(self._blend.outputMatrix)

        self.update_offsets()

    def tpose(self):
        self.update_offsets()

    def update_offsets(self):
        """
        Stores the current pose as the rest offset: the inverse of every target and of the parent,
        and the sampled matrix. Run after build and whenever the rest pose changes.
        """
        matrix = self._sampler.sample()

        for i, mmlt in enumerate(self._target_mmlts()):
            mmlt.matrixIn[0].value = OpenMaya.MMatrix(self.in_target_mtxs[i].value).inverse()

        self._root_mmlt.matrixIn[0].value = matrix
        self._root_mmlt.matrixIn[1].value = OpenMaya.MMatrix(self.in_parent_mtx.value).inverse()

        self._parent_mmlt.matrixIn[0].value = matrix
