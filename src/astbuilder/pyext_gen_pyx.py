'''
Created on Mar 22, 2021

@author: mballance
'''
import itertools

from astbuilder.ast_class import AstClass
from astbuilder.ast_data import AstData
from astbuilder.cpp_gen_ns import CppGenNS
from astbuilder.outstream import OutStream
from astbuilder.pyext_accessor_gen import PyExtAccessorGen
from astbuilder.pyext_gen_ptrdefs import PyExtGenPtrDef
from astbuilder.pyext_type_name_gen import PyExtTypeNameGen
from astbuilder.type_pointer import TypePointer
from astbuilder.type_userdef import TypeUserDef
from astbuilder.visitor import Visitor
from astbuilder.pyext_gen_params import PyExtGenParams
from astbuilder.pyext_gen_utils import PyExtGenUtils
from astbuilder import naming
from astbuilder.cmds.util import ref_ns_of


class PyExtGenPyx(Visitor):
    
    def __init__(self,
                 outdir,
                 name, 
                 namespace,
                 target_pkg,
                 decl_pxd,
                 pxd,
                 pyx,
                 pyi,
                 libname=None):
        self.outdir = outdir
        self.name = name
        # The shared library that exports <name>_getFactory: lib<libname>.so
        self.libname = name if libname is None else libname
        self.namespace = namespace
        self.target_pkg = target_pkg
        self.decl_pxd = decl_pxd
        self.pxd = pxd
        self.pyx = pyx
        self.pyi = pyi
        
    def gen(self, ast):
        self.ast = ast
        
        self.pyx.println("# cython: language_level=3")
        self.pxd.println("# cython: language_level=3")
        self.decl_pxd.println("# cython: language_level=3")
        
        self.gen_defs(self.decl_pxd)
        PyExtGenPtrDef(self.decl_pxd).gen(ast)
        self.gen_defs(self.pxd)
#        self.gen_defs(self.pyx)

        self.pyx.println("import ctypes")
        self.pyx.println("import os")
        self.pyx.println("import sys")
        self.pyx.println("from typing import List, Iterable")
        self.pyx.println("from libc.stdint cimport intptr_t")
        self.pyx.println("from cython.operator cimport dereference") #  as deref

        pkg_elems = self.target_pkg.split(".")
        if len(pkg_elems) > 1:
            # For nested packages like "zuspec.fe.pss.ast", generate:
            # from zuspec.fe.pss cimport ast_decl
            pkg_path = ".".join(pkg_elems[:-1])
            module_name = pkg_elems[-1]
            self.pxd.println("from %s cimport %s_decl" % (pkg_path, module_name))
            self.pyx.println("from %s cimport %s_decl" % (pkg_path, module_name))
        else:
            self.pxd.println("cimport %s_decl" % self.name)
            self.pyx.println("cimport %s_decl" % self.name)
        
        self.pyx.println("from enum import IntEnum")
        self.pyi.println("from enum import IntEnum")
        self.pyi.println("from typing import Dict, Generic, Iterator, List, Tuple, TypeVar")

        self.pyx.println()
        self.pyx.println("if sys.platform == 'darwin':")
        self.pyx.inc_indent()
        self.pyx.println("_libname = \"lib%s.dylib\"" % self.libname)
        self.pyx.dec_indent()
        self.pyx.println("elif sys.platform == 'win32':")
        self.pyx.inc_indent()
        self.pyx.println("_libname = \"%s.dll\"" % self.libname)
        self.pyx.dec_indent()
        self.pyx.println("else:")
        self.pyx.inc_indent()
        self.pyx.println("_libname = \"lib%s.so\"" % self.libname)
        self.pyx.dec_indent()

        self.pyx.println()
        PyExtGenUtils(self.pyx, self.pyi).gen()
        
        for e in ast.enums:
            if self.namespace is not None:
                self.decl_pxd.println("cdef extern from \"%s\" namespace \"%s\":" % (
                    CppGenNS.incpath(self.namespace, "%s.h"%e.name), self.namespace))
            else:
                self.decl_pxd.println("cdef extern from \"%s.h\":" % e.name)

            self.decl_pxd.inc_indent()
            self.decl_pxd.println("cdef enum %s:" % e.name)
            self.decl_pxd.inc_indent()

            self.pyx.println("class %s(IntEnum):" % e.name)
            self.pyx.inc_indent()
            
            self.pyi.println("class %s(IntEnum):" % e.name)
            self.pyi.inc_indent()
                        
            for i,v in enumerate(e.values):
                if self.namespace is not None:
                    self.decl_pxd.println("%s_%s \"%s\"" % (
                        e.name, v[0], self.namespace + "::" + e.name + "::" + v[0]))
                else:
                    self.decl_pxd.println("%s_%s \"%s\"" % (
                        e.name, v[0], e.name + "::" + v[0]))
                self.pyx.println("%s = %s_decl.%s.%s_%s" % (
                    v[0], self.name, e.name, e.name, v[0]))
                # The value the C++ enum gives it (gen_cpp: a value's number
                # is its position). `auto()` starts at 1, so every stub value
                # was off by one from the runtime.
                self.pyi.println("%s = %d" % (v[0], i))
            self.pyi.println()
                
            self.decl_pxd.dec_indent()                
            self.decl_pxd.dec_indent()                
            self.pyx.dec_indent()
            self.pyi.dec_indent()

        for e in ast.structs:
            if self.namespace is not None:
                self.decl_pxd.println("cdef extern from \"%s\" namespace \"%s\":" % (
                    CppGenNS.incpath(self.namespace, "%s.h"%e.name), self.namespace))
            else:
                self.decl_pxd.println("cdef extern from \"%s.h\":" % e.name)
            self.decl_pxd.inc_indent()
            self.decl_pxd.println("cdef cppclass %s:" % e.name)
            self.decl_pxd.inc_indent()
            for d in e.data:
                self.decl_pxd.println(
                    PyExtTypeNameGen(ns=self.name,compressed=True,is_ref=False,is_const=False).gen(d.t) + " %s" % d.name)
            if len(e.data) == 0:
                self.decl_pxd.println("pass")
            self.decl_pxd.dec_indent()
            self.decl_pxd.dec_indent()

            self.pxd.println("cdef class %s:" % e.name)
            self.pxd.inc_indent()
            self.pxd.println("cdef %s_decl.%s _val" % (self.name, e.name))
            self.pxd.println("@staticmethod")
            self.pxd.println("cdef %s wrap(const %s_decl.%s &v)" % (e.name, self.name, e.name))
            self.pxd.dec_indent()
            self.pxd.println()

            self.pyx.println("cdef class %s:" % e.name)
            self.pyx.inc_indent()
            for d in e.data:
                self.pyx.println("@property")
                self.pyx.println("def %s(self):" % d.name)
                self.pyx.inc_indent()
                self.pyx.println("return self._val.%s" % d.name)
                self.pyx.dec_indent()
            self.pyx.println("@staticmethod")
            self.pyx.println("cdef %s wrap(const %s_decl.%s &v):" % (e.name, self.name, e.name))
            self.pyx.inc_indent()
            self.pyx.println("ret = %s()" % e.name)
            self.pyx.println("ret._val = v")
            self.pyx.println("return ret")
            self.pyx.dec_indent()
            self.pyx.dec_indent()
            self.pyx.println()

            self.pyi.println("class %s:" % e.name)
            self.pyi.inc_indent()
            for d in e.data:
                self.pyi.println("%s: int" % d.name)
            if len(e.data) == 0:
                self.pyi.println("pass")
            self.pyi.dec_indent()
            self.pyi.println()

        for e in ast.flags:
            if self.namespace is not None:
                self.decl_pxd.println("cdef extern from \"%s\" namespace \"%s\":" % (
                    CppGenNS.incpath(self.namespace, "%s.h"%e.name), self.namespace))
            else:
                self.decl_pxd.println("cdef extern from \"%s.h\":" % e.name)

            self.decl_pxd.inc_indent()
            self.decl_pxd.println("cdef enum %s:" % e.name)
            self.decl_pxd.inc_indent()

            self.pyx.println("class %s(IntEnum):" % e.name)
            self.pyx.inc_indent()

            self.pyi.println("class %s(IntEnum):" % e.name)
            self.pyi.inc_indent()
                        
            for i,v in enumerate(e.values):
                if self.namespace is not None:
                    self.decl_pxd.println("%s_%s \"%s\"" % (
                        e.name, v, self.namespace + "::" + e.name + "::" + v))
                else:
                    self.decl_pxd.println("%s_%s \"%s\"" % (
                        e.name, v, e.name + "::" + v))
                self.pyx.println("%s = %s_decl.%s.%s_%s" % (
                    v, self.name, e.name, e.name, v))
                # gen_cpp gives flag i the bit (1 << i); `auto()` gave 1, 2, 3.
                self.pyi.println("%s = %d" % (v, 1 << i))
            self.pyi.println()
                
            self.decl_pxd.dec_indent()                
            self.decl_pxd.dec_indent()                
            self.pyx.dec_indent()
            self.pyi.dec_indent()

        self.gen_factory_decl()
        self.gen_factory()
        
        ast.accept(self)
        
    
    def gen_defs(self, out):
        out.println("from enum import IntEnum")
        out.println("from libcpp.cast cimport dynamic_cast")
        out.println("from libcpp.cast cimport reinterpret_cast")
        out.println("from libcpp.cast cimport static_cast")
        out.println("from libcpp.string cimport string as      std_string")
        out.println("from libcpp.map cimport map as            std_map")
        out.println("from libcpp.unordered_map cimport unordered_map as  std_unordered_map")
        out.println("from libcpp.memory cimport unique_ptr, shared_ptr")
        out.println("from libcpp.vector cimport vector as std_vector")
        out.println("from libcpp.utility cimport pair as  std_pair")
        out.println("from libcpp cimport bool as          bool")
        out.println("cimport cpython.ref as cpy_ref")
        out.println("from cython.operator cimport dereference") #  as deref
        out.println()

        if self.namespace is not None:
            out.println("cdef extern from \"%s\" namespace \"%s\":" % (
                CppGenNS.incpath(self.namespace, "impl/UP.h"), self.namespace))
        else:
            out.println("cdef extern from \"%s\":" %
                CppGenNS.incpath(self.namespace, "impl/UP.h"))
        out.inc_indent()
        out.println("cpdef cppclass UP[T](unique_ptr[T]):")
        out.inc_indent()
        out.println("UP()")
        out.println("UP(T *, bool)")
        out.println("T *get()")
        out.dec_indent()
        out.dec_indent()
              
        out.println()

        out.println("ctypedef char                 int8_t")
        out.println("ctypedef unsigned char        uint8_t")
        out.println("ctypedef short                int16_t")
        out.println("ctypedef unsigned short       uint16_t")
        out.println("ctypedef int                  int32_t")
        out.println("ctypedef unsigned int         uint32_t")
        out.println("ctypedef long long            int64_t")
        out.println("ctypedef unsigned long long   uint64_t")
        out.println()
        

    def gen_factory_decl(self):
        self.decl_pxd.println("ctypedef IFactory *IFactoryP")
        if self.namespace is not None:
            self.decl_pxd.println("cdef extern from \"%s\" namespace \"%s\":" % (
                CppGenNS.incpath(self.namespace, "IFactory.h"), self.namespace))
        else:
            self.decl_pxd.println("cdef extern from \"IFactory.h\":")
        self.decl_pxd.inc_indent()
        
        self.decl_pxd.println("cdef cppclass IFactory:")
        self.decl_pxd.inc_indent()
        for c in self.ast.classes:
            name = naming.cap(c.name)
            self.decl_pxd.println("I%s *mk%s(" % (c.name, name))
            self.decl_pxd.inc_indent(2)
            have_params = PyExtGenParams.gen_ctor_params(
                self.name, c, self.decl_pxd, is_pydecl=False, is_pytype=False, ins_self=False)
            if have_params:
                self.decl_pxd.write(")\n")
            else:
                self.decl_pxd.println(")")
            self.decl_pxd.dec_indent(2)

        self.decl_pxd.dec_indent()
        self.decl_pxd.dec_indent()
        
    def gen_factory(self):
        self.pyx.println("cdef Factory _inst = None")
        self.pxd.println("cdef class Factory(object):")
        self.pyx.println("cdef class Factory(object):")
        self.pyi.println("class Factory(object):")
        self.pxd.inc_indent()
        self.pyx.inc_indent()
        self.pyi.inc_indent()
        self.pxd.println("cdef %s_decl.IFactory *_hndl" % (self.name,))

        for c in self.ast.classes:
            name = naming.cap(c.name)
            self.pxd.write("%scpdef %s mk%s(" % (self.pxd.ind, c.name, name))
            PyExtGenParams.gen_ctor_params(
                self.name, c, self.pxd, is_pydecl=False, is_pytype=True, ins_self=True)
            self.pxd.write(")\n")
            self.pyi.write("%sdef mk%s(" % (self.pyi.ind, name))
            PyExtGenParams.gen_ctor_params_pyi(self.name, c, self.pyi)
            self.pyi.write(") -> '%s': ...\n" % c.name)

            self.pyx.print("cpdef %s mk%s(" % (c.name, name))
            self.pyx.inc_indent(2) 
            PyExtGenParams.gen_ctor_params(
                self.name, c, self.pyx, is_pydecl=False, is_pytype=True, ins_self=True)
            self.pyx.dec_indent(2) 
            self.pyx.write("):\n")
            self.pyx.inc_indent()
            PyExtGenParams.gen_ctor_param_temps(c, self.pyx)
            self.pyx.println("return %s.mk(self._hndl.mk%s(" % (c.name, name))
            self.pyx.inc_indent(2)
            PyExtGenParams.gen_ctor_pvals(self.name, c, self.pyx)
            self.pyx.dec_indent(2)
            self.pyx.write("), True)\n")
            self.pyx.dec_indent()

        self.pyx.println("@staticmethod")
        self.pxd.println("@staticmethod")
        self.pxd.println("cdef mk(%s_decl.IFactory *hndl)" % (self.name,))
        self.pyx.println("cdef mk(%s_decl.IFactory *hndl):" % (self.name,))
        self.pyx.inc_indent()
        self.pyx.println("ret = Factory()")
        self.pyx.println("ret._hndl = hndl")
        self.pyx.println("return ret")
        self.pyx.dec_indent()

        self.pyx.println("@staticmethod")
        self.pyx.println("def inst():")
        self.pyx.inc_indent()
        self.pyx.println("cdef Factory factory")
        self.pyx.println("global _inst")
        self.pyx.println("if _inst is None:")
        self.pyx.inc_indent()
        self.pyx.println("ext_dir = os.path.dirname(os.path.abspath(__file__))")
        pkg_depth = len(self.target_pkg.split("."))
        up_dirs = "/".join([".."] * pkg_depth)
        self.pyx.println("build_dir = os.path.abspath(os.path.join(ext_dir, \"%s/build\"))" % up_dirs)
        self.pyx.println("libname = _libname")
        self.pyx.println("core_lib = None")
        self.pyx.println("for libdir in (\"lib\", \"lib64\", \"bin\"):")
        self.pyx.inc_indent()
        self.pyx.println("if os.path.isfile(os.path.join(build_dir, libdir, libname)):")
        self.pyx.inc_indent()
        self.pyx.println("core_lib = os.path.join(build_dir, libdir, libname)")
        self.pyx.println("break")
        self.pyx.dec_indent()
        self.pyx.dec_indent()
        self.pyx.println("if core_lib is None:")
        self.pyx.inc_indent()
        self.pyx.println("core_lib = os.path.join(ext_dir, libname)")
        self.pyx.dec_indent()
        self.pyx.println("if not os.path.isfile(core_lib):")
        self.pyx.inc_indent()
        self.pyx.println("raise Exception(\"Extension library core \\\"%s\\\" doesn't exist\" % core_lib)")
        self.pyx.dec_indent()
        self.pyx.println("if _libname == \"lib%s.dylib\":" % self.libname)
        self.pyx.inc_indent()
        self.pyx.println("import glob as _glob")
        self.pyx.println("for _al in _glob.glob(os.path.join(os.path.dirname(core_lib), 'libantlr4-runtime*.dylib')):")
        self.pyx.inc_indent()
        self.pyx.println("ctypes.cdll.LoadLibrary(_al)")
        self.pyx.dec_indent()
        self.pyx.dec_indent()
        self.pyx.println("so = ctypes.cdll.LoadLibrary(core_lib)")
        self.pyx.println("func = so.%s_getFactory" % self.name)
        self.pyx.println("func.restype = ctypes.c_void_p")
        self.pyx.println("")
        self.pyx.println("hndl = <%s_decl.IFactoryP>(<intptr_t>(func()))" % self.name)
        self.pyx.println("factory = Factory()")
        self.pyx.println("factory._hndl = hndl")
#        self.pyx.println("factory.init(dm_core.Factory.init())")
        self.pyx.println("_inst = factory")
        self.pyx.dec_indent()

        self.pyx.println("return _inst")
        self.pyx.dec_indent()

        self.pyi.println("@staticmethod")
        self.pyi.println("def inst() -> 'Factory': ...")
        self.pyi.println()
        
        self.pxd.dec_indent()
        self.pyx.dec_indent()
        self.pyi.dec_indent()

    def visitAstClass(self, c : AstClass):
        
        # Generate the prototype that goes in the .decl_pxd
        if self.namespace is not None:
            self.decl_pxd.println("cdef extern from \"%s\" namespace \"%s\":" % (
                CppGenNS.incpath(self.namespace, "I%s.h"%c.name), self.namespace))
        else:
            self.decl_pxd.println("cdef extern from \"I%s.h\":" % c.name)
            
        self.decl_pxd.inc_indent()
        
        if c.super is not None:
            self.decl_pxd.println("cpdef cppclass I%s(%s):" % (
                c.name, 
                PyExtTypeNameGen(ns=self.name,is_pytype=False,is_pydecl=False).gen(c.super)))
        else:
            self.decl_pxd.println("cpdef cppclass I%s:" % c.name)
            
        self.decl_pxd.inc_indent()
        
        # Generate the wrapper that goes in the .pyx
        if c.super is not None:
            self.pyx.println("cdef class %s(%s):" % (
                c.name, PyExtTypeNameGen(ns=self.name,is_pytype=True).gen(c.super)))
            self.pxd.println("cdef class %s(%s):" % (
                c.name, PyExtTypeNameGen(self.name, is_pytype=True).gen(c.super)))
            self.pyi.println("class %s(%s):" % (
                c.name, PyExtTypeNameGen(self.name, is_pytype=True).gen(c.super)))
            if c.doc is not None:
                self.pyi.inc_indent()
                self.pyi.println("\"\"\"")
                # The schema docs quote PSS, and PSS has triple-quoted
                # strings: an unescaped one ends the docstring early and
                # makes the whole stub a syntax error.
                for line in c.doc.split('\n'):
                    self.pyi.println(
                        line.replace('\\', '\\\\').replace('"""', '\\"\\"\\"'))
                self.pyi.println("\"\"\"")
                self.pyi.dec_indent()
        else:
            self.pyx.println("cdef class %s(object):" % c.name)
            self.pxd.println("cdef class %s(object):" % c.name)
            self.pyi.println("class %s(object):" % c.name)
            
                        
        self.pyx.inc_indent()
        self.pxd.inc_indent()
        self.pyi.inc_indent()

        self.pyi.println("pass")
        
        if c.super is None:
            self.pxd.println("cdef %s_decl.I%s    *_hndl" % (self.name, c.name))
            self.pxd.println("cdef bool           _owned")
            # A wrapper that does not own its native object keeps the one
            # that does alive: the owning wrapper, or whatever the embedder
            # set on the root it handed out (a compilation, say). Every
            # wrapper reached from this one, by an accessor or a visitor,
            # gets the same _owner (_keeper()).
            self.pxd.println("cdef object         _owner")
            
        self.pyx.println()
        self.pxd.println()
        self.pyi.println()
            
        if c.super is None:
            self.pyx.println("def __dealloc__(self):")
            self.pyx.inc_indent()
            self.pyx.println("if self._owned and self._hndl != NULL:")
            self.pyx.inc_indent()
            self.pyx.println("del self._hndl")
            self.pyx.println("self._hndl = NULL")
            self.pyx.dec_indent()
            self.pyx.dec_indent()
            self.pyx.println()
            
            self.pyx.println("cdef object _keeper(self):")
            self.pyx.inc_indent()
            self.pyx.println("\"\"\"What a wrapper reached from this one keeps alive\"\"\"")
            self.pyx.println("if self._owner is not None:")
            self.pyx.inc_indent()
            self.pyx.println("return self._owner")
            self.pyx.dec_indent()
            self.pyx.println("return self if self._owned else None")
            self.pyx.dec_indent()
            self.pyx.println()
            self.pxd.println("cdef object _keeper(self)")

            self.pyx.println("cpdef void accept(self, VisitorBase v):")
            self.pyx.inc_indent()
            self.pyx.println("v._owner = self._keeper()")
            self.pyx.println("self._hndl.accept(v._hndl)")
            self.pyx.dec_indent()
            self.pyx.println()
            
            self.pxd.println("cpdef void accept(self, VisitorBase v)")

            self.pxd.println("cpdef int id(self)")
            self.pyx.println("cpdef int id(self):")
            self.pyx.inc_indent()
            self.pyx.println("return reinterpret_cast[intptr_t](self._hndl)")
            self.pyx.dec_indent()
#            self.pxd.println("def int __hash__(self)")
            self.pyx.println("def __hash__(self):")
            self.pyx.inc_indent()
            self.pyx.println("return reinterpret_cast[intptr_t](self._hndl)")
            self.pyx.dec_indent()
            self.pyx.println()
#            self.pxd.println("def bool __eq__(self, %s o)" % c.name)
            self.pyx.println("def __eq__(self, o):")
            self.pyx.inc_indent()
            self.pyx.println("oh = <%s>(o)" % c.name)
            self.pyx.println("return self._hndl == oh._hndl")
            self.pyx.dec_indent()
            self.pyx.println()


        self.pyx.println("cdef %s_decl.I%s *as%s(self):" % (self.name, c.name, c.name))
        self.pyx.inc_indent()
        self.pyx.println("return dynamic_cast[%s_decl.I%sP](self._hndl)" % (self.name, c.name))
        self.pyx.dec_indent()

        self.pxd.println("cdef %s_decl.I%s *as%s(self)" % (self.name, c.name, c.name))

        self.pyx.println("@staticmethod")
        self.pyx.println("cdef %s mk(%s_decl.I%s *hndl, bool owned):" % (c.name, self.name, c.name))
        self.pyx.inc_indent()
        self.pyx.println("'''Creates a Python wrapper around native class'''")
        self.pyx.println("ret = %s()" % c.name)
        self.pyx.println("ret._hndl = hndl")
        self.pyx.println("ret._owned = owned")
        self.pyx.println("return ret")
        self.pyx.dec_indent()
        self.pyx.println()
        
        self.pxd.println("@staticmethod")
        self.pxd.println("cdef %s mk(%s_decl.I%s *hndl, bool owned)" % (c.name, self.name, c.name))
        
        # TODO: Handle ctor parameters        
#         self.pyx.println("@staticmethod")
#         if len(c.data) == 0:
#             self.pyx.println("def create():")
#         else:
#             self.pyx.println("def create(")
#             self.pyx.inc_indent()
#             self.gen_ctor_params(c, True, self.pyx)
#             self.pyx.dec_indent()
#             self.pyx.write("):\n")
#         self.pyx.inc_indent()
#         self.pyx.println("'''Creates a Python wrapper around a new native class'''")
#         self.pyx.println("ret = %s()" % c.name)
#         if len(params) == 0:
#             self.pyx.println("ret._hndl = new %s_decl.%s()" % (self.name, c.name))
#         else:
#             self.pyx.write("%sret._hndl = new %s_decl.%s(" % (self.pyx.ind, self.name, c.name))
#             for i,p in enumerate(params):
#                 if i>0:
#                     self.pyx.write(", ")
#                 # TODO: ref '_hndl' if it is a user-defined type
#                 if isinstance(p.t, TypePointer):
#                     self.pyx.write("<%s_decl.%s *>%s._hndl" % (self.name, 
#                         PyExtTypeNameGen(is_pyx=True).gen(p.t), p.name))
#                 else:
#                     self.pyx.write("%s" % p.name)
#             self.pyx.write(")\n")
#                 
#         self.pyx.println("ret._owned = True")
#         self.pyx.println("return ret")
#         self.pyx.dec_indent()
#         self.pyx.println()

        # A field typed in a reference set (-refdir) has no accessor here
        data = [d for d in c.data if ref_ns_of(d.t) is None]
        for d in data:
            PyExtAccessorGen(self.name, c.name, self.decl_pxd, self.pxd, self.pyx, self.pyi).gen(d)

        if len(data) == 0:
            self.decl_pxd.println("pass")
            
        if c.super is None:
            # `except +`: a Python visitor override that raises unwinds the
            # C++ traversal as PyErrAlreadySet (see pyext_gen_visitor.py).
            self.decl_pxd.println("void accept(VisitorBase *v) except +")
            
        self.decl_pxd.dec_indent()
        self.pyx.dec_indent()
        self.pxd.dec_indent()
        
        self.decl_pxd.dec_indent()        
        self.pyx.dec_indent()        
        self.pxd.dec_indent()
        self.pyi.dec_indent()
        
        self.decl_pxd.println()
        self.pyx.println()
        self.pxd.println()

    def visitAstData(self, d:AstData):
        print("visitAstData")
        
    def gen_ctor_params(self, 
                        c, 
                        is_pyx,
                        out):
        """Returns True if this level (or a previous level) added content"""
        ret = False
        if c.super is not None:
            # Recurse first
            ret |= self.gen_ctor_params(c.super.target, is_pyx, out)
            
        params = list(filter(lambda d : d.is_ctor, c.data))
        for i,p in enumerate(params):
            if ret and i == 0:
                out.write(",\n")
            out.write(out.ind)
            out.write(PyExtTypeNameGen(ns=self.name,compressed=True,is_pyx=is_pyx, is_ret=True).gen(p.t) + " ")
            out.write(p.name + (",\n" if i+1 < len(params) else ""))
            ret = True
        
        return ret        
    
    def collect_ctor_params(self, c):
        if c.super is not None:
            params = self.collect_ctor_params(c.super.target)
        else:
            params = []
            
        params.extend(list(filter(lambda d : d.is_ctor, c.data)))
        
        return params
