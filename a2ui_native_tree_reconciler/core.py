"""Core A2UI JSON component catalog validator and minimal keyed tree reconciler."""
import copy
from bisect import bisect_left
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


class TargetPlatform(str, Enum):
    """Native renderer targets consuming A2UI patch streams."""

    REACT = "react"
    SWIFTUI = "swiftui"
    FLUTTER = "flutter"


class PatchOpKind(str, Enum):
    """Minimal incremental UI tree mutation operations."""

    INSERT = "insert"
    UPDATE_PROPS = "updateProps"
    MOVE = "move"
    REMOVE = "remove"


class CatalogValidationError(ValueError):
    """Raised when an A2UI component tree violates catalog or structural rules."""


@dataclass(frozen=True)
class ComponentSpec:
    """Schema constraint for a single A2UI component type."""

    component_type: str
    allowed_props: Tuple[str, ...]
    required_props: Tuple[str, ...] = ()
    allow_children: bool = True
    allowed_child_types: Optional[Tuple[str, ...]] = None


@dataclass
class UiNode:
    """Transport-agnostic A2UI component node."""

    node_id: str
    component_type: str
    props: Dict[str, Any] = field(default_factory=dict)
    children: List["UiNode"] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "UiNode":
        if not isinstance(raw, dict):
            raise CatalogValidationError("UiNode payload must be a JSON object.")
        node_id = raw.get("id")
        comp = raw.get("component")
        if not isinstance(node_id, str) or not node_id:
            raise CatalogValidationError("Each UiNode requires a non-empty string 'id'.")
        if not isinstance(comp, str) or not comp:
            raise CatalogValidationError(f"Node '{node_id}' requires a non-empty 'component'.")
        props = raw.get("props", {})
        if not isinstance(props, dict):
            raise CatalogValidationError(f"Node '{node_id}' props must be an object.")
        raw_children = raw.get("children", [])
        if not isinstance(raw_children, list):
            raise CatalogValidationError(f"Node '{node_id}' children must be a list.")
        return cls(
            node_id=node_id,
            component_type=comp,
            props=copy.deepcopy(props),
            children=[cls.from_dict(c) for c in raw_children],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.node_id,
            "component": self.component_type,
            "props": copy.deepcopy(self.props),
            "children": [c.to_dict() for c in self.children],
        }


@dataclass(frozen=True)
class UiPatchOp:
    """Single incremental patch emitted by the A2UI tree reconciler."""

    op: PatchOpKind
    node_id: str
    parent_id: Optional[str] = None
    index: Optional[int] = None
    component_type: Optional[str] = None
    props: Optional[Dict[str, Any]] = None
    removed_props: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"op": self.op.value, "nodeId": self.node_id}
        if self.parent_id is not None:
            data["parentId"] = self.parent_id
        if self.index is not None:
            data["index"] = self.index
        if self.component_type is not None:
            data["component"] = self.component_type
        if self.props is not None:
            data["props"] = copy.deepcopy(self.props)
        if self.removed_props:
            data["removedProps"] = list(self.removed_props)
        return data


class CatalogRegistry:
    """Registry of allowed A2UI components, props, and child nesting rules."""

    def __init__(self) -> None:
        self._specs: Dict[str, ComponentSpec] = {}

    def register(self, spec: ComponentSpec) -> None:
        self._specs[spec.component_type] = spec

    @classmethod
    def default(cls) -> "CatalogRegistry":
        reg = cls()
        for spec in (
            ComponentSpec("Surface", ("title", "theme"), allow_children=True),
            ComponentSpec("Column", ("gap", "padding", "align"), allow_children=True),
            ComponentSpec("Row", ("gap", "padding", "justify"), allow_children=True),
            ComponentSpec("Card", ("title", "elevation"), allow_children=True),
            ComponentSpec("List", ("orientation", "emptyText"), allow_children=True),
            ComponentSpec("Text", ("text", "variant", "color"), required_props=("text",), allow_children=False),
            ComponentSpec("Button", ("label", "action", "disabled", "variant"), required_props=("label",), allow_children=False),
            ComponentSpec("TextField", ("label", "value", "placeholder"), required_props=("label",), allow_children=False),
            ComponentSpec("Badge", ("label", "tone"), required_props=("label",), allow_children=False),
            ComponentSpec("Image", ("src", "alt", "width", "height"), required_props=("src",), allow_children=False),
        ):
            reg.register(spec)
        return reg

    def validate_tree(self, root: UiNode) -> None:
        """Validate component types, props, child nesting, and unique node IDs."""
        seen_ids: Set[str] = set()
        self._validate_node(root, seen_ids)

    def _validate_node(self, node: UiNode, seen_ids: Set[str]) -> None:
        if not node.node_id:
            raise CatalogValidationError("Node ID cannot be empty.")
        if node.node_id in seen_ids:
            raise CatalogValidationError(f"Duplicate node_id '{node.node_id}' in A2UI tree.")
        seen_ids.add(node.node_id)

        spec = self._specs.get(node.component_type)
        if spec is None:
            raise CatalogValidationError(f"Unknown A2UI component '{node.component_type}' at '{node.node_id}'.")

        for req in spec.required_props:
            if req not in node.props:
                raise CatalogValidationError(
                    f"Node '{node.node_id}' ({node.component_type}) missing required prop '{req}'."
                )
        allowed_set = set(spec.allowed_props)
        for key in node.props:
            if key not in allowed_set:
                raise CatalogValidationError(
                    f"Node '{node.node_id}' ({node.component_type}) has disallowed prop '{key}'."
                )

        if not spec.allow_children and node.children:
            raise CatalogValidationError(
                f"Leaf component '{node.component_type}' ('{node.node_id}') cannot have children."
            )
        if spec.allowed_child_types is not None:
            for child in node.children:
                if child.component_type not in spec.allowed_child_types:
                    raise CatalogValidationError(
                        f"Child '{child.component_type}' not allowed inside '{node.component_type}'."
                    )

        for child in node.children:
            self._validate_node(child, seen_ids)


def _longest_increasing_subsequence_values(seq: Sequence[int]) -> Set[int]:
    """Return the set of values forming a longest strictly increasing subsequence."""
    if not seq:
        return set()
    tails: List[int] = []
    tail_indices: List[int] = []
    parent = [-1] * len(seq)
    for i, val in enumerate(seq):
        pos = bisect_left(tails, val)
        if pos == len(tails):
            tails.append(val)
            tail_indices.append(i)
        else:
            tails[pos] = val
            tail_indices[pos] = i
        if pos > 0:
            parent[i] = tail_indices[pos - 1]
    keep: Set[int] = set()
    idx = tail_indices[-1]
    while idx != -1:
        keep.add(seq[idx])
        idx = parent[idx]
    return keep


def _emit_insert_subtree(node: UiNode, parent_id: Optional[str], index: Optional[int], out: List[UiPatchOp]) -> None:
    out.append(
        UiPatchOp(
            op=PatchOpKind.INSERT,
            node_id=node.node_id,
            parent_id=parent_id,
            index=index,
            component_type=node.component_type,
            props=copy.deepcopy(node.props),
        )
    )
    for idx, child in enumerate(node.children):
        _emit_insert_subtree(child, node.node_id, idx, out)


def diff_ui_trees(prev: Optional[UiNode], next_tree: Optional[UiNode]) -> List[UiPatchOp]:
    """Compute minimal keyed patch operations transforming prev into next_tree."""
    patches: List[UiPatchOp] = []
    if prev is None and next_tree is None:
        return patches
    if prev is None:
        assert next_tree is not None
        _emit_insert_subtree(next_tree, None, None, patches)
        return patches
    if next_tree is None:
        patches.append(UiPatchOp(op=PatchOpKind.REMOVE, node_id=prev.node_id, parent_id=None))
        return patches

    if prev.node_id != next_tree.node_id or prev.component_type != next_tree.component_type:
        patches.append(UiPatchOp(op=PatchOpKind.REMOVE, node_id=prev.node_id, parent_id=None))
        _emit_insert_subtree(next_tree, None, None, patches)
        return patches

    _diff_same_node(prev, next_tree, patches)
    return patches


def _diff_same_node(prev: UiNode, nxt: UiNode, out: List[UiPatchOp]) -> None:
    updated_props: Dict[str, Any] = {}
    for k, v in nxt.props.items():
        if k not in prev.props or prev.props[k] != v:
            updated_props[k] = copy.deepcopy(v)
    removed_props = tuple(sorted(k for k in prev.props if k not in nxt.props))
    if updated_props or removed_props:
        out.append(
            UiPatchOp(
                op=PatchOpKind.UPDATE_PROPS,
                node_id=nxt.node_id,
                props=updated_props,
                removed_props=removed_props,
            )
        )

    prev_map: Dict[str, Tuple[int, UiNode]] = {c.node_id: (i, c) for i, c in enumerate(prev.children)}
    next_ids: Set[str] = {c.node_id for c in nxt.children}

    # 1. Remove deleted or type-changed children first.
    surviving_prev_order: List[int] = []
    for child in prev.children:
        if child.node_id not in next_ids:
            out.append(UiPatchOp(op=PatchOpKind.REMOVE, node_id=child.node_id, parent_id=prev.node_id))

    # Build mapping of surviving shared children preserving type compatibility.
    reusable: Dict[str, Tuple[int, UiNode]] = {}
    for idx, child in enumerate(nxt.children):
        match = prev_map.get(child.node_id)
        if match is not None:
            old_idx, old_child = match
            if old_child.component_type == child.component_type:
                reusable[child.node_id] = (old_idx, old_child)
                surviving_prev_order.append(old_idx)
            else:
                out.append(UiPatchOp(op=PatchOpKind.REMOVE, node_id=old_child.node_id, parent_id=prev.node_id))

    # 2. Identify LIS of old indices to minimize MOVE operations.
    lis_keep = _longest_increasing_subsequence_values(surviving_prev_order)

    # 3. Emit INSERT for new/replaced children and MOVE for non-LIS surviving children.
    for target_idx, child in enumerate(nxt.children):
        if child.node_id not in reusable:
            _emit_insert_subtree(child, prev.node_id, target_idx, out)
        else:
            old_idx, old_child = reusable[child.node_id]
            if old_idx not in lis_keep:
                out.append(
                    UiPatchOp(
                        op=PatchOpKind.MOVE,
                        node_id=child.node_id,
                        parent_id=prev.node_id,
                        index=target_idx,
                    )
                )
            _diff_same_node(old_child, child, out)


def apply_patches(prev: Optional[UiNode], patches: Sequence[UiPatchOp]) -> Optional[UiNode]:
    """Apply a sequence of UiPatchOp mutations to a deep copy of prev."""
    root = copy.deepcopy(prev)
    index: Dict[str, UiNode] = {}

    def _reindex(node: Optional[UiNode]) -> None:
        if node is None:
            return
        index[node.node_id] = node
        for ch in node.children:
            _reindex(ch)

    _reindex(root)

    for patch in patches:
        if patch.op == PatchOpKind.REMOVE:
            if patch.parent_id is None:
                if root is not None and root.node_id == patch.node_id:
                    root = None
                    index.clear()
            else:
                parent = index[patch.parent_id]
                parent.children = [c for c in parent.children if c.node_id != patch.node_id]
                index.pop(patch.node_id, None)
        elif patch.op == PatchOpKind.INSERT:
            new_node = UiNode(
                node_id=patch.node_id,
                component_type=patch.component_type or "Unknown",
                props=copy.deepcopy(patch.props or {}),
                children=[],
            )
            if patch.parent_id is None:
                root = new_node
            else:
                parent = index[patch.parent_id]
                idx = patch.index if patch.index is not None else len(parent.children)
                idx = max(0, min(idx, len(parent.children)))
                parent.children.insert(idx, new_node)
            index[new_node.node_id] = new_node
        elif patch.op == PatchOpKind.UPDATE_PROPS:
            node = index[patch.node_id]
            for rem in patch.removed_props:
                node.props.pop(rem, None)
            if patch.props:
                node.props.update(copy.deepcopy(patch.props))
        elif patch.op == PatchOpKind.MOVE:
            assert patch.parent_id is not None and patch.index is not None
            parent = index[patch.parent_id]
            node = index[patch.node_id]
            parent.children = [c for c in parent.children if c.node_id != patch.node_id]
            idx = max(0, min(patch.index, len(parent.children)))
            parent.children.insert(idx, node)
    return root


def render_adapter_hints(patches: Sequence[UiPatchOp], platform: TargetPlatform) -> List[Dict[str, Any]]:
    """Translate generic A2UI patches into target-renderer mutation hints."""
    hints: List[Dict[str, Any]] = []
    for p in patches:
        if platform == TargetPlatform.REACT:
            hints.append({"fiberOp": p.op.value, "key": p.node_id, "parentKey": p.parent_id, "index": p.index})
        elif platform == TargetPlatform.SWIFTUI:
            hints.append({"viewIdentity": p.node_id, "mutation": p.op.value, "container": p.parent_id, "slot": p.index})
        else:
            hints.append({"valueKey": p.node_id, "widgetAction": p.op.value, "parentKey": p.parent_id, "childIndex": p.index})
    return hints
