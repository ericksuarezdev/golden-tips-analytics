import unittest
from golden_data.policy import Permissions, allowed

class PolicyTests(unittest.TestCase):
    def test_unknown_denied(self):
        self.assertFalse(allowed(Permissions(), "publish", "production"))
    def test_research_only(self):
        p=Permissions(storage=True,private_research=True,evidence="test")
        self.assertTrue(allowed(p,"research","lab"))
        self.assertFalse(allowed(p,"publish","production"))
        self.assertFalse(allowed(p,"train","production"))
    def test_publication_not_training(self):
        p=Permissions(storage=True,commercial_publication=True,evidence="test")
        self.assertTrue(allowed(p,"publish","production"))
        self.assertFalse(allowed(p,"train","production"))
    def test_missing_evidence(self):
        self.assertFalse(allowed(Permissions(storage=True,commercial_publication=True),"publish","production"))
    def test_unknown_operation(self):
        self.assertFalse(allowed(Permissions(storage=True,commercial_publication=True,evidence="test"),"export","production"))

if __name__=="__main__":
    unittest.main()
