'''
Unit tests for the WASM-boundary backend (gen_wasm).

These pin the parts of the generated API that a consumer builds side tables
on: the C++ id lookup and the TypeScript node array. Both must name nodes by
the ids the wire format carries, or a table keyed by them names the wrong node.
'''
import io
import os
import tempfile

from astbuilder.ast import Ast
from astbuilder.gen_wasm import GenWasm
from astbuilder.linker import Linker
from astbuilder.parser import Parser

_SCHEMA = """
classes:
    - Node:
        data:
            - name: string
    - Pair:
        super: Node
        data:
            - lhs: UP<Node>
            - rhs: UP<Node>
            - peer: P<Node>
"""


def _gen(doc=_SCHEMA):
    """Generate both halves for `doc`; return ({cpp file: text}, {ts file: text})."""
    ast = Ast()
    Parser(ast).parse(io.StringIO(doc))
    Linker().link(ast)
    with tempfile.TemporaryDirectory() as c, tempfile.TemporaryDirectory() as t:
        GenWasm(c, t).generate(ast)
        rd = lambda d: {f: open(os.path.join(d, f)).read() for f in os.listdir(d)}
        return rd(c), rd(t)


def test_header_exposes_id_lookup():
    cpp, _ = _gen()
    h = cpp["AstSerializer.h"]
    assert "int32_t astIdOfImpl(IVisitor *indexer, const void *most_derived);" in h
    # The most-derived address is the key the indexer records; any other
    # pointer to a virtually-inherited node would miss.
    assert "dynamic_cast<const void *>(p)" in h


def test_source_defines_id_lookup_over_indexer_map():
    cpp, _ = _gen()
    src = cpp["AstSerializer.cpp"]
    start = src.index("int32_t astIdOfImpl(")
    body = src[start:src.index("\n}", start)]
    assert "idx->ids.find(" in body
    assert "-1" in body


def test_ts_exposes_node_array_and_root_uses_it():
    _, ts = _gen()
    src = ts["deserialize.ts"]
    assert "export function deserializeNodes(bytes: Uint8Array): AstNode[]" in src
    start = src.index("export function deserialize(bytes")
    body = src[start:src.index("\n}", start)]
    # One decoder: the root is element 0 of the node array, never a second walk.
    assert "deserializeNodes(bytes)" in body
    assert "nodes[0]" in body
