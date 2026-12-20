from multiprocessing.pool import worker

from maya.api import OpenMaya

from src.architecture.builder import Builder
from src.architecture.builder_monitor import Monitor
from src.assembly.biped.arm import BipedArm
from src.assembly.biped.finger import BipedFinger
from src.assembly.biped.hand import BipedHand
from src.assembly.biped.leg import BipedLeg
from src.assembly.biped.neck import BipedNeck
from src.assembly.biped.spine import BipedSpine
from src.components.control import Control
# from src.components.fileImport import GuideFileImport
from src.components.fileImport import ModelFileImport, MayaFileImport
from src.components.group import Group
from src.components.matricesConstraint import MatricesConstraint
from src.components.matricesMult import MatricesMult
from src.components.matrixInverse import MatrixInverse
from src.components.prepScene import PrepSceneComponent
from src.components.skinClusterImport import SkinClusterImport
from src.components.spaceSwitch import SpaceSwitchData
from src.lib import constants
from src.lib.naming import Name
from src.lib.nodes import Node
from src.lib.sampler import TransformSampler, MatrixSampler
from src.rig.context import Context
from src.rig.controls import shape

STAGES_BUILD_FULL = [
    "prepare",
    "load_files",
    "connect",
    "build",
    "cleanup",
    "import_deformer",
    "tpose"
]

SKELETON_MAPPING: dict[str, list[str]] = {
    # arm
    "arm_l": ["arm_l_shoulder_skn", "arm_l_elbow_skn", "arm_l_wrist_skn"],
    "arm_r": ["arm_r_shoulder_skn", "arm_r_elbow_skn", "arm_r_wrist_skn"],
    "arm_l_upper": [f"arm_l_upper{i}_skn" for i in range(5)],
    "arm_l_lower": [f"arm_l_lower{i}_skn" for i in range(5)],
    "arm_r_upper": [f"arm_r_upper{i}_skn" for i in range(5)],
    "arm_r_lower": [f"arm_r_lower{i}_skn" for i in range(5)],
    "thumb_l": [f'thumb_l_{i}_skn' for i in range(4)],
    "index_l": ['index_l_meta_skn', *[f'index_l_{i}_skn' for i in range(4)]],
    "middle_l": ['middle_l_meta_skn', *[f'middle_l_{i}_skn' for i in range(4)]],
    "ring_l": ['ring_l_meta_skn', *[f'ring_l_{i}_skn' for i in range(4)]],
    "pinky_l": ['pinky_l_meta_skn', *[f'pinky_l_{i}_skn' for i in range(4)]],
    "thumb_r": [f'thumb_r_{i}_skn' for i in range(4)],
    "index_r": ['index_r_meta_skn', *[f'index_r_{i}_skn' for i in range(4)]],
    "middle_r": ['middle_r_meta_skn', *[f'middle_r_{i}_skn' for i in range(4)]],
    "ring_r": ['ring_r_meta_skn', *[f'ring_r_{i}_skn' for i in range(4)]],
    "pinky_r": ['pinky_r_meta_skn', *[f'pinky_r_{i}_skn' for i in range(4)]],

    # leg
    "leg_l": [f"leg_l_{i}_skn" for i in ["leg", "knee", "ankle", "ball", "toe"]],
    "leg_l_bank_in": ["leg_l_bankIn_guide"],
    "leg_l_bank_out": ["leg_l_bankOut_guide"],
    "leg_l_tip": ["leg_l_tip_guide"],
    "leg_l_heel": ["leg_l_heel_guide"],
    "leg_l_ball_twist": ["leg_l_ballBank_guide"],
    "leg_r": [f"leg_r_{i}_skn" for i in ["leg", "knee", "ankle", "ball", "toe"]],
    "leg_r_bank_in": ["leg_r_bankIn_guide"],
    "leg_r_bank_out": ["leg_r_bankOut_guide"],
    "leg_r_tip": ["leg_r_tip_guide"],
    "leg_r_heel": ["leg_r_heel_guide"],
    "leg_r_ball_twist": ["leg_r_ballBank_guide"],
    "leg_l_upper": [f"leg_l_upper{i}_skn" for i in range(5)],
    "leg_l_lower": [f"leg_l_lower{i}_skn" for i in range(5)],
    "leg_r_upper": [f"leg_r_upper{i}_skn" for i in range(5)],
    "leg_r_lower": [f"leg_r_lower{i}_skn" for i in range(5)],

}

finger_indices = ["thumb", "index", "middle", "ring", "pinky"]
finger_metacarpal_indices = finger_indices[1:]

SPINE_T_POSE_MTX = OpenMaya.MMatrix()
NECK_T_POSE_MTX = OpenMaya.MMatrix()
ARM_L_TPOSE_MTX = OpenMaya.MMatrix([
    1, 0, 0, 0,
    0, 0, -1, 0,
    0, 1, 0, 0,
    0, 0, 0, 1
])

ARM_R_TPOSE_MTX = ARM_L_TPOSE_MTX * constants.MIRROR_MATRIX

LEG_L_TPOSE_MTX = OpenMaya.MMatrix([
    0, -1, 0, 0,
    0, 0, 1, 0,
    -1, 0, 0, 0,
    0, 0, 0, 1
])

LEG_R_TPOSE_MTX = LEG_L_TPOSE_MTX * constants.MIRROR_MATRIX


class Rig(Builder):

    def __init__(self):
        super().__init__(
            name="CharAndre",
            context=Context("andre", r"P:\AndreJukeBox\assets", "character"))

        self.modules.append(PrepSceneComponent(Name("prepScene")))

        rig_component = Group(Name("rig"))
        self.model_node = rig_component.add_sub_node("model")
        self.skeleton_node = rig_component.add_sub_node("skeleton")
        self.puppet_node = rig_component.add_sub_node("puppet")
        self.add_module(rig_component)

        import_skeleton = MayaFileImport(Name("importSkeleton"), self.context.skeleton_path())
        import_skeleton.version = -1
        import_skeleton.parent_node = self.skeleton_node
        self.modules.append(import_skeleton)

        model_path = self.context.asset_path() / "model" / "andre_model.ma"
        import_model = ModelFileImport(Name("importModel"), model_path)
        import_model.version = -1
        import_model.parent_node = self.model_node
        self.modules.append(import_model)

        skin_cluster_import = SkinClusterImport(Name("skinClusterImport"))
        skin_cluster_import.meshes = import_model.meshes
        skin_cluster_import.path = self.context.get_deformer_path()
        self.add_module(skin_cluster_import)

        # ---------- rig

        placer = Control(Name("placer"))
        placer.default_shape = shape.ShapeData(
            points=shape.scale(shape.CIRCLE, 45),
            color=shape.COLOR_YELLOW,
            degree=1)
        placer.parent_node = self.puppet_node
        self.modules.append(placer)

        import_model.in_parent_mtx.connect_deferred(placer.out_world_mtx)

        placer_inverse = MatrixInverse(placer.name(extra="inverse"))
        placer_inverse.in_mtx.connect_deferred(placer.out_world_mtx)
        self.add_module(placer_inverse)

        root = Control(Name("root", side="c"))
        root.sampler = TransformSampler(Node("root_c_skn"))
        root.in_parent_mtx.connect_deferred(placer.out_world_mtx)
        root.orient_to_world = True
        root.parent_node = self.puppet_node
        root.default_shape = shape.ShapeData(
            points=shape.scale(shape.CIRCLE, 25),
            color=shape.COLOR_YELLOW,
            degree=1)
        self.modules.append(root)

        # ---- spine
        spine_name = Name("spine", side="c")
        spine_nodes = [Node(spine_name(index=i, suffix="skn")) for i in ["0", "1", "2", "end"]]
        hip_nodes = [Node(spine_name(index=i, suffix="skn")) for i in ["hip0", "hip1"]]
        spine = BipedSpine(
            name=Name("spine", side="c"),
            spine_indices=["0", "1", "2", "end"],
            hip_indices=["0", "1"],
            spine_sampler=[TransformSampler(n) for n in spine_nodes],
            hip_sampler=[TransformSampler(n) for n in hip_nodes],
            spine_t_pose_sampler=MatrixSampler(SPINE_T_POSE_MTX)
        )
        spine.parent_node = self.puppet_node
        spine.in_localize.connect_deferred(placer_inverse.out_mtx)
        spine.in_parent.connect_deferred(root.out_world_mtx)
        self.add_module(spine)

        spine_constrain = MatricesConstraint(Name("spine", side="c", extra="const"))
        spine_constrain.input.connect_deferred(spine.out_local_mtxs)
        spine_constrain.nodes = [*hip_nodes, *spine_nodes]
        self.add_module(spine_constrain)

        # ---- neck

        neck_space_switch_data = SpaceSwitchData()
        neck_space_switch_data.targets.append(("spine", spine.out_control_end_mtx))
        neck_space_switch_data.targets.append(("root", root.out_world_mtx))
        neck_space_switch_data.targets.append(("placer", placer.out_world_mtx))
        neck_space_switch_data.default = "root"

        skn_nodes = [Node(f"neck_c_{n}_skn") for n in ["0", "end"]]
        skn_twist_nodes = [Node(f"neck_c_twist{n}_skn") for n in range(4)]
        neck = BipedNeck(
            name=Name("neck", side="c"),
            sampler=[TransformSampler(n) for n in skn_nodes],
            twist_sampler=[TransformSampler(n) for n in skn_twist_nodes],
            space_switch_data=neck_space_switch_data,
            tpose_sampler=MatrixSampler(NECK_T_POSE_MTX)
        )
        neck.parent_node = self.puppet_node
        neck.in_parent.connect_deferred(spine.out_control_end_mtx)
        neck.in_localize.connect_deferred(placer_inverse.out_mtx)
        self.add_module(neck)

        neck_twist_constrain = MatricesConstraint(Name("neck", side="c", extra="constTwist"))
        neck_twist_constrain.input.connect_deferred(neck.out_twist_mtxs)
        neck_twist_constrain.nodes = skn_twist_nodes
        self.add_module(neck_twist_constrain)

        neck_constrain = MatricesConstraint(Name("neck", side="c", extra="const"))
        neck_constrain.input[0].connect_deferred(neck.out_twist_mtxs[0])
        neck_constrain.input[1].connect_deferred(neck.out_head_mtx)
        neck_constrain.nodes = skn_nodes
        self.add_module(neck_constrain)

        for side in "lr":
            clavicle_node = Node(f"clavicle_{side}_0_skn")
            clavicle = Control(Name("clavicle", side=side))
            clavicle.sampler = TransformSampler(clavicle_node)
            clavicle.parent_node = self.puppet_node
            clavicle.in_parent_mtx.connect_deferred(spine.out_control_end_mtx)
            clavicle.default_shape = shape.ShapeData(
                points=shape.translate(shape.rotate(shape.scale(shape.QUATER_SPHERE, 12), [90, 90, 0]), [5, 0, 0]),
                color=shape.SIDE_COLOR[side],
                degree=1)
            self.modules.append(clavicle)

            clavicle_local = MatricesMult(clavicle.name(extra="local"), a_is_multi=False)
            clavicle_local.in_a_mtx.connect_deferred(clavicle.out_world_mtx)
            clavicle_local.in_b_mtx.connect_deferred(placer_inverse.out_mtx)
            self.add_module(clavicle_local)

            clavicle_constrain = MatricesConstraint(Name("clavicle", side=side, extra="const"))
            clavicle_constrain.input[0].connect_deferred(clavicle_local.out_mtx)
            clavicle_constrain.nodes = [clavicle_node]
            self.add_module(clavicle_constrain)

            # arm

            arm_nodes = [Node(n) for n in SKELETON_MAPPING[f"arm_{side}"]]
            arm_upper_nodes = [Node(n) for n in SKELETON_MAPPING[f"arm_{side}_upper"]]
            arm_lower_nodes = [Node(n) for n in SKELETON_MAPPING[f"arm_{side}_lower"]]

            arm_fk_spsw_data = SpaceSwitchData()
            arm_fk_spsw_data.targets.append(("clavicle", clavicle.out_world_mtx))
            arm_fk_spsw_data.targets.append(("spine", spine.out_control_end_mtx))
            arm_fk_spsw_data.targets.append(("root", root.out_world_mtx))
            arm_fk_spsw_data.targets.append(("placer", placer.out_world_mtx))
            arm_fk_spsw_data.default = "root"

            arm = BipedArm(
                name=Name("arm", side=side),
                sampler=[TransformSampler(n) for n in arm_nodes],
                upper_sampler=[TransformSampler(n) for n in arm_upper_nodes],
                lower_sampler=[TransformSampler(n) for n in arm_lower_nodes],
                fk_space_switch_data=arm_fk_spsw_data,
                ik_space_switch_data=arm_fk_spsw_data,
                t_pose_sampler=MatrixSampler(ARM_L_TPOSE_MTX if side == "l" else ARM_R_TPOSE_MTX)
            )
            arm.parent_node = self.puppet_node
            arm.in_parent.connect_deferred(clavicle.out_world_mtx)
            arm.in_localize.connect_deferred(placer_inverse.out_mtx)
            arm.pole_offset.distance = 50
            self.modules.append(arm)

            arm_constraint = MatricesConstraint(Name("arm", side=side, extra="const"))
            arm_constraint.input.connect_deferred(arm.out_mtxs)
            arm_constraint.nodes = arm_nodes
            self.add_module(arm_constraint)

            arm_upper_constraint = MatricesConstraint(Name("armUpper", side=side, extra="const"))
            arm_upper_constraint.input.connect_deferred(arm.out_upper_mtxs)
            arm_upper_constraint.nodes = arm_upper_nodes
            self.add_module(arm_upper_constraint)

            arm_lower_constraint = MatricesConstraint(Name("armLower", side=side, extra="const"))
            arm_lower_constraint.input.connect_deferred(arm.out_lower_mtxs)
            arm_lower_constraint.nodes = arm_lower_nodes
            self.add_module(arm_lower_constraint)

            arm.switch.add_seperator("Finger")

            # prep finger data
            finger_nodes = {f: [Node(n) for n in SKELETON_MAPPING[f"{f}_{side}"]] for f in finger_indices}
            finger_sampler = {f: [TransformSampler(n) for n in ns] for f, ns in finger_nodes.items()}
            metacarpal_sampler = [(f, finger_sampler[f][:2]) for f in finger_metacarpal_indices]

            hand = BipedHand(Name("hand", side=side), sampler=metacarpal_sampler)
            hand.in_ws_mtx.connect_deferred(arm.out_ws_mtxs[2])
            hand.in_localize_mtx.connect_deferred(placer_inverse.out_mtx)
            hand.parent_node = self.puppet_node
            self.add_module(hand)

            finger_constraint = MatricesConstraint(Name("hand", side=side, extra="const"))
            finger_constraint.input.connect_deferred(hand.out_inf_ls_mtx)
            finger_constraint.nodes = [finger_nodes[f][0] for f in finger_metacarpal_indices]
            self.add_module(finger_constraint)

            parent_plugs = [arm.out_ws_mtxs[2], *[hand.out_anchor_ws_mtx[i] for i, _ in enumerate(metacarpal_sampler)]]

            for i, finger in enumerate(finger_indices):
                finger_fk_ik = arm.switch.add_attribute(f"{finger}_fkIk", at="short", min=0, max=1, k=True)

                finger_mod = BipedFinger(
                    Name(finger, side=side),
                    finger_sampler[finger][-4:],
                    t_pose_sample=TransformSampler(Node(SKELETON_MAPPING[f"arm_{side}"][-1]))
                )
                finger_mod.parent_node = self.puppet_node
                finger_mod.in_parent.connect_deferred(parent_plugs[i])
                finger_mod.in_localize.connect_deferred(placer_inverse.out_mtx)
                finger_mod.fk_ik_attr.connect_deferred(finger_fk_ik)
                self.add_module(finger_mod)

                finger_constraint = MatricesConstraint(Name(finger, side=side, extra="const"))
                finger_constraint.input.connect_deferred(finger_mod.out_ls)
                finger_constraint.nodes = finger_nodes[finger][-4:-1]
                self.add_module(finger_constraint)

        for side in "lr":
            leg_nodes = [Node(n) for n in SKELETON_MAPPING[f"leg_{side}"]]
            upper_leg_nodes = [Node(n) for n in SKELETON_MAPPING[f"leg_{side}_upper"]]
            lower_leg_nodes = [Node(n) for n in SKELETON_MAPPING[f"leg_{side}_lower"]]
            leg_sampler = [TransformSampler(n) for n in leg_nodes]
            upper_leg_sampler = [TransformSampler(n) for n in upper_leg_nodes]
            lower_leg_sampler = [TransformSampler(n) for n in lower_leg_nodes]

            leg_fk_spsw_data = SpaceSwitchData()
            leg_fk_spsw_data.targets.append(("spine", spine.out_control_start_mtx))
            leg_fk_spsw_data.targets.append(("root", root.out_world_mtx))
            leg_fk_spsw_data.targets.append(("placer", placer.out_world_mtx))
            leg_fk_spsw_data.default = "root"

            leg_ik_spsw_data = SpaceSwitchData()
            leg_ik_spsw_data.targets.append(("spine", spine.out_control_start_mtx))
            leg_ik_spsw_data.targets.append(("root", root.out_world_mtx))
            leg_ik_spsw_data.targets.append(("placer", placer.out_world_mtx))
            leg_ik_spsw_data.default = "placer"

            leg = BipedLeg(
                name=Name("leg", side=side),
                sampler=leg_sampler,
                upper_sampler=upper_leg_sampler,
                lower_sampler=lower_leg_sampler,
                bank_in_sampler=TransformSampler(Node(SKELETON_MAPPING[f"leg_{side}_bank_in"][0])),
                bank_out_sampler=TransformSampler(Node(SKELETON_MAPPING[f"leg_{side}_bank_out"][0])),
                ball_twist_sampler=TransformSampler(Node(SKELETON_MAPPING[f"leg_{side}_ball_twist"][0])),
                heel_sampler=TransformSampler(Node(SKELETON_MAPPING[f"leg_{side}_heel"][0])),
                tip_sampler=TransformSampler(Node(SKELETON_MAPPING[f"leg_{side}_tip"][0])),
                t_pose_sampler=MatrixSampler(LEG_L_TPOSE_MTX if side == "l" else LEG_R_TPOSE_MTX),
                fk_spsw_data=leg_fk_spsw_data,
                ik_spsw_data=leg_ik_spsw_data,
            )
            leg.parent_node = self.puppet_node
            leg.ik_handle.control.ballRollCompensate.set_deferred(11)
            leg.in_parent.connect_deferred(spine.out_control_start_mtx)
            leg.in_localize.connect_deferred(placer_inverse.out_mtx)
            self.add_module(leg)

            leg_constraint = MatricesConstraint(Name("leg", side=side, extra="const"))
            leg_constraint.input.connect_deferred(leg.out_mtxs)
            leg_constraint.nodes = leg_nodes
            self.add_module(leg_constraint)

            leg_upper_constraint = MatricesConstraint(Name("legUpper", side=side, extra="const"))
            leg_upper_constraint.input.connect_deferred(leg.out_upper_mtxs)
            leg_upper_constraint.nodes = upper_leg_nodes
            self.add_module(leg_upper_constraint)

            leg_lower_constraint = MatricesConstraint(Name("legLower", side=side, extra="const"))
            leg_lower_constraint.input.connect_deferred(leg.out_lower_mtxs)
            leg_lower_constraint.nodes = lower_leg_nodes
            self.add_module(leg_lower_constraint)

    def start_build(self, stages: list[str] | None = None):
        self.stages = stages or STAGES_BUILD_FULL

        monitor = Monitor(self)
        self.run()
