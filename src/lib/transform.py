"""Helpers for reading and writing transforms on Maya nodes.

Thin wrappers around ``cmds.xform`` that return OpenMaya math types
(``MMatrix``, ``MPoint``, ``MVector``, ``MEulerRotation``) instead of plain lists.
Unless stated otherwise, ``world_space=True`` works in world space and
``world_space=False`` works in the node's local (object) space.
"""
from maya import cmds
from maya.api import OpenMaya
from maya.api.OpenMaya import MVector, MPoint, MMatrix, MEulerRotation, MAngle

from src.lib.nodes import Node, Plug


def get_matrix(node: Node, world_space: bool = True) -> MMatrix:
    """Get the transformation matrix of a node.

    Args:
        node: Transform to query.
        world_space: Return the world matrix if True, the local matrix if False.

    Returns:
        The node's matrix.
    """
    return MMatrix(cmds.xform(node, query=True, worldSpace=world_space, matrix=True))


def set_matrix(node, matrix: MMatrix, world_space: bool = True):
    """Set the transformation matrix of a node.

    Args:
        node: Transform to modify.
        matrix: Matrix to apply.
        world_space: Treat ``matrix`` as a world matrix if True, as a local matrix if False.
    """
    cmds.xform(node, worldSpace=world_space, matrix=matrix)


def get_position(node: Node, world_space: bool = True) -> MPoint:
    """Get the translation of a node.

    Args:
        node: Transform to query.
        world_space: Return the world position if True, the local translation if False.

    Returns:
        The node's position.
    """
    return MPoint(cmds.xform(node, query=True, translation=True, worldSpace=world_space))


def set_position(node, position: MPoint | MVector | list, world_space: bool = True):
    """Set the translation of a node.

    Args:
        node: Transform to modify.
        position: New position. Only the first three components are used,
            so an ``MPoint``'s w component is ignored.
        world_space: Treat ``position`` as world space if True, local if False.
    """
    cmds.xform(node, worldSpace=world_space, translation=list(position)[:3])


def get_scale(node: Node, world_space: bool = True) -> MVector:
    """Get the scale of a node.

    Args:
        node: Transform to query.
        world_space: Return the world scale if True, the local scale if False.

    Returns:
        The node's scale as a vector.
    """
    return MVector(cmds.xform(node, query=True, scale=True, worldSpace=world_space))


def set_scale(node, scale: MVector | list, world_space: bool = True):
    """Set the scale of a node.

    Args:
        node: Transform to modify.
        scale: New scale (x, y, z).
        world_space: Treat ``scale`` as world space if True, local if False.
    """
    cmds.xform(node, worldSpace=world_space, scale=list(scale))


def get_rotation(node: Node, world_space: bool = True) -> MEulerRotation:
    """Get the rotation of a node.

    ``cmds.xform`` returns values in the scene's angle unit (degrees by default);
    they are converted to radians, as ``MEulerRotation`` expects.

    Args:
        node: Transform to query.
        world_space: Return the world rotation if True, the local rotation if False.

    Returns:
        The node's rotation, in radians.
    """
    values = cmds.xform(node, query=True, worldSpace=world_space, rotation=True)
    unit = MAngle.uiUnit()
    return MEulerRotation(*[MAngle(v, unit).asRadians() for v in values])


def set_rotation(node: Node, rotation: MEulerRotation, world_space=True):
    """Set the rotation of a node.

    The radian values of ``rotation`` are converted to the scene's angle unit
    (degrees by default) before being passed to ``cmds.xform``.

    Args:
        node: Transform to modify.
        rotation: New rotation, in radians.
        world_space: Treat ``rotation`` as world space if True, local if False.
    """
    unit = MAngle.uiUnit()
    values = [MAngle(v, MAngle.kRadians).asUnits(unit) for v in (rotation.x, rotation.y, rotation.z)]
    cmds.xform(node, worldSpace=world_space, rotation=values)


def reset_rotation(node: Node, world_space: bool = True):
    """Set the rotation of a node to zero.

    Args:
        node: Transform to modify.
        world_space: Align the node to the world axes if True, zero the local
            rotation if False.
    """
    cmds.xform(node, worldSpace=world_space, rotation=[0.0, 0.0, 0.0])


def reset_scale(node: Node, world_space: bool = True):
    """Set the rotation of a node to zero.

    Args:
        node: Transform to modify.
        world_space: Align the node to the world axes if True, zero the local
            rotation if False.
    """
    set_scale(node, [1, 1, 1], world_space=world_space)


def reset_matrix(node: Node, world_space: bool = True):
    set_matrix(node, world_space=world_space, matrix=OpenMaya.MMatrix())


def match(target: Node, source: Node):
    """Snap ``target`` to the world matrix of ``source``.

    Args:
        target: Transform to move.
        source: Transform to match.
    """
    set_matrix(target, get_matrix(source))


def freeze(node: Node, apply: bool = False):
    """Run ``makeIdentity`` on a node.

    Args:
        node: Transform to modify.
        apply: If True, bake the current transforms into the node (freeze
            transforms). If False, reset translate, rotate and scale to their
            defaults without baking.
    """
    cmds.makeIdentity(node, apply=apply)


def get_vector(node: Node, axis: str, world_space: bool = True) -> MVector:
    """Get the direction of one of the node's axes.

    Reads the matching row of the node's matrix. The vector is not normalized,
    so its length includes the node's scale on that axis.

    Args:
        node: Transform to query.
        axis: ``"x"``, ``"y"`` or ``"z"`` (case-insensitive).
        world_space: Read the axis from the world matrix if True, from the local
            matrix if False.

    Returns:
        The axis vector.

    Raises:
        ValueError: If ``axis`` is not x, y or z.
    """
    row = "xyz".index(axis.lower())
    mtx = get_matrix(node, world_space)

    return MVector([
        mtx.getElement(row * 4 + 0),
        mtx.getElement(row * 4 + 1),
        mtx.getElement(row * 4 + 2),
    ])


def matrix_constraint(node: Node, mtx_plug: Plug, offset: bool = True, local: bool = False):
    """Drive a node with a matrix plug through its ``offsetParentMatrix``.

    Args:
        node: Transform to drive.
        mtx_plug: Matrix plug connected into ``node.offsetParentMatrix``.
        offset: If True, restore the node's world matrix from before the
            connection, so the node keeps its position. The difference is stored
            in its local transforms.
        local: If False, turn off ``inheritsTransform`` so ``mtx_plug`` acts as a
            world matrix. If True, keep inheritance so ``mtx_plug`` acts relative
            to the parent.
    """
    mtx = get_matrix(node)
    node.offsetParentMatrix.connect(mtx_plug)

    if not local:
        node.inheritsTransform.value = False

    if offset:
        set_matrix(node, mtx)
