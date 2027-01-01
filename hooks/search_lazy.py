"""Defer the Material for MkDocs search index until search is actually used.

Material 9.7.6 eagerly subscribes to ``search/search_index.json`` while the
page is mounting, even though the search worker only needs the index when the
search dialog opens. On a large documentation site this turns every page view
into a multi-megabyte JSON download and parse.

The bundle contains two subscriptions that trigger the download:

* the search worker setup (``of(location.protocol !== "file:")``);
* the on-page highlight integration, which subscribes even when the URL has
  no ``?h=`` query parameter.

Both are changed to wait for their actual trigger. The hook fails the build if
the pinned Material bundle no longer matches, so a Material upgrade cannot
silently bring back eager loading or leave a half-patched bundle behind.
"""

from __future__ import annotations

from pathlib import Path

from mkdocs.exceptions import PluginError

# The project pins mkdocs-material==9.7.6. Keep the exact minified fragments
# close to the source constructs documented above so upgrades fail loudly.
PATCHES = (
    (
        'return L($(location.protocol!=="file:"),Je("search")).pipe(',
        'return L($(!1),Je("search")).pipe(',
        "defer search index until the search dialog opens",
    ),
    (
        'return z([t,r.pipe(Q(we()),g(o=>!!o.searchParams.get("h")))]).pipe(',
        'return r.pipe(Q(we()),g(o=>!!o.searchParams.get("h")),b(n=>z([t,$(n)]))).pipe(',
        "defer search index for page highlighting until ?h= is present",
    ),
)


def on_post_build(config, **kwargs) -> None:
    """Patch the generated Material bundle after MkDocs has copied it."""
    site_dir = Path(config["site_dir"])
    bundle_dir = site_dir / "assets" / "javascripts"
    bundles = sorted(bundle_dir.glob("bundle.*.min.js"))
    if len(bundles) != 1:
        raise PluginError(
            "search_lazy: expected exactly one Material bundle in "
            f"{bundle_dir}, found {len(bundles)}"
        )

    bundle = bundles[0]
    original = bundle.read_text(encoding="utf-8")
    patched = original

    for old, new, reason in PATCHES:
        if new in patched:
            continue
        matches = patched.count(old)
        if matches != 1:
            raise PluginError(
                "search_lazy: Material bundle format changed; expected one "
                f"match for {reason!r} in {bundle.name}, found {matches}"
            )
        patched = patched.replace(old, new, 1)

    if patched != original:
        bundle.write_text(patched, encoding="utf-8")
