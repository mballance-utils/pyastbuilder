'''
Created on Mar 26, 2021

@author: mballance
'''
import os


def find_yaml_files(path):
    ret = []
    if not os.path.isdir(path):
        raise Exception("Directory " + path + " doesn't exist")
    for f in os.listdir(path):
        if os.path.splitext(f)[1] == ".yaml":
            ret.append(os.path.join(path, f))
    return ret


def parse_refdirs(refdirs):
    """
    Parses and links the reference sets named by -refdir NS=DIR options.

    A reference set is an AST generated separately, in C++ namespace NS, whose
    classes/structs/enums/flags the set being generated may name (as
    `<last NS component>::Name` or `NS::Name`) without generating them.
    Returns a dict NS -> linked Ast; every entity of a reference set has its
    `ref_ns` set to NS.
    """
    # Imported here: the parser and linker are not otherwise needed by util
    from astbuilder.ast import Ast
    from astbuilder.linker import Linker
    from astbuilder.parser import Parser

    refs = {}
    if refdirs is None:
        return refs

    for spec in refdirs:
        if "=" not in spec:
            raise Exception("-refdir %s: expected NS=DIR" % spec)
        ns, d = spec.split("=", 1)
        ns = ns.strip()
        if ns == "" or d == "":
            raise Exception("-refdir %s: expected NS=DIR" % spec)
        if ns in refs.keys():
            raise Exception("-refdir: namespace %s given more than once" % ns)

        ref = Ast()
        for file in find_yaml_files(d):
            with open(file) as f:
                ref = Parser(ref).parse(f)
        refs[ns] = ref

    # A reference set may itself name another one (facet::X naming sem::Y):
    # each is linked against the others, after all are parsed, and its
    # entities are marked as from a reference set after all are linked.
    for ns, ref in refs.items():
        ref.refs = {o: r for o, r in refs.items() if o != ns}
        Linker().link(ref)
    for ns, ref in refs.items():
        for e in ref.classes + ref.structs + ref.enums + ref.flags:
            e.ref_ns = ns

    return refs


def ref_ns_of(t):
    """The reference-set namespace of the entity type `t` (or its list
    element, map key or value, or pointee) names; None for a local or scalar
    type."""
    from astbuilder.type_list import TypeList
    from astbuilder.type_map import TypeMap
    from astbuilder.type_pointer import TypePointer
    from astbuilder.type_userdef import TypeUserDef
    if isinstance(t, TypeMap):
        return ref_ns_of(t.vt) or ref_ns_of(t.kt)
    if isinstance(t, TypeList):
        t = t.t
    if isinstance(t, TypePointer):
        t = t.t
    if isinstance(t, TypeUserDef) and t.target is not None:
        return t.target.ref_ns
    return None


def check_pyext_refs(ast):
    """
    gen-pyext omits a field typed in a reference set (no Python accessor: the
    node is read through the other set's module or the reflection tables). It
    cannot omit a constructor parameter or a struct member, so rejects those.
    """
    for c in ast.classes:
        if c.super is not None and c.super.target.ref_ns is not None:
            raise Exception("gen-pyext: class %s: a super class from reference set %s "
                "is not supported" % (c.name, c.super.target.ref_ns))
        for d in c.data:
            if d.is_ctor and ref_ns_of(d.t) is not None:
                raise Exception("gen-pyext: %s.%s: a constructor parameter typed in "
                    "reference set %s is not supported (give it is_ctor: false)" % (c.name, d.name, ref_ns_of(d.t)))
    for s in ast.structs:
        for d in s.data:
            if ref_ns_of(d.t) is not None:
                raise Exception("gen-pyext: struct %s.%s: a member typed in reference "
                    "set %s is not supported" % (s.name, d.name, ref_ns_of(d.t)))


def check_no_refdir(args, cmd):
    """Rejects -refdir for the generators that do not support it yet"""
    if getattr(args, "refdir", None):
        raise Exception("-refdir is not supported by %s yet" % cmd)
