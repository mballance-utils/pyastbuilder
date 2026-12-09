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
        Linker().link(ref)

        for e in ref.classes + ref.structs + ref.enums + ref.flags:
            e.ref_ns = ns
        refs[ns] = ref

    return refs


def check_no_refdir(args, cmd):
    """Rejects -refdir for the generators that do not support it yet"""
    if getattr(args, "refdir", None):
        raise Exception("-refdir is not supported by %s yet" % cmd)
