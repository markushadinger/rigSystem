from maya import cmds

from src.lib import naming
from src.lib import tags
from src.lib.nodes import Node

SKIN_TAG = "skin"
SKIN_SUFFIX = "skn"
JNT_SUFFIX = "jnt"


def create(name: naming.Name) -> Node:
    """
    Create a joint with the given name and component tag.
    :param name: Name of the joint
    :return: The created joint node
    """
    jnt = Node(name(suffix=JNT_SUFFIX)).create("joint")
    tags.add_component_tag(jnt, name.component_name)

    return jnt


def create_chain(matrices: list, name: naming.Name, parent: Node | None = None) -> list[Node]:
    """
    creates a joint chain
    :param matrices:
    :param name:
    :param parent:
    :return:
    """

    ret = []


    # create first, and position later to prevent offset group
    for i, _ in enumerate(matrices):
        jnt = create(name(index=str(i)))

        if parent:
            cmds.parent(jnt, parent, noInvScale=True)
        ret.append(jnt)
        parent = jnt

    for jnt, m in zip(ret, matrices):
        cmds.xform(jnt, worldSpace=True, matrix=m)
        jnt.jo.value = jnt.r.value[0]
        jnt.r.value = [0, 0, 0]

    return ret
