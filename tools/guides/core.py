from maya import cmds
from maya.api.OpenMaya import MMatrix, MPoint

from src.architecture.builder import Builder
from src.lib import guide
from src.lib import transform
from src.lib import tree
from src.lib.naming import Name
from src.lib.nodes import Node
from src.rig.context import Context
from src.rig.data_manager import JsonDataManager


def export_guides_for_component(component_name: str, context: Context):
    guide_data_manager = JsonDataManager(context.guide_file_path(component_name))
    guide_data = guide.get_guide_data_for_component(component_name)
    guide_data_manager.set(guide_data)
    guide_data_manager.save()


def export_guides_for_asset(builder: Builder):
    for module in builder.modules:
        export_guides_for_component(module.name.component_name, builder.context)


def make_chain_planar(joints: list[str]):
    points = [MPoint(cmds.xform(j, query=True, worldSpace=True, translation=True)) for j in joints]
    aim = (points[-1] - points[0]).normal()
    up = -(points[1] - (points[0] + ((points[1] - points[0]) * aim) * aim)).normal()
    side = (aim ^ up).normal()
    global_mtx = MMatrix([
        aim.x, aim.y, aim.z, 0,
        up.x, up.y, up.z, 0,
        side.x, side.y, side.z, 0,
        points[0].x, points[0].y, points[0].z, 1
    ])

    local_pnts = []
    local_side = (side * global_mtx.inverse()).normal()

    for i, _ in enumerate(points):
        p = points[i] * global_mtx.inverse()
        p.z = 0
        local_pnts.append(p)

    local_aims = [(p1 - p0).normal() for p1, p0 in zip(local_pnts[1:], local_pnts)]
    local_aims.append(local_aims[-1])

    for i, jnt in enumerate(joints):
        local_aim = local_aims[i]
        local_up = (local_side ^ aim).normal()
        local_mtx = MMatrix([*list(local_aim), 0, *list(local_up), 0, *list(local_side), 0, *list(local_pnts[i])])
        jnt_mtx = local_mtx * global_mtx

        cmds.xform(jnt, worldSpace=True, matrix=jnt_mtx)
        cmds.xform(jnt, worldSpace=True, scale=(1, 1, 1))


def assign_guide_to_skeleton(skeleton_nodes: list[Node]):
    node_to_guide = {}

    matrices = {n: transform.get_matrix(n) for n in skeleton_nodes}
    # create nodes
    for node in skeleton_nodes:

        if in_plug := node.offsetParentMatrix.get_in_connection():
            if "guide" not in in_plug:
                continue

        split = node.split("_")
        guide_node = Node(Name(*split[:-1], suffix="guideShape"))

        if not guide_node.exists():
            guide_node.create("locator")

        if guide_node.type != "transform":
            guide_node = tree.get_parent(guide_node)

        message_guide_plug = guide_node.add_attribute("guide", at="message")
        message_node_plug = node.add_attribute("guide", at="message")
        message_node_plug.connect(message_guide_plug)

        transform.set_matrix(guide_node, matrices[node])
        node_to_guide[node] = guide_node


    # constrain nodes
    for node, guide_node in node_to_guide.items():
        parent = tree.get_parent(node)

        if not parent:
            continue

        if parent not in skeleton_nodes:
            continue

        parent_guide = node_to_guide[parent]

        local_matrix = Node(Name(guide_node, suffix="mmlt")).create("multMatrix")
        local_matrix.matrixIn[0].connect(guide_node.worldMatrix[0])
        local_matrix.matrixIn[1].connect(parent_guide.worldInverseMatrix[0])

        tree.parent(guide_node, node_to_guide[parent])
        node.offsetParentMatrix.connect(local_matrix.matrixSum)

        output_plugs = [p for p in node.worldMatrix[0].get_out_connections() if p.node.type == "skinCluster"]
        for plug in output_plugs:
            pre_bind_plug = plug.node.bindPreMatrix[plug.get_index()]
            pre_bind_plug.connect(guide_node.worldInverseMatrix[0])


def remove_guides(guide_nodes: list[Node]):
    for node in guide_nodes:
        pass
