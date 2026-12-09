
class AstStruct(object):
    
    def __init__(self, name):
        self.name = name
        self.index = -1
        self.data = []
        
        self.deps = {}
        self.doc = None
        self.srcfile = None
        self.srcline = -1
        self.docline = -1
        # The C++ namespace of the reference set (-refdir) the entity comes
        # from, or None for an entity of the set being generated.
        self.ref_ns = None
        
    def accept(self, v):
        v.visitAstStruct(self)