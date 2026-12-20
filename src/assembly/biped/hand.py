from typing import Sequence

from src.architecture import builder
from src.components.aim import Aim
# from src.assembly.basic.fk_chain import FkChain
from src.components.control import Control
from src.components.group import Group
from src.components.matricesMult import OffsetMatrixMult, MatrixMult
from src.components.offset_systems.tPoseOffset import IkStraightOffset, MatchOrientationOffset
from src.lib import constants
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import Sampler, MatrixPlugSampler
from src.rig.controls import shape
from src.lib.constants import MATRIX


class BipedHand(builder.Builder):

    def __init__(self, name: Name, sampler: Sequence[tuple[str, Sequence[Sampler]]]):
        super().__init__(name)

        self.color = shape.SIDE_COLOR[self.name.side]
        self.shape = shape.ShapeData(
            points=shape.translate(shape.rotate(shape.scale(shape.TRIANGLE, 0.75), (90, 90, 0)), (0, 2.5, 0)),
            color=self.color,
            degree=1
        )

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.add_module(self.group)

        self.in_ws_mtx = self.group.register_input("in_ws_mtx", **MATRIX)
        self.in_localize_mtx = self.group.register_input("in_localice_mtx", **MATRIX)
        self.out_inf_ws_mtx = self.group.register_input("out_inf_ws_mtx", **MATRIX, multi=True)
        self.out_inf_ls_mtx = self.group.register_input("out_inf_ls_mtx", **MATRIX, multi=True)
        self.out_anchor_ws_mtx = self.group.register_input("out_anchor_ws_mtx", **MATRIX, multi=True)
        self.out_anchor_ls_mtx = self.group.register_input("out_anchor_ls_mtx", **MATRIX, multi=True)

        for i, (key, s) in enumerate(sampler):
            control = Control(self.name(index=key))
            control.in_parent_mtx.connect_deferred(self.in_ws_mtx)
            control.parent_node = self.control_node
            control.sampler = s[-1]
            control.default_shape = self.shape
            control.remove_attribute(*constants.ATTR_R, *constants.ATTR_S)
            control.offset_system = MatchOrientationOffset(
                sampler=s[-1],
                orientation_sampler=s[0],
                control=control.control,
                zero=control.zero
            )
            self.add_module(control)

            offset_parent = OffsetMatrixMult(self.name(index=key, extra="offset"), s[0])
            offset_parent.in_mtx.connect_deferred(self.in_ws_mtx)
            self.add_module(offset_parent)

            aim = Aim(self.name(index=key, extra="aim"))
            aim.in_start_mtx.connect_deferred(offset_parent.out_mtx)
            aim.in_end_mtx.connect_deferred(control.out_world_mtx)
            aim.up_mtx.connect_deferred(offset_parent.out_mtx)
            aim.aim_axis = "x"
            aim.up_axis = "y"
            self.add_module(aim)

            local = MatrixMult(self.name(index=key, extra="local"))
            local.in_mtx[0].connect_deferred(aim.out_mtx)
            local.in_mtx[1].connect_deferred(self.in_localize_mtx)
            self.add_module(local)

            self.out_anchor_ws_mtx[i].connect_deferred(control.out_world_mtx)
            self.out_inf_ws_mtx[i].connect_deferred(aim.out_mtx)
            self.out_inf_ls_mtx[i].connect_deferred(local.out_mtx)

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, node: Node) -> None:
        self.group.parent = node
