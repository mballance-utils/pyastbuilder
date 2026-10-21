"""The generated ``.pyi`` stub states the values the runtime enum has.

gen_cpp gives an enum value its position and flag i the bit ``1 << i``; the
stub said ``auto()``, which starts at 1 (and counts 1, 2, 3 for flags), so a
reader of the stub saw a different number for every member.
"""
import os
import re

from unit.base_test import BaseTest
from astbuilder.pyext_gen import PyExtGen


class TestPyExtStubValues(BaseTest):

    def test_enum_and_flag_values(self):
        ast = self.loadAst("""
enums:
  - Plat:
    - Target
    - Solve
    - Both
flags:
  - Attr:
    - Rand
    - Const
    - Static
    - Private
classes:
  - C1:
    - data:
      - f1: string
""")
        PyExtGen(self.testdir, "ast", "pkg.ast", None, None).generate(ast)
        with open(os.path.join(self.testdir, "ast.pyi")) as fp:
            pyi = fp.read()

        def members(cls):
            body = pyi.split("class %s(IntEnum):" % cls, 1)[1]
            out = {}
            for line in body.splitlines()[1:]:
                m = re.match(r"\s+(\w+) = (\S+)$", line)
                if not m:
                    break
                out[m.group(1)] = m.group(2)
            return out

        self.assertEqual(members("Plat"), {"Target": "0", "Solve": "1", "Both": "2"})
        self.assertEqual(members("Attr"),
                         {"Rand": "1", "Const": "2", "Static": "4", "Private": "8"})
        self.assertNotIn("auto()", pyi)
