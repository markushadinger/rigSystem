from typing import Sequence

from numpy.ma.core import zeros

from src.architecture import builder
from src.assembly.basic.fk_chain import FkChain
from src.components import control, ik
from src.components.control import Control, FkControls
from src.components.component import Component
from src.components.aim import Aim
from src.components.group import Group
from src.components.jointRenderer import JointRenderer
from src.components.mathFloat import OneMinus
from src.components.matricesMult import MatricesMult, OffsetMatrixMult
from src.components.matricesSwitch import MatricesSwitch
from src.components.matrixBlend import MatrixNormalBlend, MatrixBlend
from src.components.offset_systems.poleVectorOffsetSystem import PoleVectorOffsetSystem
from src.components.piston import Piston
from src.lib import constants
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import MatrixSampler
from src.rig.context import Context
from src.rig.controls import shape
from src.rig.module.deferred_plug import DeferredPlug, MATRIX, FLOAT


class BipedFinger(builder.Builder):
    INDICES = ["0", "1", "2", "3"]
    METACARPAL_INDEX = "meta"

    def __init__(self, name: Name, meta_sampler: MatrixSampler | None, sampler: Sequence[MatrixSampler]):
        super().__init__(name)

        self.color = shape.SIDE_COLOR[self.name.side]
        self.ik_shape = shape.ShapeData(
            points=shape.scale(shape.CUBE, 1),
            color=self.color,
            degree=1)

        self.switch_shape = shape.ShapeData(
            points=shape.translate(shape.scale(shape.DROPLET, [3, 3, -3]), [0, 0, 10]),
            color=self.color,
            degree=1)

        self.fk_shape = shape.ShapeData(
            points=shape.rotate(shape.scale(shape.CIRCLE, 2), [0, 0, 90]),
            color=self.color,
            degree=1)

        self.group = Group(self.name)
        self.control_node = self.group.add_sub_node("control")
        self.logic_node = self.group.add_sub_node("logic")
        self.add_module(self.group)

        self.in_global = self.group.register_input("in_global", **MATRIX)
        self.in_localize = self.group.register_input("in_localize", **MATRIX)
        self.in_parent = self.group.register_input("in_parent", **MATRIX)
        self.fk_ik_attr = self.group.register_input("in_fk_ik", **FLOAT)
        self.out_ls = self.group.register_output("out_ls_mtx", **MATRIX, multi=True)
        self.out_ws = self.group.register_output("out_ws_mtx", **MATRIX, multi=True)

        self.fk_vis_invert = OneMinus(self.name.replace(extra="fkVisInvert"))
        self.fk_vis_invert.in_flt.connect_deferred(self.fk_ik_attr)
        self.add_module(self.fk_vis_invert)

        self.parent_offset = OffsetMatrixMult(self.name.replace(extra="ikHandleOffset"), sampler[-1])
        self.parent_offset.in_mtx.connect_deferred(self.in_parent)
        self.add_module(self.parent_offset)

        self.fk = FkControls(self.name.replace(extra="fk"), self.INDICES, sampler)
        self.fk.parent_node = self.control_node
        self.fk.in_parent_mtx.connect_deferred(self.parent_offset.out_mtx)
        self.fk.in_visibility.connect_deferred(self.fk_vis_invert.out_flt)
        self.fk.default_shape = self.fk_shape
        self.add_module(self.fk)

        self.ik_ctrl = control.Control(self.name.replace(extra="ik"))
        self.ik_ctrl.sampler = sampler[-1]
        self.ik_ctrl.in_visibility.connect_deferred(self.fk_ik_attr)
        self.ik_ctrl.in_parent_mtx.connect_deferred(self.parent_offset.out_mtx)
        self.ik_ctrl.parent_node = self.control_node
        self.ik_ctrl.default_shape = self.ik_shape
        self.ik_ctrl.remove_attribute(*constants.ATTR_S)
        self.ik_tip_aut_follow = self.ik_ctrl.add_attribute("followTip", at="float", min=0, max=1, k=True, dv=1)
        self.add_module(self.ik_ctrl)

        self.ik_pole = control.Control(self.name.replace(extra="ik", index="pole"))
        self.ik_pole.in_parent_mtx.connect_deferred(self.ik_ctrl.out_world_mtx)
        self.ik_pole.in_visibility.set_deferred(0)
        self.ik_pole.parent_node = self.control_node
        self.ik_pole.default_shape = self.ik_shape
        self.ik_pole.offset_system = PoleVectorOffsetSystem(
            control=self.ik_pole.control,
            zero=self.ik_pole.zero,
            start=sampler[0],
            pole=sampler[1],
            end=sampler[2],
            distance=10.0,
        )
        self.add_module(self.ik_pole)

        ik_full_stretch = ik.Stretch(self.name.replace(extra="ikFullStretch"), sampler)
        ik_full_stretch.enable_soft_ik = False
        ik_full_stretch.in_start_mtx.connect_deferred(self.in_parent)
        ik_full_stretch.in_inv_scale_mtx.connect_deferred(self.in_localize)
        ik_full_stretch.in_end_mtx.connect_deferred(self.ik_ctrl.out_world_mtx)
        ik_full_stretch.in_soft_radius.set_deferred(0.01)
        self.ik_stretch = self.add_module(ik_full_stretch)

        ik_full = ik.IK(self.name.replace(extra="ikFull"), sampler)
        ik_full.in_pole_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        ik_full.in_driver_mtx.connect_deferred(self.ik_ctrl.out_world_mtx)
        ik_full.in_parent_mtx.connect_deferred(self.parent_offset.out_mtx)
        ik_full.in_stretch_flt.connect_deferred(ik_full_stretch.out_length_flts)
        ik_full.parent_node = self.logic_node
        self.ik_full = self.add_module(ik_full)

        tip_ik_mtx_blend = MatrixBlend(self.name.replace(extra="ikTipBlend"))
        tip_ik_mtx_blend.in_a.connect_deferred(self.ik_full.out_mtx[3])
        tip_ik_mtx_blend.in_b.connect_deferred(self.ik_ctrl.out_world_mtx)
        tip_ik_mtx_blend.in_blend_rotate.connect_deferred(self.ik_tip_aut_follow)
        self.add_module(tip_ik_mtx_blend)

        ik_tip_stretch = ik.Stretch(self.name.replace(extra="ikTipStretch"), sampler[:-1])
        ik_tip_stretch.enable_soft_ik = False
        ik_tip_stretch.in_start_mtx.connect_deferred(self.parent_offset.out_mtx)
        ik_tip_stretch.in_inv_scale_mtx.connect_deferred(self.in_localize)
        ik_tip_stretch.in_end_mtx.connect_deferred(tip_ik_mtx_blend.out)
        ik_tip_stretch.in_soft_radius.set_deferred(0.01)
        self.ik_stretch = self.add_module(ik_tip_stretch)

        ik_tip = ik.IK(self.name.replace(extra="ikTip"), sampler[:-1])
        ik_tip.in_stretch_flt.connect_deferred(ik_tip_stretch.out_length_flts)
        ik_tip.in_pole_mtx.connect_deferred(self.ik_pole.out_world_mtx)
        ik_tip.in_driver_mtx.connect_deferred(tip_ik_mtx_blend.out)
        ik_tip.in_parent_mtx.connect_deferred(self.in_parent)
        ik_tip.parent_node = self.logic_node
        ik_tip.pole_index = self.INDICES[1]
        self.ik_tip = self.add_module(ik_tip)

        aim = Aim(self.name.replace(extra="ikTipAim"))
        aim.in_mtx.connect_deferred(self.ik_tip.out_mtx[2])
        aim.target_mtx.connect_deferred(self.ik_ctrl.out_world_mtx)
        aim.up_mtx.connect_deferred(self.ik_ctrl.out_world_mtx)
        self.aim = self.add_module(aim)

        # if self.has_metacarpal:
        #     self.metacarpal_ctrl = control.Control(self.name.replace(extra="meta"))
        #     self.metacarpal_ctrl.in_parent_mtx.connect(self.in_parent)
        #     self.metacarpal_ctrl.index = self.INDICES[0]
        #     self.metacarpal_ctrl.external_structure = self.structure.structure
        #     self.metacarpal_ctrl.default_shape = shape.ShapeData(
        #         points=shape.translate(shape.rotate(shape.scale(shape.TRIANGLE, 0.75), (-90, 90, 0)), (0, -2.5, 0)),
        #         color=self.color,
        #         degree=1
        #     )
        #     self.metacarpal_ctrl.remove_attr(*constants.ATTR_R, *constants.ATTR_S)
        #     self.add_module(self.metacarpal_ctrl)
        #
        #     self.meta_carpal = Piston(self.name.replace(extra="metaTwist"))
        #     self.meta_carpal.indices = self.METACARPAL_INDEX, self.INDICES[0]
        #     self.meta_carpal.sample_count = 2
        #     self.meta_carpal.external_structure = self.structure.structure
        #     # self.meta_carpal.in_start_mtx.connect(self.in_parent)
        #     # self.meta_carpal.in_end_mtx.connect(self.metacarpal_ctrl.out_normalized_mtx)
        #     self.add_module(self.meta_carpal)
        #
        #     metacarpal_blend = MatrixNormalBlend(self.name.replace(extra="metaBlend"))
        #     metacarpal_blend.external_structure = self.structure.structure
        #     metacarpal_blend.index = self.INDICES[0]
        #     metacarpal_blend.in_mtx.connect(self.in_parent)
        #     # metacarpal_blend.in_blend.connect(self.meta_carpal.out_norm_mtxs, src_index=1)
        #     metacarpal_blend.in_blend_translate.default_value = 1
        #     self.add_module(metacarpal_blend)
        #
        #     self.fk.in_mtx.connect(metacarpal_blend.out_mtx)
        #     self.ik_full.in_parent_mtx.connect(metacarpal_blend.out_mtx)
        #     self.ik_tip.in_parent_mtx.connect(metacarpal_blend.out_mtx)
        #     ik_full_stretch.in_start_mtx.connect(metacarpal_blend.out_mtx)
        #     ik_tip_stretch.in_start_mtx.connect(metacarpal_blend.out_mtx)

        blend = MatricesSwitch(self.name.replace(extra="blend"))
        blend.in_a_mtxs.connect_deferred(self.fk.out_world_mtx)
        blend.in_b_mtxs[0].connect_deferred(self.ik_tip.out_mtx[0])
        blend.in_b_mtxs[1].connect_deferred(self.ik_tip.out_mtx[1])
        blend.in_b_mtxs[2].connect_deferred(self.aim.out_mtx)
        blend.in_switch_bool.connect_deferred(self.fk_ik_attr)
        self.blend = self.add_module(blend)

        localize_joints = MatricesMult(self.name.replace(extra="local"))
        localize_joints.in_a_mtx.connect_deferred(self.blend.out_mtxs)
        localize_joints.in_b_mtx.connect_deferred(self.in_localize)
        self.localize_joints = self.add_module(localize_joints)

        for i in range(len(sampler) - 1):
            self.out_ls[i].connect_deferred(self.localize_joints.out_mtx[i])
            self.out_ws[i].connect_deferred(self.blend.out_mtxs[i])

    @property
    def parent_node(self) -> Node | None:
        return self.group.parent

    @parent_node.setter
    def parent_node(self, node: Node) -> None:
        self.group.parent = node
