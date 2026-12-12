"""A2UI Native Tree Reconciler: catalog validator and minimal keyed UI tree-diff engine."""
from .core import (
    CatalogRegistry,
    CatalogValidationError,
    ComponentSpec,
    PatchOpKind,
    TargetPlatform,
    UiNode,
    UiPatchOp,
    apply_patches,
    diff_ui_trees,
    render_adapter_hints,
)

__version__ = "0.1.0"
__all__ = [
    "CatalogRegistry",
    "CatalogValidationError",
    "ComponentSpec",
    "PatchOpKind",
    "TargetPlatform",
    "UiNode",
    "UiPatchOp",
    "apply_patches",
    "diff_ui_trees",
    "render_adapter_hints",
]
