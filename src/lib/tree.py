"""Helpers for querying and editing the Maya DAG hierarchy."""

from typing import Iterable

from maya import cmds
from maya.api import OpenMaya

from src.lib.nodes import Node


def is_dag_node(node: Node) -> bool:
    """Check whether a node is a transform.

    Note:
        Despite the name, this only returns True for transform nodes (and node
        types derived from transform, such as joints). Shapes are DAG nodes too,
        but return False.

    Args:
        node: Node to check.

    Returns:
        True if the node is a transform.
    """
    return bool(cmds.objectType(node, isType="transform"))


def get_dag_path(node: Node) -> OpenMaya.MDagPath:
    sel = OpenMaya.MSelectionList()
    sel.add(node)
    return OpenMaya.MDagPath(sel.getDagPath(0))


def parent(children: Node | Iterable[Node], parent_node: Node):
    """Parent one or more nodes under ``parent_node``.

    Children that are already under ``parent_node`` are skipped, which avoids
    the error Maya raises when parenting a node to its current parent.

    Args:
        children: A single node or an iterable of nodes.
        parent_node: The new parent.
    """
    children: list[Node] = [children] if isinstance(children, Node) else list(children)

    for child in children:
        current_parent = get_parent(child)

        if current_parent != parent_node:
            cmds.parent(child, parent_node)


def unparent(child: Node | Iterable[Node]):
    """Move one or more nodes to the world (scene root).

    Args:
        child: A single node or an iterable of nodes.
    """
    cmds.parent(child, world=True)


def get_parent(node: Node) -> Node | None:
    """Get the direct parent of a node.

    Args:
        node: Node to query.

    Returns:
        The parent node, or None if the node is at the scene root.
    """
    parent: str = (cmds.listRelatives(node, parent=True) or [None])[0]

    if not parent:
        return None

    return Node(parent)


def is_root_node(node: Node) -> bool:
    """Check whether a node is at the scene root.

    Args:
        node: Node to check.

    Returns:
        True if the node has no parent.
    """
    return get_parent(node) is None


def get_children(node: Node) -> list[Node]:
    """Get the direct children of a node.

    Note:
        ``shapes=False`` does not filter shapes out in ``cmds.listRelatives``,
        so shape nodes may be included in the result.

    Args:
        node: Node to query.

    Returns:
        The direct children, or an empty list if there are none.
    """
    return [Node(s) for s in cmds.listRelatives(node, children=True, shapes=False) or []]


def is_child_of(child: Node, parent_node: Node) -> bool:
    """Check whether ``child`` is somewhere below ``parent_node``.

    Walks up the hierarchy, so indirect descendants also count.

    Args:
        child: Possible descendant.
        parent_node: Possible ancestor.

    Returns:
        True if ``parent_node`` is an ancestor of ``child``. False if they are
        the same node.
    """
    while child := get_parent(child):
        if child == parent_node:
            return True

    return False


def get_chain_between(start: Node, end: Node) -> list[Node] | None:
    """Get the hierarchy chain from ``start`` down to ``end``.

    Args:
        start: Top node of the chain.
        end: Bottom node of the chain.

    Returns:
        The nodes from ``start`` to ``end``, both included, ordered top to
        bottom. None if ``start`` is not an ancestor of ``end`` (or ``end``
        itself).
    """
    chain = []
    current = end

    while current:
        chain.append(current)
        if current == start:
            return chain[::-1]
        current = get_parent(current)

    return None


def get_node_depth(node: Node) -> int:
    """Get how deep a node sits in the hierarchy.

    Args:
        node: Node to query.

    Returns:
        The number of ancestors. 0 for a node at the scene root.
    """
    depth = 0
    while node := get_parent(node):
        depth += 1
    return depth


def get_shape(node: Node) -> Node | None:
    """Get the first shape under a transform.

    Args:
        node: Transform to query.

    Returns:
        The first shape node, or None if the transform has no shapes.
    """
    shape = (cmds.listRelatives(node, children=True, shapes=True) or [None])[0]

    if not shape:
        return None

    return Node(shape)


def parent_shape(shape: Node, parent: Node):
    """Move a shape node under another transform.

    The shape keeps its local values, so it may visually move with the new parent.

    Args:
        shape: Shape node to move.
        parent: Transform that receives the shape.
    """
    cmds.parent(shape, parent, relative=True, shape=True)


def get_siblings(node: Node) -> list[Node]:
    """Get the other children of a node's parent.

    Args:
        node: Node to query.

    Returns:
        The siblings, without ``node`` itself. An empty list if the node is at
        the scene root.
    """
    parent_node = get_parent(node)

    if not parent_node:
        return list()

    return [c for c in get_children(parent_node) if c != node]
