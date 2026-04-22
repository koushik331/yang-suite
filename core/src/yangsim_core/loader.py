"""Load a YANG module via pyang and return its schema tree.

We use pyang as the parser rather than rolling our own because pyang
is the reference implementation — if a module parses with pyang, it's
well-formed enough to ship. We don't use pyang's plugin system; we
walk the statement tree directly so we can attach our own metadata
(synthetic values, coverage counters) to each node.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pyang import context, repository, statements


@dataclass
class SchemaNode:
    """A walkable, serializable view of a pyang Statement.

    We don't subclass Statement because pyang's API is stateful and we
    want this snapshot to survive after the pyang Context is GC'd.
    """

    name: str
    kind: str              # container, list, leaf, leaf-list, choice, case, ...
    type: Optional[str] = None
    key: Optional[list[str]] = None
    config: bool = True
    mandatory: bool = False
    default: Optional[str] = None
    range: Optional[str] = None
    length: Optional[str] = None
    pattern: Optional[str] = None
    enum_values: list[str] = field(default_factory=list)
    min_elements: Optional[int] = None
    max_elements: Optional[int] = None
    when: Optional[str] = None
    must: list[str] = field(default_factory=list)
    children: list["SchemaNode"] = field(default_factory=list)


def load_module(module_path: str | Path, search_path: Optional[list[str]] = None) -> SchemaNode:
    """Parse a YANG module file and return its schema root."""
    module_path = Path(module_path).resolve()
    search_dirs = [str(module_path.parent)]
    if search_path:
        search_dirs.extend(search_path)

    repo = repository.FileRepository(":".join(search_dirs))
    ctx = context.Context(repo)

    with open(module_path, "r", encoding="utf-8") as fh:
        text = fh.read()

    module = ctx.add_module(str(module_path), text)
    if module is None:
        errs = "; ".join(f"{pos} {tag}" for pos, tag, _ in ctx.errors)
        raise ValueError(f"Could not parse {module_path}: {errs}")

    ctx.validate()
    _reraise_fatal(ctx)

    return _to_schema_node(module)


def _reraise_fatal(ctx: context.Context) -> None:
    fatal = [e for e in ctx.errors if e[1] not in {"UNUSED_IMPORT", "UNUSED_TYPEDEF"}]
    # pyang classifies errors into levels; we only surface ERROR and above.
    # Warnings are noisy and not worth failing on for simulation.
    errs = [
        f"{pos} {tag}: {args}"
        for pos, tag, args in fatal
        if _is_error(tag)
    ]
    if errs:
        raise ValueError("YANG module has errors:\n  " + "\n  ".join(errs))


def _is_error(tag: str) -> bool:
    # pyang exposes error_codes; level 1-3 are errors, 4+ are warnings.
    from pyang import error
    level = error.err_level(tag)
    return level is not None and level <= 3


def _to_schema_node(stmt: statements.Statement) -> SchemaNode:
    node = SchemaNode(
        name=stmt.arg if stmt.arg else "<anon>",
        kind=stmt.keyword if isinstance(stmt.keyword, str) else str(stmt.keyword),
    )

    type_stmt = stmt.search_one("type")
    if type_stmt is not None:
        resolved = _resolve_type(type_stmt)
        node.type = resolved.arg
        # facets can appear on the user's type stmt OR on any typedef in
        # the chain — collect from both so restrictions at each level stick.
        for ts in _type_chain(type_stmt):
            _extract_type_facets(ts, node)

    if node.kind == "list":
        key_stmt = stmt.search_one("key")
        if key_stmt is not None:
            node.key = key_stmt.arg.split()
        min_el = stmt.search_one("min-elements")
        max_el = stmt.search_one("max-elements")
        if min_el is not None:
            node.min_elements = int(min_el.arg)
        if max_el is not None and max_el.arg != "unbounded":
            node.max_elements = int(max_el.arg)

    config = stmt.search_one("config")
    if config is not None:
        node.config = config.arg == "true"

    mandatory = stmt.search_one("mandatory")
    if mandatory is not None:
        node.mandatory = mandatory.arg == "true"

    default = stmt.search_one("default")
    if default is not None:
        node.default = default.arg

    when = stmt.search_one("when")
    if when is not None:
        node.when = when.arg

    for must in stmt.search("must"):
        node.must.append(must.arg)

    for child in getattr(stmt, "i_children", None) or stmt.substmts:
        if isinstance(child.keyword, str) and child.keyword in _WALKABLE:
            node.children.append(_to_schema_node(child))

    return node


_WALKABLE = {
    "container", "list", "leaf", "leaf-list",
    "choice", "case", "anydata", "anyxml", "rpc", "notification",
}


def _extract_type_facets(type_stmt: statements.Statement, node: SchemaNode) -> None:
    r = type_stmt.search_one("range")
    if r is not None and node.range is None:
        node.range = r.arg
    length = type_stmt.search_one("length")
    if length is not None and node.length is None:
        node.length = length.arg
    pattern = type_stmt.search_one("pattern")
    if pattern is not None and node.pattern is None:
        node.pattern = pattern.arg
    for e in type_stmt.search("enum"):
        if e.arg not in node.enum_values:
            node.enum_values.append(e.arg)


def _resolve_type(type_stmt: statements.Statement) -> statements.Statement:
    """Follow typedef pointers to the base type statement."""
    td = getattr(type_stmt, "i_typedef", None)
    if td is None:
        return type_stmt
    inner = td.search_one("type")
    if inner is None:
        return type_stmt
    return _resolve_type(inner)


def _type_chain(type_stmt: statements.Statement) -> list[statements.Statement]:
    """Return [type_stmt, typedef-inner, typedef-inner-inner, ...]."""
    chain = [type_stmt]
    cur = type_stmt
    while True:
        td = getattr(cur, "i_typedef", None)
        if td is None:
            break
        inner = td.search_one("type")
        if inner is None:
            break
        chain.append(inner)
        cur = inner
    return chain
