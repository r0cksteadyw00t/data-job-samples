import ast, os, unittest
PKG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "datajob")
BANNED = {"socket", "urllib", "http", "requests", "ftplib", "smtplib", "subprocess", "webbrowser", "ssl", "asyncio", "multiprocessing", "ctypes", "telnetlib", "xmlrpc"}


class T(unittest.TestCase):
    def test_no_network_or_process_modules(self):
        bad = []
        for f in sorted(os.listdir(PKG)):
            if f.endswith(".py"):
                tree = ast.parse(open(os.path.join(PKG, f), encoding="utf-8").read())
                for node in ast.walk(tree):
                    names = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else ([node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else [])
                    bad += [(f, n) for n in names if n in BANNED]
        self.assertEqual(bad, [])
    def test_no_os_system_or_popen(self):
        for f in sorted(os.listdir(PKG)):
            if f.endswith(".py"):
                s = open(os.path.join(PKG, f), encoding="utf-8").read()
                self.assertNotIn("os.system", s, f); self.assertNotIn("os.popen", s, f); self.assertNotIn("startfile", s, f)
    def test_package_has_modules(self):
        self.assertGreaterEqual(len([f for f in os.listdir(PKG) if f.endswith(".py")]), 10)


if __name__ == "__main__":
    unittest.main()
