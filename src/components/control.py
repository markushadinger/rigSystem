import dataclasses
from collections.abc import Sequence

from src.components._comp_base import Component
from src.components.offset_systems import OffsetSystem
from src.lib import constants
from src.lib import tags
from src.lib import transform
from src.lib import tree
from src.lib.naming import Name
from src.lib.nodes import Node, Plug
from src.lib.sampler import MatrixSampler
from src.rig.controls import control
from src.rig.controls import shape
from src.rig.module.deferred_plug import MATRIX, BOOL
from src.rig.stack import Stack, ZERO


class Control(Component):

    def __init__(self, name: Name):
        super().__init__(name)

        # ---- io
        self.in_parent_mtx = self.register_input("in_parent_mtx", **MATRIX)
        self.in_visibility = self.register_input("in_visibility", **BOOL)
        self.out_local_mtx = self.register_output("out_local_mtx", **MATRIX)
        self.out_struct_mtx = self.register_output("out_struct_mtx", **MATRIX)
        self.out_world_mtx = self.register_output("out_world_mtx", **MATRIX)

        # ---- settings
        self.parent_node: Node | None = None
        self.attributes = constants.ATTR_TRF
        self.match: MatrixSampler = MatrixSampler()
        self.default_shape: shape.ShapeData | None = None
        self.stack: Stack | None = None
        self._offset_system: OffsetSystem | None = None
        self.orient_to_world: bool = False

        # ------- data
        self._disabled_attributes: set[str] = set()
        self._control: Node = Node(self.name.replace(suffix=control.SUFFIX))
        self._zero: Node = Node(self.name.replace(suffix=ZERO))

    @property
    def control(self) -> Node:
        return self._control

    @property
    def zero(self) -> Node:
        return self._zero

    # def add_attr(self, name: str, **kwargs) -> DeferredPlug:
    #     plug = DeferredPlug(name, "output", kwargs)
    #     self._control_deferred_plugs.append(plug)
    #     return plug

    def add_seperator(self, label: str):
        ctrl_count = len(self._control_deferred_plugs)
        self._control_deferred_plugs.append(dict(
            name=f"sep_{ctrl_count}",
            nn=" ",
            at="enum",
            en=label,
            k=True,
        ))

    def remove_attribute(self, *attr: str):
        for a in attr:
            self._disabled_attributes.add(a)

    def set_offset_system(self, system: OffsetSystem):
        self._offset_system = system

    def build(self):

        build_control(self._control, self._zero, str(self.name))

        if self.parent_node:
            tree.parent(self._zero, self.parent_node)

        self._zero.offsetParentMatrix.connect(self.in_parent_mtx)
        transform.set_matrix(self._zero, self.match.sample())

        if self.orient_to_world:
            transform.reset_rotation(self.control)

        if self._offset_system:
            self._offset_system.build(self.control)

        add_shape(self.control, self.default_shape)
        connect_visibility_plug(self.control, self.in_visibility)

        # self._build_custom_attributes()
        self._remove_attributes()

        struct_mmlt = Node(self.name.replace(suffix="mmlt")).create("multMatrix")
        struct_mmlt.matrixIn[0].connect(self.control.worldMatrix[0])
        struct_mmlt.matrixIn[1].connect(self.zero.worldInverseMatrix[0])

        self.out_local_mtx.connect(self.control.matrix)
        self.out_struct_mtx.connect(struct_mmlt.matrixSum)
        self.out_world_mtx.connect(self.control.worldMatrix[0])

    def _remove_attributes(self):
        """
        removes an attribute from the control,
        by locking, hiding and making it unkeyable
        :return:
        """
        for attr in self._disabled_attributes:
            plug = Plug(self.control, attr)
            plug.lock = True
            plug.k = False
            plug.cb = False


class FkControls(Component):

    def __init__(self, name: Name, indices: Sequence[str], sampler: Sequence[MatrixSampler]):
        super().__init__(name)

        # -------- io
        self.in_parent_mtx = self.register_input("in_parent_mtx", **MATRIX)
        self.in_visibility = self.register_input("in_visibility", **BOOL)
        self.out_local_mtx = self.register_output("out_local_mtxs", **MATRIX, multi=True)
        self.out_struct_mtx = self.register_output("out_struct_mtxs", **MATRIX, multi=True)
        self.out_world_mtx = self.register_output("out_world_mtxs", **MATRIX, multi=True)

        # ---------- settings

        self.parent_node: Node | None = None
        self.tip_has_shape = True
        self.default_shape: shape.ShapeData | None = None

        # -------- data
        self.sampler: Sequence[MatrixSampler] = sampler
        self.indices = indices
        self._controls: list[Node] = [Node(self.name.replace(index=i, suffix=control.SUFFIX)) for i in indices]
        self._zeros: list[Node] = [Node(self.name.replace(index=i, suffix=ZERO)) for i in indices]

    def get_control_by_index(self, index: int) -> Node:
        return self._controls[index]

    def get_zero_by_index(self, index: int) -> Node:
        return self._zeros[index]

    def build(self):
        mtx_plug = self.in_parent_mtx

        for i, (ctrl, zero, match) in enumerate(zip(self._controls, self._zeros, self.sampler, strict=True)):
            build_control(ctrl, zero, str(self.name))

            if self.tip_has_shape or i < len(self._controls) - 1:
                add_shape(ctrl, self.default_shape)
                connect_visibility_plug(ctrl, self.in_visibility)

            if self.parent_node:
                tree.parent(zero, self.parent_node)

            zero.offsetParentMatrix.connect(mtx_plug)
            mtx_plug = ctrl.worldMatrix[0]

            transform.set_matrix(zero, match.sample())

            self.out_local_mtx[i].connect(ctrl.matrix)
            self.out_world_mtx[i].connect(ctrl.worldMatrix[0])


def build_control(ctrl: Node, zero: Node, component_name: str):
    ctrl.create("transform")
    zero.create("transform")

    tree.parent(ctrl, zero)
    tags.add_tag(ctrl, control.CONTROL_TAG)
    tags.add_component_tag(ctrl, component_name)


def add_shape(ctrl: Node, default_shape: shape.ShapeData):
    """
    Adds a shape to the control
    :return:
    """
    default_data = dataclasses.asdict(default_shape)
    control.add_shape_from_dict(ctrl, default_data)


def connect_visibility_plug(ctrl: Node, plug: Plug):
    shp = tree.get_shape(ctrl)

    if not shp:
        return

    shp.visibility.connect(plug)
