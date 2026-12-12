"""CLI entrypoint for a2ui-native-tree-reconciler."""
import argparse
import json
import sys
from typing import List, Optional

from .core import (
    CatalogRegistry,
    CatalogValidationError,
    TargetPlatform,
    UiNode,
    apply_patches,
    diff_ui_trees,
    render_adapter_hints,
)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="a2ui-native-tree-reconciler",
        description="Validate A2UI component trees and compute minimal keyed UI patches.",
    )
    parser.add_argument(
        "--platform",
        choices=[p.value for p in TargetPlatform],
        default=TargetPlatform.REACT.value,
        help="Target UI renderer platform",
    )
    parser.add_argument("--prev-json", default=None, help="Optional JSON string for previous UiNode tree")
    parser.add_argument("--next-json", default=None, help="Optional JSON string for next UiNode tree")
    parser.add_argument("--demo", action="store_true", help="Run A2UI tree diff demo")
    args = parser.parse_args(argv)

    try:
        catalog = CatalogRegistry.default()
        if args.prev_json and args.next_json:
            prev = UiNode.from_dict(json.loads(args.prev_json))
            nxt = UiNode.from_dict(json.loads(args.next_json))
        else:
            prev = UiNode(
                "root",
                "Column",
                {"gap": 8},
                [
                    UiNode("hdr", "Text", {"text": "Order Summary", "variant": "h2"}),
                    UiNode("item-1", "Badge", {"label": "In Stock", "tone": "green"}),
                    UiNode("cta", "Button", {"label": "Checkout"}),
                ],
            )
            nxt = UiNode(
                "root",
                "Column",
                {"gap": 12},
                [
                    UiNode("hdr", "Text", {"text": "Order Summary", "variant": "h2"}),
                    UiNode("cta", "Button", {"label": "Complete Order"}),
                    UiNode("item-1", "Badge", {"label": "In Stock", "tone": "green"}),
                    UiNode("note", "Text", {"text": "Free shipping applied"}),
                ],
            )
        catalog.validate_tree(prev)
        catalog.validate_tree(nxt)
        patches = diff_ui_trees(prev, nxt)
        reconstructed = apply_patches(prev, patches)
        hints = render_adapter_hints(patches, TargetPlatform(args.platform))
        print(
            json.dumps(
                {
                    "status": "ok",
                    "platform": args.platform,
                    "patch_count": len(patches),
                    "roundtrip_exact": reconstructed == nxt,
                    "patches": [p.to_dict() for p in patches],
                    "adapter_hints": hints,
                },
                indent=2,
            )
        )
        return 0
    except (CatalogValidationError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "error", "detail": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
