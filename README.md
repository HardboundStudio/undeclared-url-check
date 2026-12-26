# Undeclared URL check: know every web address in your app's code

A small Python check that fails your build when the code holds a web address nobody declared. You keep one list of the hosts your app may reach, with the reason for each. When somebody adds a new one, or an AI agent does, the build stops and shows the file and line.

It is for people who say their app is private, works offline or sends no tracking, and want each change checked against that. You need Python 3.8 or later. There is nothing else to install.

## Quick start

On macOS and Linux, type `python3` where these steps say `python`.

1. Copy `url_check.py` into your project.
2. See which hosts are in your code now: `python url_check.py --list`. Ordinary links count too, such as `homepage` in `package.json`.
3. Make a file called `.network-allow` in the top folder of your project. Put one host on each line, without `https://` or a port, and the reason after a `#`:

   ```
   updates.my-app.com      # checks for a new version once a day
   *.my-app.com            # links to the help pages
   ```

4. Run `python url_check.py`. It prints each address that is not in the list and exits with code 1.

With an empty `.network-allow`, every address the check finds fails the build.

## What it prints

```
1 address(es) not declared in .network-allow:
  src/app.js:2  stats.acme.io
Add the host with its reason, or remove the call.
```

## Run it on every change

For GitHub Actions, save this as `.github/workflows/url-check.yml`. You do not need to copy `url_check.py` for this. Keep `.network-allow` in the top folder of your project.

```yaml
name: url check
on: [push, pull_request]
permissions:
  contents: read
jobs:
  url-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: HardboundStudio/undeclared-url-check@v1
```

To check one folder, or to keep the list somewhere else, add:

```yaml
        with:
          folder: src
          allow: config/network-allow
```

If you changed the lists at the top of `url_check.py`, keep your copy in the project and write `- run: python3 url_check.py` in place of the last line.

Anywhere else, run the same command. Code 0 means every address is declared, 1 means one is not, and 2 means something could not be checked, such as a missing list or a file over 10 MB.

## What it reads

- **Files:** source, settings and page files with the endings listed under `CODE` at the top of `url_check.py`. If your app ships another kind of file, add its ending.
- **Folders left out:** tests, documents, examples, build output, downloaded packages, build scripts and hidden folders. The names are in `SKIP_FOLDERS` and match at any depth, so `src/build` is left out too. If your app ships code from a folder called `tools` or `scripts`, take that name out.
- **Lines left out:** a line that is only a comment.
- **Addresses that always pass:** `localhost`, `example.com` and XML namespaces such as `www.w3.org`. They are in `NOT_CALLS` and `RESERVED`.
- **Wildcards:** `*.my-app.com` covers `my-app.com` and every name under it. It does not cover `not-my-app.com`. A `*` anywhere else is refused.

## Limits

- It reads text. It does not watch the network, so it cannot prove that an app makes no connection. To see what an app does when it runs, use a network monitor as well.
- It finds addresses written out in full, starting with `https://`, `http://`, `wss://`, `ws://` or `ftp://`. It misses a host that is written without one, put together from parts, or read from a server, and a one-word host such as `http://intranet`.
- It does not read the packages you install. A library can reach a host that is nowhere in your code.
- It does not read `.env` files or shell scripts.
- It can report an address that is only in a comment: one after code on the same line, one in a Python docstring, or one inside a comment of several lines.

## Tests

`python -m unittest discover tests`

## Licence

MIT. See [LICENSE](LICENSE).

Made by [Hardbound Studio](https://hardboundstudio.com/?utm_source=github&utm_medium=readme&utm_campaign=undeclared-url-check), private apps bought once.
