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


_TOY_SUPER = """
classes:
- Tag:
    super: facet::Facet
    data:
    - label:
        type: string
- SubTag:
    super: Tag
    data:
    - n:
        type: int32_t
"""

# facet's Facet with a constructor parameter, so the derived classes pass it on
_FACET_CTOR = """
classes:
- Facet:
    data:
    - key:
        type: string
"""


def _gen_toy(tmp, toy=_TOY_SUPER, facet=_FACET_CTOR):
    """sem, facet (naming sem) and toy (deriving from facet); generates all three"""
    _gen_facet(tmp, facet)
    _run(["gen-cpp", "-astdir", os.path.join(tmp, "sem"),
          "-o", os.path.join(tmp, "out", "sem"),
          "-namespace", "svcheck::sem", "-name", "sem"])
    _write(os.path.join(tmp, "toy"), "t.yaml", toy)
    out = os.path.join(tmp, "out", "toy")
    refs = ["-refdir", "svcheck::sem=" + os.path.join(tmp, "sem"),
            "-refdir", "svcheck::facet=" + os.path.join(tmp, "facet")]
    _run(["gen-cpp", "-astdir", os.path.join(tmp, "toy"), "-o", out,
          "-namespace", "svcheck::toy", "-name", "toy"] + refs)
    _run(["gen-reflect", "-astdir", os.path.join(tmp, "toy"),
          "-o", os.path.join(tmp, "refl"), "-namespace", "svcheck::toy"] + refs)
    return out


def test_reference_super():
    with tempfile.TemporaryDirectory() as tmp:
        out = _gen_toy(tmp)
        files = _read_all(out)
        ih = files[os.path.join("include", "svcheck", "toy", "ITag.h")]
        h = files["Tag.h"]
        assert '#include "svcheck/facet/IFacet.h"' in ih
        assert "class ITag : public virtual svcheck::facet::IFacet" in ih
        assert "public svcheck::facet::Facet" in h
        assert "accept(svcheck::facet::IVisitor *v) override" in h
        assert "v->visitFacet(this)" in h
        # SubTag's fallback is still facet's class; its constructor passes key on
        sh = files["SubTag.h"]
        assert "lv->visitSubTag(this)" in sh and "v->visitFacet(this)" in sh
        vb = files[os.path.join("include", "svcheck", "toy", "impl", "VisitorBase.h")]
        assert "visitFacet" not in vb
        with open(os.path.join(tmp, "refl", "Reflect.cpp")) as f:
            refl = f.read()
        assert '"svcheck::facet::Facet", upcast_Tag}' in refl
        assert "nullptr, upcast_SubTag}" in refl
        assert "static_cast<svcheck::facet::IFacet *>(static_cast<ISubTag *>(p))" in refl


def test_reference_super_not_a_class():
    toy = "classes:\n- Tag:\n    super: sem::Loc\n"
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(Exception, match="super class sem::Loc is not a class"):
            _gen_facet(tmp, toy)


def test_pyext_reference_super_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
        _write(os.path.join(tmp, "facet"), "f.yaml", "classes:\n- Facet:\n    super: sem::Class\n")
        with pytest.raises(Exception, match="a super class from reference set svcheck::sem"):
            _run(["gen-pyext", "-astdir", os.path.join(tmp, "facet"),
                  "-o", os.path.join(tmp, "out"), "-name", "facet",
                  "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not available")
def test_reference_super_compiles():
    with tempfile.TemporaryDirectory() as tmp:
        toy = _gen_toy(tmp)
        facet = os.path.join(tmp, "out", "facet")
        sem = os.path.join(tmp, "out", "sem")
        main = os.path.join(tmp, "main.cpp")
        with open(main, "w") as f:
            f.write("""
#include "svcheck/toy/IFactory.h"
#include "svcheck/toy/impl/VisitorBase.h"
#include "svcheck/facet/impl/VisitorBase.h"
#include "SubTag.h"
using namespace svcheck;
struct Both : public virtual facet::VisitorBase, public virtual toy::VisitorBase {
    int n = 0;
    void visitSubTag(toy::ISubTag *) override { n = 2; }
};
struct FacetOnly : public virtual facet::VisitorBase {
    int n = 0;
    void visitFacet(facet::IFacet *) override { n = 1; }
};
int main() {
    toy::SubTag t("k", "l", 3);
    facet::IFacet *f = &t;
    Both b; f->accept(&b);
    FacetOnly o; f->accept(&o);
    return (b.n == 2 && o.n == 1 && f->getKey() == "k") ? 0 : 1;
}
""")
        incs = ["-I" + os.path.join(d, "include") for d in (sem, facet, toy)]
        incs += ["-I" + toy, "-I" + facet]
        srcs = [main, os.path.join(toy, "Tag.cpp"), os.path.join(toy, "SubTag.cpp"),
                os.path.join(toy, "Factory.cpp"),
                os.path.join(facet, "Facet.cpp")]
        exe = os.path.join(tmp, "a.out")
        r = subprocess.run(["g++", "-std=c++17", "-o", exe] + incs + srcs,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert subprocess.run([exe]).returncode == 0
        refl = os.path.join(tmp, "refl", "Reflect.cpp")
        r = subprocess.run(["g++", "-std=c++17", "-fsyntax-only"] + incs + [refl],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        with open(os.path.join(tmp, "refl", "Reflect.h")) as f:
            rh = f.read()
        assert '#include "svcheck/facet/IFacet.h"' in rh
        assert "Node classify(svcheck::facet::IFacet *n);" in rh
        assert "svcheck::facet::IFacet *asFacet(const Node &n);" in rh
        r = subprocess.run(["g++", "-std=c++17", "-fsyntax-only"] + incs
                           + [os.path.join(tmp, "refl", "Reflect.h")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_reference_set_names_another():
    # A third set naming facet's types, where facet itself names sem's
    toy = "classes:\n- Toy:\n    data:\n    - f:\n        type: P<facet::Facet>\n        visit: false\n"
    with tempfile.TemporaryDirectory() as tmp:
        _gen_facet(tmp)
        _write(os.path.join(tmp, "toy"), "t.yaml", toy)
        out = os.path.join(tmp, "out", "toy")
        _run(["gen-cpp",
              "-astdir", os.path.join(tmp, "toy"),
              "-o", out,
              "-namespace", "svcheck::toy",
              "-name", "toy",
              "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem"),
              "-refdir", "svcheck::facet=" + os.path.join(tmp, "facet")])
        ih = _read_all(out)[os.path.join("include", "svcheck", "toy", "IToy.h")]
        assert "svcheck::facet::IFacet *getF()" in ih


def test_unqualified_name_stays_local():
    facet = "classes:\n- Facet:\n    data:\n    - x:\n        type: P<Class>\n"
    with tempfile.TemporaryDirectory() as tmp:
        with pytest.raises(Exception, match="user-defined type Class is not declared"):
            _gen_facet(tmp, facet)


def _gen_reflect(tmp, out):
    _run(["gen-reflect", "-astdir", os.path.join(tmp, "facet"), "-o", out,
          "-namespace", "svcheck::facet",
          "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])
    with open(os.path.join(out, "Reflect.cpp")) as f:
        return f.read()


def test_reflect_reference_fields():
    # A reference field carries "NS::Name" and that set's index; its node is
    # left for the host to classify (refNode, as the set's root interface)
    with tempfile.TemporaryDirectory() as tmp:
        _gen_facet(tmp, _FACET_ALL)
        src = _gen_reflect(tmp, os.path.join(tmp, "refl"))
        assert '{"cls", 1, FieldType::Node, FieldType::Bool, 2, false, get_Facet_cls, ' \
            'nullptr, nullptr, "svcheck::sem::Class"},' in src
        assert '{"full", 1, FieldType::Node, FieldType::Bool, 1, false, get_Facet_full, ' \
            'nullptr, nullptr, "svcheck::sem::SemNode"},' in src
        assert '"all", 1, FieldType::List, FieldType::Node, 2, false, nullptr, ' \
            'size_Facet_all, at_Facet_all, "svcheck::sem::Class"},' in src
        assert '{"kind", 1, FieldType::Enum, FieldType::Bool, 0, false, get_Facet_kind, ' \
            'nullptr, nullptr, "svcheck::sem::Kind"},' in src
        assert '{"loc", 1, FieldType::Struct, FieldType::Bool, 0, false, get_Facet_loc, ' \
            'nullptr, nullptr, "svcheck::sem::Loc"},' in src
        # A local field has no ref
        assert '{"kids", 1, FieldType::List, FieldType::Node, 1, true, nullptr, ' \
            'size_Facet_kids, at_Facet_kids},' in src
        assert "Value::ofNode(refNode(static_cast<svcheck::sem::ISemNode *>(n->getCls())));" in src
        assert "refNode(static_cast<svcheck::sem::ISemNode *>(n->getAll()[i]))" in src
        assert "Value::ofEnum(static_cast<int64_t>(n->getKind()), 0)" in src


def test_reflect_without_refdir_has_no_ref_helper():
    with tempfile.TemporaryDirectory() as tmp:
        _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
        out = os.path.join(tmp, "refl")
        _run(["gen-reflect", "-astdir", os.path.join(tmp, "sem"), "-o", out,
              "-namespace", "svcheck::sem"])
        with open(os.path.join(out, "Reflect.cpp")) as f:
            src = f.read()
        assert "refNode" not in src
        assert '{"name", 2, FieldType::String, FieldType::Bool, 0, false, get_Class_name, ' \
            'nullptr, nullptr},' in src


_FACET_PY = """
classes:
- Facet:
    data:
    - key:
        type: string
    - cls:
        type: P<sem::Class>
        visit: false
        is_ctor: false
    - all:
        type: list<P<sem::Class>>
"""


def test_pyext_omits_reference_fields():
    with tempfile.TemporaryDirectory() as tmp:
        _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
        _write(os.path.join(tmp, "facet"), "f.yaml", _FACET_PY)
        out = os.path.join(tmp, "out")
        _run(["gen-pyext", "-astdir", os.path.join(tmp, "facet"), "-o", out,
              "-namespace", "svcheck::facet", "-name", "facet",
              "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])
        gen = _read_all(out)
        text = "".join(gen.values())
        assert "getKey" in text
        assert "getCls" not in text and "getAll" not in text


@pytest.mark.parametrize("facet,msg", [
    (_FACET, "Facet.cls: a constructor parameter typed in reference set svcheck::sem"),
    ("""
structs:
- S:
    data:
    - k:
        type: sem::Kind
""", "struct S.k: a member typed in reference set svcheck::sem"),
])
def test_pyext_reference_rejected(facet, msg):
    with tempfile.TemporaryDirectory() as tmp:
        _write(os.path.join(tmp, "sem"), "m.yaml", _SEM)
        _write(os.path.join(tmp, "facet"), "f.yaml", facet)
        with pytest.raises(Exception, match=msg):
            _run(["gen-pyext", "-astdir", os.path.join(tmp, "facet"),
                  "-o", os.path.join(tmp, "out"), "-name", "facet",
                  "-refdir", "svcheck::sem=" + os.path.join(tmp, "sem")])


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
        refl = os.path.join(tmp, "refl")
        _gen_reflect(tmp, refl)
        for src in (main,
                    os.path.join(facet, "Facet.cpp"),
                    os.path.join(facet, "Factory.cpp"),
                    os.path.join(refl, "Reflect.cpp")):
            r = subprocess.run(
                ["g++", "-std=c++17", "-fsyntax-only"] + incs + [src],
                capture_output=True, text=True)
            assert r.returncode == 0, "%s:\n%s" % (src, r.stderr)
