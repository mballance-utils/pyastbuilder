'''
Unit tests for gen-cpp's -refdir: a set naming the types of another set
(a reference set) that is generated separately, in its own namespace.

The reference set's types must be named with that namespace, included from
that set's include tree, and never declared or generated in the local one.
'''
import os
import re
import shutil
import subprocess
import tempfile

import pytest

from astbuilder.__main__ import getparser

_SEM = """
classes:
- SemNode:
    data:
    - id:
        type: int32_t
- Class:
    super: SemNode
    data:
    - name:
        type: string
enums:
- Kind:
  - A
  - B
structs:
- Loc:
    data:
    - line:
        type: int32_t
"""

_FACET = """
classes:
- Facet:
    data:
    - cls:
        type: P<sem::Class>
        visit: false
"""

# Every place a reference type may appear: P/UP/SP, a list and a map of
# pointers, an enum and a struct, and the namespace written out in full.
_FACET_ALL = """
classes:
- Facet:
    data:
    - cls:
        type: P<sem::Class>
        visit: false
    - full:
        type: P<svcheck::sem::SemNode>
    - owned:
        type: UP<sem::Class>
        visit: false
    - shared:
        type: SP<sem::Class>
        visit: false
    - all:
        type: list<P<sem::Class>>
    - byname:
        type: map<string,P<sem::Class>>
    - kind:
        type: sem::Kind
    - loc:
        type: sem::Loc
    - kids:
        type: list<UP<Facet>>
"""


def _write(d, name, text):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w") as f:
        f.write(text)


def _run(argv):
    args = getparser().parse_args(argv)
    args.func(args)


def _gen_facet(tmp, facet=_FACET):
    """Writes the two sets under `tmp`; generates facet into tmp/out/facet"""
    _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
    _write(os.path.join(tmp, "facet"), "f.yaml", facet)
    out = os.path.join(tmp, "out", "facet")
    _run(["gen-cpp",
          "-astdir", os.path.join(tmp, "facet"),
          "-o", out,
          "-namespace", "svcheck::facet",
          "-name", "facet",
          "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])
    return out


def _read_all(d):
    ret = {}
    for root, _, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            with open(p) as fp:
                ret[os.path.relpath(p, d)] = fp.read()
    return ret


def test_reference_type_names_and_includes():
    with tempfile.TemporaryDirectory() as tmp:
        out = _gen_facet(tmp)
        files = _read_all(out)
        ih = files[os.path.join("include", "svcheck", "facet", "IFacet.h")]
        h = files["Facet.h"]

        assert "svcheck::sem::IClass *getCls()" in ih
        assert "svcheck::sem::IClass * m_cls;" in h
        assert '#include "svcheck/sem/IClass.h"' in ih

        # Nothing of the reference set is declared or generated locally
        for name, text in files.items():
            assert not re.search(r"\bclass IClass\b", text), name
            assert "visitClass" not in text, name
        assert not any(os.path.basename(f) in ("IClass.h", "Class.h") for f in files)


def test_reference_types_everywhere():
    with tempfile.TemporaryDirectory() as tmp:
        out = _gen_facet(tmp, _FACET_ALL)
        ih = _read_all(out)[os.path.join("include", "svcheck", "facet", "IFacet.h")]
        for inc in ("IClass.h", "ISemNode.h", "Kind.h", "Loc.h"):
            assert '#include "svcheck/sem/%s"' % inc in ih
        assert "svcheck::sem::ISemNode *getFull()" in ih
        assert "svcheck::sem::IClass *getOwned()" in ih
        assert "std::shared_ptr<svcheck::sem::IClass> getShared()" in ih
        assert "std::vector<svcheck::sem::IClass *>" in ih
        assert "std::unordered_map<std::string,svcheck::sem::IClass *>" in ih
        assert "svcheck::sem::Kind getKind()" in ih
        assert "const svcheck::sem::Loc &getLoc()" in ih


@pytest.mark.parametrize("ty,msg", [
    ("P<sem::Nope>", "sem::Nope is not declared in reference set svcheck::sem"),
    ("P<other::Class>", "no reference set (-refdir) for namespace other"),
    ("UP<sem::Class>", "an owned child from a reference set is not supported"),
    ("list<UP<sem::Class>>", "an owned child from a reference set is not supported"),
])
def test_reference_errors(ty, msg):
    facet = "classes:\n- Facet:\n    data:\n    - x:\n        type: %s\n" % ty
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(Exception, match=re.escape(msg)):
            _gen_facet(tmp, facet)


def test_reference_super_unsupported():
    facet = "classes:\n- Facet:\n    super: sem::Class\n"
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(Exception, match="super class from a reference set"):
            _gen_facet(tmp, facet)


def test_unqualified_name_stays_local():
    facet = "classes:\n- Facet:\n    data:\n    - x:\n        type: P<Class>\n"
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(Exception, match="user-defined type Class is not declared"):
            _gen_facet(tmp, facet)


@pytest.mark.parametrize("cmd,extra", [
    ("gen-reflect", ["-namespace", "svcheck::facet"]),
    ("gen-pyext", []),
])
def test_refdir_rejected_elsewhere(cmd, extra):
    with tempfile.TemporaryDirectory() as tmp:
        _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
        _write(os.path.join(tmp, "facet"), "f.yaml", _FACET)
        with pytest.raises(Exception, match="-refdir is not supported by %s yet" % cmd):
            _run([cmd, "-astdir", os.path.join(tmp, "facet"),
                  "-o", os.path.join(tmp, "out")] + extra +
                 ["-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not available")
def test_reference_compiles():
    with tempfile.TemporaryDirectory() as tmp:
        facet = _gen_facet(tmp, _FACET_ALL)
        sem = os.path.join(tmp, "out", "sem")
        _run(["gen-cpp",
              "-astdir", os.path.join(tmp, "sem"),
              "-o", sem,
              "-namespace", "svcheck::sem",
              "-name", "sem"])

        main = os.path.join(tmp, "main.cpp")
        with open(main, "w") as f:
            f.write('#include "svcheck/facet/IFacet.h"\n')
            f.write('#include "svcheck/facet/IFactory.h"\n')
            f.write('#include "svcheck/facet/impl/VisitorBase.h"\n')

        incs = ["-I" + os.path.join(sem, "include"),
                "-I" + os.path.join(facet, "include"),
                "-I" + facet]
        for src in (main,
                    os.path.join(facet, "Facet.cpp"),
                    os.path.join(facet, "Factory.cpp")):
            r = subprocess.run(
                ["g++", "-std=c++17", "-fsyntax-only"] + incs + [src],
                capture_output=True, text=True)
            assert r.returncode == 0, "%s:\n%s" % (src, r.stderr)
