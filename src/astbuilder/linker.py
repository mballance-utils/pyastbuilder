'''
Created on Sep 13, 2020

@author: ballance
'''
from astbuilder.visitor import Visitor
from astbuilder.ast_ref import AstRef
from astbuilder.ast_class import AstClass
from toposort import toposort, toposort_flatten

#>>> list(toposort({2: {11},
#...                9: {11, 8, 10},
#...                10: {11, 3},
#...                11: {7, 5},
#...                8: {7, 3},
#...               }))
#[{3, 5, 7}, {8, 11}, {2, 10}, {9}]

class Linker(Visitor):
    
    def __init__(self):
        self.active_class = None
        self.ast = None
        self.phase = 0
    
    def link(self, ast):
        self.ast = ast
        
        self.phase = 0
        ast.accept(self)
        
        self.phase = 1
        ast.accept(self)
        
        # Now, sort classes in dependency order
        for i,c in enumerate(self.ast.classes):
            c.index = i
            
        sort_d = {}
        for i,c in enumerate(self.ast.classes):
            d = set()
            if c.super is not None and c.super.target.ref_ns is None:
                # A reference set's super class is generated elsewhere
                d.add(c.super.target.index)
            sort_d[i] = d
            
        sort_order = list(toposort(sort_d))

        classes = []        
        for o in sort_order:
            for i in o:
                classes.append(ast.classes[i])
                
        ast.classes = classes

        
    def visitAstClass(self, c):
        self.active_class = c
        Visitor.visitAstClass(self, c)

    def visitAstStruct(self, s):
        self.active_class = s
        Visitor.visitAstStruct(self, s)
        
    def visitTypeUserDef(self, t):
        # Resolve the target on *every* reference.
        #
        # This used to sit inside the `deps` guard below, so only a class's
        # first reference to a given type was resolved: a second field of the
        # same user-defined type kept target=None, and the generators that
        # dereference it (pyext_accessor_gen.visitTypeUserDef) died with an
        # AttributeError far from the cause.  The guard belongs to `deps`,
        # which exists to emit each include once -- it was never about the
        # target.
        if "::" in t.name:
            target = self.resolve_ref(t.name)
        else:
            target = Linker.find_type(self.ast, t.name)
            if target is None:
                raise Exception("user-defined type " + t.name + " is not declared")

        if (target.ref_ns is not None and t is getattr(self.active_class, "super", None)
                and not isinstance(target, AstClass)):
            raise Exception(
                "class %s: super class %s is not a class" % (
                    self.active_class.name, t.name))

        t.target = target

        if not t.name in self.active_class.deps.keys():
            self.active_class.deps[t.name] = AstRef(target)

    @staticmethod
    def find_type(ast, name):
        """The class, struct, enum or flags `name` declared in `ast`, or None"""
        for m in (ast.class_m, ast.struct_m, ast.enum_m, ast.flags_m):
            if name in m.keys():
                return m[name]
        return None

    def resolve_ref(self, name):
        """
        Resolves a qualified name against the reference sets (-refdir).

        The prefix is either the reference set's full C++ namespace
        (svcheck::sem::Class) or its last component (sem::Class).
        """
        prefix = name[:name.rfind("::")]
        base = name[name.rfind("::")+2:]

        ref = None
        ref_ns = None
        if prefix in self.ast.refs.keys():
            ref_ns = prefix
            ref = self.ast.refs[prefix]
        else:
            for ns,r in self.ast.refs.items():
                if ns.split("::")[-1] == prefix:
                    ref_ns = ns
                    ref = r
                    break

        if ref is None:
            raise Exception(
                "user-defined type %s: no reference set (-refdir) for namespace %s" % (
                    name, prefix))

        target = Linker.find_type(ref, base)
        if target is None:
            raise Exception(
                "user-defined type %s is not declared in reference set %s" % (
                    name, ref_ns))
        return target

        