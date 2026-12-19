from src.lib import transform
from src.lib import tree
from src.lib.math import matrix
from src.lib.math import vector
from src.lib.naming import Name
from src.lib.nodes import Node


def make_chain_planar(joints: list[str], aim_axis: str = "x", up_axis: str = "y"):
    """
    Projects a joint chain onto the plane through its first, second and last joint,
    and orients every joint to aim at the next one.
    :param joints: joints of the chain, in order
    :param aim_axis: local axis pointing down the chain, e.g. "x" or "-x"
    :param up_axis: local axis pointing away from the bend, inside the plane, e.g. "y" or "-z"
    """
    if len(joints) < 3:
        raise ValueError(f"make_chain_planar needs at least 3 joints, got {len(joints)}.")

    points = [transform.get_position(j) for j in joints]

    if ((points[-1] - points[0]) ^ (points[1] - points[0])).length() < 1e-6:
        raise ValueError(
            f"Cannot make chain planar: {joints[0]}, {joints[1]} and {joints[-1]} are in a straight line."
        )

    normal = vector.get_normal_from_triangle(points[0], points[1], points[-1])

    # project points onto the plane
    planar = [p - normal * ((p - points[0]) * normal) for p in points]

    aims = [(p1 - p0).normal() for p0, p1 in zip(planar, planar[1:])]
    aims.append(aims[-1])

    for jnt, position, aim in zip(joints, planar, aims):
        up = aim ^ normal  # in-plane, pointing away from the bend
        mtx = matrix.get_matrix_from_aim_up_pos(aim, up, position, up_axis=up_axis, aim_axis=aim_axis)
        transform.set_matrix(jnt, mtx)
        transform.reset_scale(jnt)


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
