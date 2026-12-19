from typing import Sequence

from maya import cmds
from maya.api import OpenMaya

from src.components.component import Component
from src.lib import  tree
from src.lib import joint
from src.lib import naming
from src.lib.nodes import Node
from src.lib.sampler import Sampler
from src.rig.controls import control
from src.lib.constants import MATRIX, FLOAT


class FootRoll(Component):

    def __init__(
            self,
            name: naming.Name,
            foot_sampler: Sequence[Sampler],
            bank_in_sampler: Sampler,
            bank_out_sampler: Sampler,
            ball_twist_sampler: Sampler,
            heel_sampler: Sampler,
            tip_sampler: Sampler,
    ):
        super().__init__(name)

        # --- io
        self.in_parent_mtx = self.register_input("parent_mtx", **MATRIX)
        self.in_local_toe_mtx = self.register_input("local_toe_mtx", **MATRIX)
        self.in_local_ball_mtx = self.register_input("local_toe_mtx", **MATRIX)
        self.in_roll_flt = self.register_input("local_toe_flt", **FLOAT)
        self.in_bank_flt = self.register_input("local_toe_flt", **FLOAT)
        self.in_ball_roll_compensate = self.register_input("in_ball_roll_compensate", **FLOAT)
        self.in_tip_start_rise = self.register_input("tip_start_rise", **FLOAT)
        self.in_tip_end_rise = self.register_input("tip_end_rise", **FLOAT)
        self.in_heel_twist = self.register_input("heel_twist", **FLOAT)
        self.in_ball_twist = self.register_input("ball_twist", **FLOAT)
        self.in_toe_twist = self.register_input("toe_twist", **FLOAT)

        self.out_mtxs = self.register_output("out_mtx", **MATRIX, multi=True)
        self.out_normalized_mtxs = self.register_output("out_normalized_mtx", **MATRIX, multi=True)

        # --- settings
        self.parent_node: Node | None = None
        self.foot_sampler = foot_sampler
        self.bank_in_sampler = bank_in_sampler
        self.bank_out_sampler = bank_out_sampler
        self.heel_sampler = heel_sampler
        self.tip_sampler = tip_sampler
        self.ball_twist_sampler = ball_twist_sampler

    def build(self):
        ankle_mtx = self.foot_sampler[0].sample()
        ball_mtx = self.foot_sampler[1].sample()
        toe_mtx = self.foot_sampler[2].sample()
        bank_in_mtx = self.bank_in_sampler.sample()
        bank_ball_mtx = self.ball_twist_sampler.sample()
        bank_out_mtx = self.bank_out_sampler.sample()
        heel_mtx = self.heel_sampler.sample()
        tip_mtx = self.tip_sampler.sample()

        roll_chain = joint.create_chain(
            [bank_in_mtx, bank_out_mtx, heel_mtx, bank_ball_mtx, tip_mtx, toe_mtx, ball_mtx, ankle_mtx],
            self.name, False
        )

        if self.parent_node:
            tree.parent(roll_chain[0], self.parent_node)

        roll_chain[0].offsetParentMatrix.connect(self.in_parent_mtx)

        condition = Node(self.name(index="bank", suffix="cond")).create("condition")
        condition.firstTerm.connect(self.in_bank_flt)
        condition.operation.value = 2  # >
        condition.colorIfTrue.value = [0, 0, 0]
        condition.colorIfFalse.value = [0, 0, 0]
        condition.colorIfTrueR.connect(self.in_bank_flt)
        condition.colorIfFalseG.connect(self.in_bank_flt)

        roll_chain[0].rz.connect(condition.outColorR)
        roll_chain[1].rz.connect(condition.outColorG)

        condition = Node(self.name(suffix="cond")).create("condition")
        condition.firstTerm.connect(self.in_roll_flt)
        condition.operation.value = 2  # >
        condition.colorIfTrue.value = [0, 0, 0]
        condition.colorIfFalse.value = [0, 0, 0]
        condition.colorIfTrueR.connect(self.in_roll_flt)
        condition.colorIfFalseG.connect(self.in_roll_flt)
        back_roll_plug = condition.outColorG
        fwd_roll_plug = condition.outColorR

        roll_chain[2].rx.connect(back_roll_plug)
        roll_chain[2].ry.connect(self.in_heel_twist)

        clamp = Node(self.name(index="roll", suffix="clamp")).create("clampRange")
        clamp.input.connect(fwd_roll_plug)
        clamp.maximum.connect(self.in_ball_roll_compensate)
        roll_chain[3].rx.connect(clamp.output)
        roll_chain[3].ry.connect(self.in_ball_twist)

        normalized_roll = Node(self.name(suffix="minus")).create("subtract")
        normalized_roll.input1.connect(fwd_roll_plug)
        normalized_roll.input2.connect(clamp.output)

        factor = Node(self.name(suffix="div")).create("divide")
        factor.input1.connect(self.in_tip_start_rise)
        factor.input2.connect(self.in_tip_end_rise)

        remap = Node(self.name(suffix="remap")).create("remapValue")
        remap.inputValue.connect(normalized_roll.output)
        remap.inputMax.connect(self.in_tip_end_rise)
        remap.outputMax.connect(self.in_tip_start_rise)
        remap.value[0].value_Position.value = 0
        remap.value[0].value_FloatValue.value = 0
        remap.value[1].value_Position.connect(factor.output)
        remap.value[1].value_FloatValue.value = 1
        remap.value[2].value_Position.value = 1
        remap.value[2].value_FloatValue.value = 0

        roll_chain[6].rz.connect(remap.outValue)

        tip_roll = Node(self.name(suffix="minus")).create("subtract")
        tip_roll.input1.connect(normalized_roll.output)
        tip_roll.input2.connect(remap.outValue)

        roll_chain[4].rx.connect(tip_roll.output)
        roll_chain[4].ry.connect(self.in_toe_twist)

        self.out_mtxs[0].connect(roll_chain[7].worldMatrix[0])
        self.out_mtxs[1].connect(roll_chain[6].worldMatrix[0])
        self.out_mtxs[2].connect(roll_chain[5].worldMatrix[0])

        self.out_normalized_mtxs[0].connect(control.get_normalized_matrix_output(roll_chain[7]))
        self.out_normalized_mtxs[1].connect(control.get_normalized_matrix_output(roll_chain[6]))
        self.out_normalized_mtxs[2].connect(control.get_normalized_matrix_output(roll_chain[5]))
