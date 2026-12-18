from maya import cmds
from maya.OpenMaya import MPoint
from maya.api.OpenMaya import MMatrix

from src.lib import naming
from src.lib.math import matrix
from src.lib.nodes import Node
from src.lib.nodes import Plug


def get_pole_point(am: MMatrix, bm: MMatrix, cm: MMatrix, distance: float) -> MPoint:
    """
    returns the point of the pole vector
    :param am:
    :param bm:
    :param cm:
    :param distance:
    :return:
    """
    a = matrix.get_point(am)
    b = matrix.get_point(bm)
    c = matrix.get_point(cm)

    ac = c - a
    ab = b - a
    aim = ac.normalize()
    t = aim * ab
    direction = (b - (a + aim * t)).normalize()
    return b + direction * distance


def build_pole_ik(
        name: naming.Name,
        chain: list[Node],
        driver_plug: Plug,
        pole_plug: Plug,
        maintain_offset: bool = False
) -> tuple[Node, Node]:
    """

    :param name:
    :param chain:
    :param driver_plug:
    :param pole_plug:
    :param maintain_offset:
    :return: ik_handle, pole_constraint
    """
    if maintain_offset:
        driver_mtx = MMatrix(driver_plug.value)
        end_mtx = MMatrix(chain[-1].worldMatrix[0].value)
        offset_mtx = end_mtx * driver_mtx.inverse()

        mlt_node = Node(str(name.replace(suffix="mmlt", extra=f"{name.extra}_offset"))).create("multMatrix")
        mlt_node.matrixIn[0].value = offset_mtx
        mlt_node.matrixIn[1].connect(driver_plug)
        driver_plug = mlt_node.matrixSum

    ik_handle, _ = cmds.ikHandle(
        name=str(name.replace(suffix="ikh")),
        startJoint=chain[0],
        endEffector=chain[-1],
        solver="ikRPsolver"
    )
    ik_handle = Node(ik_handle)
    ik_handle.offsetParentMatrix.connect(driver_plug)
    cmds.xform(ik_handle, worldSpace=True, matrix=chain[-1].worldMatrix[0].value)

    pole_const = Node(str(name.replace(suffix="pvc"))).create("poleVectorConstraint")
    pole_const.target[0].targetParentMatrix.connect(pole_plug)
    pole_const.pivotSpace.connect(chain[0].parentMatrix[0])
    pole_const.constraintRotatePivot.connect(chain[0].t)
    pole_const.constraintParentInverseMatrix.connect(ik_handle.parentInverseMatrix[0])

    ik_handle.poleVector.connect(pole_const.constraintTranslate)

    return ik_handle, pole_const
