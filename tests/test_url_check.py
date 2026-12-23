import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import url_check as ac


class Case(unittest.TestCase):
    def run_on(self, files, allow="", *args):
        with tempfile.TemporaryDirectory() as d:
            for name, text in files.items():
                p = os.path.join(d, *name.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
            if allow is not None:
                with open(os.path.join(d, ".network-allow"), "w", encoding="utf-8") as f:
                    f.write(allow)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ac.main([d, *args])
            return code, out.getvalue()

    def test_undeclared_address_fails_with_file_and_line(self):
        code, out = self.run_on({"src/app.js": "let a = 1;\nfetch('https://stats.acme.io/hit')\n"})
        self.assertEqual(code, 1)
        self.assertIn("src/app.js:2  stats.acme.io", out)

    def test_declared_address_passes(self):
        code, _ = self.run_on({"app.py": "u = 'https://stats.acme.io/hit'\n"}, "stats.acme.io  # visits\n")
        self.assertEqual(code, 0)

    def test_star_covers_the_domain_and_its_subdomains_only(self):
        for host, want in (("acme.io", 0), ("a.b.acme.io", 0), ("notacme.io", 1), ("acme.io.evil.com", 1)):
            self.assertEqual(self.run_on({"a.py": "u = 'https://%s/'\n" % host}, "*.acme.io\n")[0], want, host)

    def test_user_name_before_the_host_does_not_hide_it(self):
        code, out = self.run_on({"a.py": "u = 'https://acme.io@evil.com/'\n"}, "acme.io\n")
        self.assertEqual(code, 1)
        self.assertIn("evil.com", out)

    def test_other_kinds_of_address(self):
        for u in ("wss://live.acme.io", "ftp://files.acme.io", "http://10.1.2.3/x", "HTTPS://Stats.Acme.IO", "http://[2001:db8::5]/"):
            self.assertEqual(self.run_on({"a.py": "u = '%s'\n" % u})[0], 1, u)

    def test_comments_are_not_read_but_code_beside_them_is(self):
        self.assertEqual(self.run_on({"a.py": "# https://acme.io\n", "b.js": "// https://acme.io\n"})[0], 0)
        self.assertEqual(self.run_on({"b.js": "go('https://acme.io') // why\n"})[0], 1)

    def test_a_hash_does_not_open_a_comment_in_javascript(self):
        self.assertEqual(self.run_on({"b.js": "#u = 'https://acme.io'\n"})[0], 1)

    def test_names_that_are_never_called_pass(self):
        self.assertEqual(self.run_on({"a.xml": "<a xmlns='http://www.w3.org/2000/svg'/>\n",
                                      "b.py": "u = 'http://localhost:8080'\nv = 'https://shop.example/'\n"})[0], 0)

    def test_folders_and_files_that_do_not_ship_are_skipped(self):
        u = "u = 'https://acme.io'\n"
        self.assertEqual(self.run_on({"tests/a.py": u, "node_modules/x/a.js": u, "test_a.py": u, ".git/a.py": u})[0], 0)

    def test_rust_src_bin_is_read(self):
        self.assertEqual(self.run_on({"src/bin/main.rs": 'let u = "https://acme.io";\n'})[0], 1)

    def test_no_list_stops_the_check(self):
        code, out = self.run_on({"a.py": "x = 1\n"}, None)
        self.assertEqual(code, 2)
        self.assertIn("one per line", out)

    def test_list_works_before_there_is_a_file(self):
        code, out = self.run_on({"a.py": "u = 'https://acme.io'\n"}, None, "--list")
        self.assertEqual(code, 0)
        self.assertIn("UNDECLARED  acme.io", out)

    def test_a_file_too_big_to_read_is_named(self):
        code, out = self.run_on({"big.json": " " * (ac.MAX_BYTES + 1)})
        self.assertEqual(code, 2)
        self.assertIn("Not read: big.json", out)

    def test_code_after_a_closed_comment_is_read(self):
        for name, line in (("a.html", "<!-- x --><script src='https://acme.io/a.js'>"), ("a.js", "/* x */ go('https://acme.io')"),
                           ("a.js", "*/ go('https://acme.io')"), ("a.js", " * end */ go('https://acme.io')"),
                           ("a.css", "* { background: url(https://acme.io/a.png) }")):
            self.assertEqual(self.run_on({name: line + "\n"})[0], 1, line)

    def test_comment_lines_are_skipped_in_each_language(self):
        for name, line in (("a.html", "<!-- https://acme.io -->"), ("a.js", " * see https://acme.io"),
                           ("a.css", "/* https://acme.io */"), ("a.yml", "# https://acme.io"), ("a.php", "# https://acme.io")):
            self.assertEqual(self.run_on({name: line + "\n"})[0], 0, line)

    def test_hard_to_see_addresses(self):
        for line in ("u = 'See:\\nhttps://acme.io'", "u = 'https://my_files.acme.io/'", "u = 'https://m\u00fcller.de/'",
                     "u = 'https://foo.xn--p1ai/'", "u = 'https:\\/\\/acme.io\\/hit'"):
            self.assertEqual(self.run_on({"a.py": line + "\n"})[0], 1, line)

    def test_whole_name_in_another_alphabet(self):
        self.assertEqual(self.run_on({"a.py": "u = 'https://foo.xn--p1ai/'\n"}, "foo.xn--p1ai\n")[0], 0)

    def test_ip_version_6_can_be_declared(self):
        self.assertEqual(self.run_on({"a.py": "u = 'http://[2001:db8::5]/'\n"}, "[2001:db8::5]\n")[0], 0)

    def test_minified_script_is_read(self):
        self.assertEqual(self.run_on({"src/a.min.js": "go('https://acme.io')"})[0], 1)

    def test_a_line_in_the_list_that_is_not_a_host(self):
        for bad in ("https://acme.io", "acme.io:8080", "acme.io/path", "*", "*acme.io"):
            code, out = self.run_on({"a.py": "u = 'https://acme.io'\n"}, bad + "\n")
            self.assertEqual(code, 2, bad)
            self.assertIn("Write the host alone", out)

    def test_files_saved_as_utf_16(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ".network-allow"), "w", encoding="utf-16") as f:
                f.write("acme.io\n")
            with open(os.path.join(d, "a.cs"), "w", encoding="utf-16") as f:
                f.write("var a = \"https://acme.io\";\nvar b = \"https://evil.com\";\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ac.main([d])
            self.assertEqual(code, 1)
            self.assertIn("a.cs:2  evil.com", out.getvalue())
            self.assertNotIn("a.cs:1", out.getvalue())

    def test_missing_folder(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ac.main([os.path.join(tempfile.gettempdir(), "no-such-folder-here")]), 2)


if __name__ == "__main__":
    unittest.main()
