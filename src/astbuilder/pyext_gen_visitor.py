'''
Created on Mar 23, 2021

@author: mballance
'''
from astbuilder.ast_enum import AstEnum
from astbuilder.ast_flags import AstFlags
from astbuilder.cpp_gen_ns import CppGenNS
from astbuilder.visitor import Visitor


class PyExtGenVisitor(Visitor):
    
    def __init__(self,
                 name,
                 namespace,
                 target_pkg,
                 decl_pxd,
                 pxd,
                 pyx,
                 pyi,
                 cpp,
                 hpp):
        self.name = name
        self.namespace = namespace
        self.target_pkg = target_pkg
        self.decl_pxd = decl_pxd
        self.pxd = pxd
        self.pyx = pyx
        self.pyi = pyi
        self.cpp = cpp
        self.hpp = hpp

    def gen(self, ast):
        # Generate a C++ class with 
        # - Holds a handle to a cdef proxy class
        # - py_prefixed visitor methods to be called from Python
        # - un-prefixed visitor methods to be called from C++
        #
        # Generate an import class that mirrors the base visitor
        # Generate an import class in decl_pxd that mirrors this class
        #
        # Generate a cdef class in pyx with just 
        
        self.gen_visitor_imp(ast)
        self.gen_base_visitor(ast)
#        self.gen_user_visitor(ast)
        self.gen_py_base_visitor(ast)
        
        pass
    
    def gen_visitor_imp(self, ast):
        """Generate the decl_pxd view of the base visitor"""

        # Define the AST VisitorBase class
        if self.namespace is not None:
            self.decl_pxd.println("cdef extern from '%s' namespace '%s':" % (
                CppGenNS.incpath(self.namespace, "impl/VisitorBase.h"), self.namespace))
        else:
            self.decl_pxd.println("cdef extern from '%s.h':" % "VisitorBase")
            
        self.decl_pxd.inc_indent()
        self.decl_pxd.println("cpdef cppclass %s:" % "VisitorBase")
        self.decl_pxd.inc_indent()
        for c in ast.classes:
            self.decl_pxd.println("void visit%s(I%sP i)" % (c.name, c.name))
        self.decl_pxd.dec_indent()
        self.decl_pxd.dec_indent()
        
        if self.namespace is not None:
            self.decl_pxd.println("cdef extern from 'PyBaseVisitor.h' namespace '%s':" % self.namespace)
        else:
            self.decl_pxd.println("cdef extern from '%s.h':" % "PyBaseVisitor")
            
        self.decl_pxd.inc_indent()
        self.decl_pxd.println("cpdef cppclass %s(%s):" % ("PyBaseVisitor", "VisitorBase"))
        self.decl_pxd.inc_indent()
        self.decl_pxd.println("PyBaseVisitor(cpy_ref.PyObject *)")

        for c in ast.rootClasses():
            # Python-callable visitor method to traverse through the base type
            self.decl_pxd.println("void py_accept%s(I%s *i) except +" % (c.name, c.name))

        for c in ast.classes:
            self.decl_pxd.println("void py_visit%sBase(I%s *i) except +" % (c.name, c.name))
        self.decl_pxd.dec_indent()
        self.decl_pxd.dec_indent()
        
    def gen_base_visitor(self, ast):
        """Generates cdef class"""
        
        self.pxd.println("cdef class VisitorBase(object):")
        self.pxd.inc_indent()
        
        self.pyx.println("cdef class VisitorBase(object):")
        self.pyx.inc_indent()
        
        self.pxd.println("cdef %s_decl.PyBaseVisitor *_hndl" % self.name)
        self.pxd.println("cdef bool                  _owned")
        # What the nodes it is handed keep alive: set by accept() from the
        # node the walk starts at.
        self.pxd.println("cdef object                _owner")
        
        self.pyx.println("def __cinit__(self):")
        self.pyx.inc_indent()
        self.pyx.println("self._hndl = new %s_decl.PyBaseVisitor(<cpy_ref.PyObject*>self)" %
                         (self.name,))
        self.pyx.dec_indent()


        
        for c in ast.classes:
            self.pxd.println("cpdef void visit%s(self, %s i)" % (c.name, c.name))
            
            self.pyx.println("cpdef void visit%s(self, %s i):" % (c.name, c.name))
            self.pyx.inc_indent()
            self.pyx.println("self._hndl.py_visit%sBase(dynamic_cast[%s_decl.I%sP](i._hndl));" % 
                             (c.name, self.name, c.name))
            self.pyx.dec_indent()
        self.pyx.dec_indent()
        self.pxd.dec_indent()

    def gen_user_visitor(self, ast):
        """Generates Python class that user can extend"""
        
        self.pyx.println("cdef class Visitor(VisitorBase):")
        self.pyx.inc_indent()
        
#        self.pyx.println("def __init__(self):")
#        self.pyx.inc_indent()
#        self.pyx.println("pass")
#        self.pyx.dec_indent()

        for c in ast.classes:
            self.pyx.println("def visit%s(self, i : %s):" % (c.name, c.name))
            self.pyx.inc_indent()
            self.pyx.println("super().visit%s(i)" % c.name)
            self.pyx.dec_indent()

        self.pyx.dec_indent()

    def gen_py_base_visitor(self, ast):
        self.hpp.println("#pragma once")

        self.hpp.println("#include \"%s\"" % CppGenNS.incpath(self.namespace, "impl/VisitorBase.h"))

        print("TARGET_PKG: %s" % self.target_pkg)        
        self.hpp.println("#include <Python.h>")
        self.cpp.println("#include \"PyBaseVisitor.h\"")
        # For nested packages like "zuspec.fe.pss.ast", use the last component "ast"
        pkg_elems = self.target_pkg.split(".")
        module_name = pkg_elems[-1]
        self.cpp.println("#include \"%s_api.h\"" % module_name)
        

        CppGenNS.enter(self.namespace, self.hpp)        
        CppGenNS.enter(self.namespace, self.cpp)

        # Thrown by visitX when the Python override raised. The Python error
        # indicator stays set; Cython's `except +` translation sees it and
        # re-raises the original exception rather than a RuntimeError.
        self.hpp.println("struct PyErrAlreadySet {};")
        self.hpp.println()
       
        # Constructor 
        self.hpp.println("class PyBaseVisitor : public VisitorBase {")
        self.hpp.println("public:")
        self.hpp.inc_indent()
        self.hpp.println("PyBaseVisitor(PyObject *proxy);")
        
        self.cpp.println("PyBaseVisitor::PyBaseVisitor(PyObject *proxy) : m_proxy(proxy) {")
        self.cpp.inc_indent()
        self.cpp.println("import_%s();" % self.target_pkg.replace('.','__'))
        self.cpp.println("Py_XINCREF(m_proxy);")
        self.cpp.dec_indent()
        self.cpp.println("}")
        
        # Destructor 
        self.hpp.println("virtual ~PyBaseVisitor();")
        self.hpp.dec_indent()
        
        self.cpp.println("PyBaseVisitor::~PyBaseVisitor() {")
        self.cpp.inc_indent()
        self.cpp.println("Py_XDECREF(m_proxy);")
        self.cpp.dec_indent()
        self.cpp.println("}")
        
        self.hpp.println("private:")
        self.hpp.inc_indent()
        self.hpp.println("PyObject *m_proxy;")
        
        self.decl_pxd.inc_indent()
        self.hpp.println("public:")
        self.decl_pxd.inc_indent()

        # First, create entrypoints for root types
        for c in ast.rootClasses():
            # Python-callable visitor method to traverse through the base type
            self.hpp.println("void py_accept%s(I%s *i);" % (c.name, c.name))
            self.cpp.println("void PyBaseVisitor::py_accept%s(I%s *i) {" % (c.name, c.name))
            self.cpp.inc_indent()
            self.cpp.println("i->accept(this);")
            self.cpp.dec_indent()
            self.cpp.println("}")

        for c in ast.classes:

            # C++-callable visitor method            
            self.hpp.println("virtual void visit%s(I%s *i) override;" % (c.name, c.name))
            self.cpp.println("void PyBaseVisitor::visit%s(I%s *i) {" % (c.name, c.name))
            self.cpp.inc_indent()
            # A NULL result means the Python override raised. Unwind the C++
            # traversal so that no further callbacks run; the entry point
            # (accept / py_visitXBase, declared `except +`) re-raises it.
            self.cpp.println("PyObject *ret = %s_call_visit%s(m_proxy, i);" % (self.name, c.name))
            self.cpp.println("if (!ret) {")
            self.cpp.inc_indent()
            self.cpp.println("throw PyErrAlreadySet();")
            self.cpp.dec_indent()
            self.cpp.println("}")
            self.cpp.println("Py_DECREF(ret);")
            self.cpp.dec_indent()
            self.cpp.println("}")

            # Python-callable visitor method to traverse through the base type
            self.hpp.println("void py_visit%sBase(I%s *i);" % (c.name, c.name))
            self.cpp.println("void PyBaseVisitor::py_visit%sBase(I%s *i) {" % (c.name, c.name))
            self.cpp.inc_indent()
            self.cpp.println("VisitorBase::visit%s(i);" % c.name)
            self.cpp.dec_indent()
            self.cpp.println("}")

            
            self.pyx.println("cdef public api %s_call_visit%s(object self, %s_decl.I%s *i) with gil:" % 
                             (self.name, c.name, self.name, c.name))
            self.pyx.inc_indent()
            self.pyx.println("cdef %s n = %s.mk(i, False)" % (c.name, c.name))
            self.pyx.println("n._owner = (<VisitorBase>self)._owner")
            self.pyx.println("self.visit%s(n)" % c.name)
            self.pyx.dec_indent()
            
        self.decl_pxd.dec_indent()
        self.decl_pxd.dec_indent()

        self.hpp.dec_indent()
        self.hpp.println("};")

        CppGenNS.leave(self.namespace, self.hpp)
        CppGenNS.leave(self.namespace, self.cpp)
        
    def visitAstEnum(self, e:AstEnum):
        pass
        
        

