"""Unit tests for a2ui_native_tree_reconciler."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from a2ui_native_tree_reconciler import (
    CatalogRegistry,
    CatalogValidationError,
    PatchOpKind,
    TargetPlatform,
    UiNode,
    apply_patches,
    diff_ui_trees,
    render_adapter_hints,
)
from a2ui_native_tree_reconciler.cli import main


class TestA2uiNativeTreeReconciler(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = CatalogRegistry.default()

    def test_catalog_rejects_unknown_component_missing_prop_and_duplicate_id(self) -> None:
        with self.assertRaises(CatalogValidationError):
            self.catalog.validate_tree(UiNode("n1", "VideoPlayer", {}))
        with self.assertRaises(CatalogValidationError):
            self.catalog.validate_tree(UiNode("t1", "Text", {}))
        with self.assertRaises(CatalogValidationError):
            self.catalog.validate_tree(
                UiNode("dup", "Column", {}, [UiNode("dup", "Text", {"text": "hi"})])
            )

    def test_leaf_component_cannot_have_children(self) -> None:
        bad = UiNode("b1", "Button", {"label": "Go"}, [UiNode("t1", "Text", {"text": "x"})])
        with self.assertRaises(CatalogValidationError):
            self.catalog.validate_tree(bad)

    def test_minimal_prop_diff_and_removal(self) -> None:
        prev = UiNode("t1", "Text", {"text": "Hello", "color": "gray"})
        nxt = UiNode("t1", "Text", {"text": "World"})
        patches = diff_ui_trees(prev, nxt)
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0].op, PatchOpKind.UPDATE_PROPS)
        self.assertEqual(patches[0].props, {"text": "World"})
        self.assertEqual(patches[0].removed_props, ("color",))
        self.assertEqual(apply_patches(prev, patches), nxt)

    def test_lis_minimizes_move_operations_on_reorder(self) -> None:
        prev = UiNode(
            "root",
            "Column",
            {},
            [
                UiNode("a", "Text", {"text": "A"}),
                UiNode("b", "Text", {"text": "B"}),
                UiNode("c", "Text", {"text": "C"}),
                UiNode("d", "Text", {"text": "D"}),
            ],
        )
        # Moving only "d" to index 0 leaves [a, b, c] as LIS of length 3 -> only 1 MOVE!
        nxt = UiNode(
            "root",
            "Column",
            {},
            [
                UiNode("d", "Text", {"text": "D"}),
                UiNode("a", "Text", {"text": "A"}),
                UiNode("b", "Text", {"text": "B"}),
                UiNode("c", "Text", {"text": "C"}),
            ],
        )
        patches = diff_ui_trees(prev, nxt)
        moves = [p for p in patches if p.op == PatchOpKind.MOVE]
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0].node_id, "d")
        self.assertEqual(apply_patches(prev, patches), nxt)

    def test_insert_remove_and_component_type_replacement_roundtrip(self) -> None:
        prev = UiNode(
            "root",
            "Column",
            {},
            [
                UiNode("k1", "Text", {"text": "old"}),
                UiNode("k2", "Badge", {"label": "beta"}),
            ],
        )
        nxt = UiNode(
            "root",
            "Column",
            {},
            [
                UiNode("k1", "Button", {"label": "upgraded"}),
                UiNode("k3", "Text", {"text": "new"}),
            ],
        )
        patches = diff_ui_trees(prev, nxt)
        rebuilt = apply_patches(prev, patches)
        self.assertEqual(rebuilt, nxt)

    def test_adapter_hints_for_all_platforms(self) -> None:
        patches = diff_ui_trees(None, UiNode("t1", "Text", {"text": "Hi"}))
        for plat in TargetPlatform:
            hints = render_adapter_hints(patches, plat)
            self.assertEqual(len(hints), 1)

    def test_cli_demo_and_invalid_json_exit(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = main(["--demo", "--platform", "flutter"])
        self.assertEqual(rc, 0)
        data = json.loads(out.getvalue())
        self.assertTrue(data["roundtrip_exact"])

        err = io.StringIO()
        with redirect_stderr(err):
            rc_err = main(["--prev-json", "{bad", "--next-json", "{}"])
        self.assertEqual(rc_err, 1)
