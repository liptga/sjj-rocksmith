"""Copies commits of the private `main` to the public branch, one by one, and pushes that branch to the public repository.

There are two GitHub repositories: the private one (remote `origin`, the whole history, branch `main`) and the public one
(remote `public`, its `main` is our local branch `public`). The two branches share NO history: `public` starts with one
commit holding the content of a release. Never merge them, and never push `main` or the local tags to `public`.

    python tests/publish_public.py                  # list the commits of main that are not public yet
    python tests/publish_public.py --pick 1a2b3c    # copy these commits (in the order of main); several are allowed
    python tests/publish_public.py --pick all       # copy every waiting commit
    python tests/publish_public.py --push           # push the public branch and the tags of the copied release commits
    python tests/publish_public.py --release        # draft GitHub release of VERSION: dist/ zip + its CHANGELOG section
    python tests/publish_public.py --setup          # once per clone: the pre-push guard and the settings of the remote

Copying needs no checkout: the commit is merged onto the public branch in the object database (`git merge-tree`), so the
working tree is never touched. The author, date and message are kept; a "(cherry picked from commit ...)" line records
which commits are done. A commit that conflicts stops the run (the ones before it stay copied): something it builds on was
left out. The local v* tags point into the private history, so a release tag is pushed as `<public commit>:refs/tags/v...`.

--release needs the GitHub CLI (gh, logged in), the zip of tools/make_release.py and the pushed tag. It only makes a draft:
look at it on GitHub and publish it there.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE, PUBLIC, REMOTE = 'main', 'public', 'public'
REPO, NAME = 'liptga/sjj-rocksmith', 'sjj-rocksmith'
GH_DEFAULT = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'GitHub CLI' / 'gh.exe'
PICKED = re.compile(r'^\(cherry picked from commit ([0-9a-f]{40})\)$', re.M)

HOOK = r'''#!/bin/sh
# Written by tests/publish_public.py --setup: only the public branch may be pushed to the public repository.
public_url=$(git remote get-url --push public 2>/dev/null)
[ "$1" = public ] || [ "$2" = "$public_url" ] || case "$2" in
    *liptga/sjj-rocksmith|*liptga/sjj-rocksmith.git) ;;
    *) exit 0 ;;
esac
refuse() { echo "pre-push: REFUSED, $1 (see tests/publish_public.py)" >&2; exit 1; }
private_roots=$(git rev-list --max-parents=0 refs/heads/main) || refuse "cannot read the private branch"
while read -r local_ref local_sha remote_ref remote_sha; do
    case "$local_sha" in *[!0]*) ;; *) continue ;; esac        # a deletion sends nothing
    roots=$(git rev-list --max-parents=0 "$local_sha") || refuse "cannot read $local_ref"
    for root in $private_roots; do
        case "$roots" in *"$root"*) refuse "$local_ref contains the private history" ;; esac
    done
    git merge-base --is-ancestor "$local_sha^{commit}" refs/heads/public || refuse "$local_ref is not on the branch public"
done
exit 0
'''


def git(*args, check=True, text=None, env=None):
    """The stripped output of a git command; with check=False the finished process."""
    r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, encoding='utf-8', input=text,
                       env={**os.environ, **env} if env else None)
    if not check:
        return r
    if r.returncode:
        sys.exit(f'git {args[0]} failed: {r.stderr.strip()}')
    return r.stdout.strip()


def copied():
    """{private commit: public commit} of everything on the public branch."""
    out = {}
    for entry in git('log', '--format=%H%n%B%x00', PUBLIC).split('\0'):
        sha, _, body = entry.strip().partition('\n')
        out.update({private: sha for private in PICKED.findall(body)})
    return out


def waiting(done):
    """The commits of main after the released one the public branch starts with that are not copied, oldest first."""
    root = git('rev-list', '--max-parents=0', PUBLIC)
    start = next(private for private, public in done.items() if public == root)
    return [c for c in git('rev-list', '--reverse', '--topo-order', f'{start}..{PRIVATE}').split() if c not in done]


def pick(commit):
    """Copies one commit to the tip of the public branch."""
    title = git('log', '-1', '--format=%h %s', commit)
    parents = git('rev-list', '--parents', '-1', commit).split()[1:]
    if len(parents) != 1:
        sys.exit(f'{title}: a merge commit cannot be copied')
    tip = git('rev-parse', PUBLIC)
    merged = git('merge-tree', '--write-tree', '--name-only', f'--merge-base={parents[0]}', tip, commit, check=False)
    if merged.returncode:
        sys.exit(f'{title}: does not fit on the public branch, nothing copied from here on\n{merged.stdout}{merged.stderr}')
    tree = merged.stdout.split()[0]
    name, mail, date = git('log', '-1', '--format=%an%n%ae%n%aI', commit).split('\n')
    message = git('log', '-1', '--format=%B', commit) + f'\n\n(cherry picked from commit {commit})\n'
    new = git('commit-tree', tree, '-p', tip, text=message,
              env={'GIT_AUTHOR_NAME': name, 'GIT_AUTHOR_EMAIL': mail, 'GIT_AUTHOR_DATE': date})
    git('update-ref', f'refs/heads/{PUBLIC}', new, tip)
    print(f'copied {title} -> {new[:8]}')


def refspecs(done):
    """What --push sends: the branch and a tag for every copied commit that has a v* tag in the private history."""
    specs = [f'refs/heads/{PUBLIC}:refs/heads/main']
    for tag in git('tag', '--list', 'v*').split():
        public = done.get(git('rev-parse', f'{tag}^{{commit}}'))
        if public:
            specs.append(f'{public}:refs/tags/{tag}')
    return specs


def notes(version):
    """The text of the `## <version>` section of CHANGELOG.md, without its heading."""
    text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    found = re.search(rf'^## {re.escape(version)}[ \t]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if not found or not found[1].strip():
        sys.exit(f'CHANGELOG.md has no "## {version}" section')
    return found[1].strip() + '\n'


def release():
    """Makes the draft GitHub release of the current VERSION; its tag has to be in the public repository already."""
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    zip_file = ROOT / 'dist' / f'{NAME}-{version}.zip'
    if not zip_file.is_file():
        sys.exit(f'{zip_file} is missing: run tools/make_release.py first')
    public = copied().get(git('rev-parse', f'v{version}^{{commit}}'))
    pushed = git('ls-remote', '--tags', REMOTE, f'refs/tags/v{version}').split()
    if not public or pushed[:1] != [public]:
        sys.exit(f'the public repository does not have the tag v{version} of the released commit: --pick and --push first')
    gh = shutil.which('gh') or str(GH_DEFAULT)
    text = f'**Download `{zip_file.name}` below** (not the "Source code" archives), unzip it and start `start.cmd`.\n\n'
    r = subprocess.run([gh, 'release', 'create', f'v{version}', str(zip_file), '--repo', REPO, '--draft', '--verify-tag',
                        '--title', f'{NAME} {version}', '--notes-file', '-'],
                       cwd=ROOT, input=text + notes(version), encoding='utf-8')
    return r.returncode


def setup():
    """The guard hook, and no tags from the public remote (they have the names of the private ones)."""
    hook = Path(git('rev-parse', '--path-format=absolute', '--git-path', 'hooks/pre-push'))
    if hook.exists() and 'publish_public.py' not in hook.read_text(encoding='utf-8'):
        sys.exit(f'{hook} exists and is not ours')
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(HOOK, encoding='utf-8', newline='\n')
    hook.chmod(0o755)
    git('config', f'remote.{REMOTE}.tagOpt', '--no-tags')
    print(f'written: {hook}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = ap.add_mutually_exclusive_group()
    what.add_argument('--pick', nargs='+', metavar='COMMIT', help='copy these commits, or "all"')
    what.add_argument('--push', action='store_true', help='push the public branch and its release tags')
    what.add_argument('--setup', action='store_true', help='install the pre-push guard')
    what.add_argument('--release', action='store_true', help='make the draft GitHub release of the current VERSION')
    a = ap.parse_args(argv)
    if a.release:
        return release()
    if a.setup:
        setup()
        return 0
    done = copied()
    todo = waiting(done)
    if a.pick:
        wanted = todo if a.pick == ['all'] else [git('rev-parse', '--verify', f'{c}^{{commit}}') for c in a.pick]
        unknown = [c[:8] for c in wanted if c not in todo]
        if unknown:
            sys.exit(f'already public, or not on {PRIVATE}: {" ".join(unknown)}')
        for commit in (c for c in todo if c in wanted):
            pick(commit)
    elif a.push:
        r = subprocess.run(['git', 'push', REMOTE, *refspecs(done)], cwd=ROOT)
        return r.returncode
    else:
        print(f'{len(todo)} commits of {PRIVATE} are not public')
        for commit in todo:
            print(' ', git('log', '-1', '--format=%h %as %s', commit))
    return 0


if __name__ == '__main__':
    sys.exit(main())
