import unittest
from ethiccaculate.traceability import validate
from ethiccaculate.privacy import PrivacyStore
class T(unittest.TestCase):
 def test_validate(self): self.assertIn("modules",validate())
 def test_prod_requires_encryption(self):
  with self.assertRaises(ValueError): PrivacyStore(production=True)
if __name__=="__main__": unittest.main()
