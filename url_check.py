#!/usr/bin/env python3
"""Fail a build when the code holds a web address that nobody declared.

Every address written into your source must be listed in a file called .network-allow, one host per line,
with the reason after a '#':

    updates.example.com     # checks for a new version once a day
    *.example.net           # download links on the About page

    python url_check.py [folder] [--allow FILE] [--list]

Exit code 0 when every address is declared, 1 when one is not, 2 when something could not be checked.
Python 3.8 or later. Nothing else to install.
"""
import argparse
import os
import re
import sys

# The part before '@' in https://name@host is a user name, so the host is what follows it.
# JSON may write the slashes as \\/\\/. The last part of a name is letters, or 'xn--' for one in another alphabet.
URL = re.compile(r"""(?i)(?:https?|wss?|ftp):(?:\\?/){2}(?:[^\s/?#"'<>@\\]*@)?"""
                 r"""([\w.-]+\.(?:xn--[a-z0-9-]+|[^\W\d_]{2,})|localhost|\d{1,3}(?:\.\d{1,3}){3}|\[[0-9a-f:.]+\])""")

# Folders that hold no code you ship. Change these three lists to fit your project.
SKIP_FOLDERS = {
    "node_modules", "vendor", "third_party", "Pods", "venv", "__pycache__",
    "target", "dist", "build", "out", "bin", "obj", "coverage",
    "docs", "doc", "tests", "test", "__tests__", "spec", "fixtures", "testdata",
    "scripts", "tools", "ci", "examples", "samples", "benches",
}
CODE = {
    ".py", ".rs", ".cs", ".swift", ".kt", ".java", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx",
    ".mts", ".cts", ".go", ".dart", ".kts", ".gradle", ".htm", ".astro", ".cshtml", ".razor",
    ".c", ".cc", ".cpp", ".h", ".hpp", ".m", ".mm", ".rb", ".php", ".vue", ".svelte", ".html", ".css", ".scss",
    ".json", ".toml", ".yaml", ".yml", ".xml", ".plist", ".xaml", ".resx", ".csproj", ".props", ".targets",
}
SKIP_FILES = re.compile(
    r"(?i)^(?:package-lock\.json|pnpm-lock\.yaml|packages\.lock\.json|"
    r".*\.(?:test|spec)\.\w+|.*_test\.\w+|test_.*\.py)$")
MAX_BYTES = 10_000_000

# Names that look like addresses and are never called: your own computer, XML namespaces, reserved names.
NOT_CALLS = {
    "localhost", "[::1]", "127.0.0.1", "0.0.0.0", "www.w3.org", "schemas.microsoft.com",
    "schemas.openxmlformats.org", "schemas.android.com", "purl.org", "ns.adobe.com", "json-schema.org",
    "example.com", "example.org", "example.net", "www.example.com",
}
RESERVED = re.compile(r"(?i)\.(?:localhost|example|test|invalid)$")

# What opens a comment depends on the language. A line this does not recognise is read, never skipped.
SLASH, STAR, HASH, XML = r"//|/\*", r"\*(?:\s|/|$)", r"#", r"<!--"
HASHED = {".py", ".rb", ".toml", ".yaml", ".yml"}
MARKUP = {".xml", ".plist", ".xaml", ".resx", ".csproj", ".props", ".targets"}
MIXED = {".html", ".htm", ".vue", ".svelte", ".astro", ".cshtml", ".razor"}
CLOSED = re.compile(r"\s*(?:/\*.*?\*/|<!--.*?-->|\*/|\*\s.*?\*/)")


def comment_marks(ext):
    if ext in HASHED:
        return HASH
    if ext in MARKUP:
        return XML
    if ext in (".css", ".scss"):  # here a line that opens with '*' is a rule
        return SLASH
    if ext == ".php":
        return "|".join((SLASH, STAR, HASH, XML))
    return "|".join((SLASH, STAR, XML)) if ext in MIXED else SLASH + "|" + STAR


def without_comment(line, ext):
    """The line without the comments it opens with; empty when nothing else is on it."""
    marks = comment_marks(ext)
    while re.match(r"\s*(?:%s)" % marks, line):
        closed = CLOSED.match(line) if marks != HASH else None
        if not closed:
            return ""
        line = line[closed.end():]
    return line


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    utf16 = raw[:2] in (b"\xff\xfe", b"\xfe\xff")  # what '>' writes in Windows PowerShell
    return raw.decode("utf-16" if utf16 else "utf-8-sig", errors="replace")


def read_allow(path):
    """The declared hosts, and the lines that are not a host."""
    hosts, wrong = [], []
    for line in read_text(path).splitlines():
        host = line.split("#", 1)[0].strip().lower()
        if not host:
            continue
        name = host[2:] if host.startswith("*.") else host
        good = re.fullmatch(r"\[[0-9a-f:.]+\]|[\w.-]+", name)
        (hosts if good else wrong).append(host)
    return hosts, wrong


def declared(host, hosts):
    host = host.lower().rstrip(".")
    if host in NOT_CALLS or RESERVED.search(host):
        return True
    return any(host == h or (h.startswith("*.") and (host == h[2:] or host.endswith(h[1:]))) for h in hosts)


def scan(root):
    """Return (file, line number, host) for every address in the code under root, and the files not read."""
    found, unread = [], []
    for folder, subs, files in os.walk(root):
        # 'bin' is build output, except src/bin in a Rust project, which is code
        subs[:] = sorted(d for d in subs if not d.startswith(".")
                         and (d not in SKIP_FOLDERS or (d == "bin" and os.path.basename(folder) == "src")))
        for name in sorted(files):
            ext = os.path.splitext(name)[1].lower()
            if ext not in CODE or SKIP_FILES.match(name):
                continue
            path = os.path.join(folder, name)
            shown = os.path.relpath(path, root).replace(os.sep, "/")
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    unread.append(shown + " (over %d MB)" % (MAX_BYTES // 1_000_000))
                    continue
                for number, line in enumerate(read_text(path).split("\n"), 1):
                    found += [(shown, number, m.group(1)) for m in URL.finditer(without_comment(line, ext))]
            except OSError as e:
                unread.append("%s (%s)" % (shown, e.strerror))
    return found, unread


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fail when the code holds a web address that is not declared.")
    ap.add_argument("folder", nargs="?", default=".")
    ap.add_argument("--allow", help="the list of declared hosts (default: .network-allow in the folder)")
    ap.add_argument("--list", action="store_true", help="show every host found, declared or not")
    o = ap.parse_args(argv)
    if not os.path.isdir(o.folder):
        print("There is no folder %s." % o.folder)
        return 2
    allow = o.allow or os.path.join(o.folder, ".network-allow")
    exists = os.path.isfile(allow)
    if not exists and not o.list:
        print("There is no %s. Create it and list each host your code may reach, one per line.\n"
              "Leave it empty if your code reaches nothing. Run with --list to see what is there now." % allow)
        return 2
    hosts, wrong = read_allow(allow) if exists else ([], [])
    if wrong:
        print("Not a host in %s: %s\nWrite the host alone, such as updates.my-app.com or *.my-app.com, "
              "with no https://, port or path." % (os.path.basename(allow), ", ".join(wrong)))
        return 2
    found, unread = scan(o.folder)
    if o.list:
        for host in sorted({h.lower() for _, _, h in found}):
            print("%-10s  %s" % ("declared" if declared(host, hosts) else "UNDECLARED", host))
    for u in unread:
        print("Not read: " + u)
    if not exists:
        print("There is no %s yet. Create it and list the hosts you want to keep." % os.path.basename(allow))
        return 2 if unread else 0
    bad = [(p, n, h) for p, n, h in found if not declared(h, hosts)]
    if bad:
        print("%d address(es) not declared in %s:" % (len(bad), os.path.basename(allow)))
        for p, n, h in bad:
            print("  %s:%d  %s" % (p, n, h))
        print("Add the host with its reason, or remove the call.")
        return 1
    if unread:
        print("The files above were not checked. Skip them or raise MAX_BYTES in url_check.py.")
        return 2
    print("Every address is declared: %d found, %d host(s) in the list." % (len(found), len(hosts)))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
