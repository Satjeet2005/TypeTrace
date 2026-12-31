# Publishing the repository (first public push)

Run this yourself, once, after Agent A has merged `release/v0.3.0` into `main` and tagged `v0.3.0` (the v0.2.0 steps are the same).
It publishes a **rewritten copy** of the history: the Switzer font files (ITF Free Font License: no
redistribution) were committed once, in `dc7ef67`, and must not be public. The working repository is never
rewritten and never pushed; only the fresh clone below is.

What gets published: branch `main` and the tags reachable from it. What never gets published:
`research/deep`, `track-b/real-data`, `m7-2-weight` and any other branch, and no stash, no remote-tracking refs.

## Prerequisites

```bash
pip install git-filter-repo          # or: uv tool install git-filter-repo
git --version                        # 2.30 or newer
```

Create the empty remote repository first (no README, no licence, no `.gitignore`) and note its URL.
This project's public repository is **https://github.com/Satjeet2005/TypeTrace** (v0.2.0 was published with these
steps from a mirror at `~/Desktop/typetrace-public`); the demo is
**https://huggingface.co/spaces/satjeetsingh/TypeTrace** (`scripts/make_hf_space.sh`, `docs/DEMO_SPACE.md`).

## Steps

```bash
# 0. In the working repository: main must contain the release and the tag must exist.
cd ~/Desktop/"font finder"
git log -1 --oneline main && git tag -l 'v0.3.0'

# 1. Fresh mirror clone, in a scratch directory. --no-local copies objects instead of hardlinking.
mkdir -p ~/publish && cd ~/publish
rm -rf typetrace-publish.git
git clone --mirror --no-local ~/Desktop/"font finder" typetrace-publish.git
cd typetrace-publish.git

# 2. Keep only main and its tags: delete every other branch and every tag not reachable from main.
git for-each-ref --format='%(refname)' refs/heads | grep -v '^refs/heads/main$' | xargs -r -n1 git update-ref -d
git for-each-ref --format='%(refname)' | grep -Ev '^refs/(heads/main|tags/)' | xargs -r -n1 git update-ref -d
for t in $(git tag -l); do git merge-base --is-ancestor "$t" main || git tag -d "$t"; done

# 3. Strip the Switzer files from the whole history (rewrites every commit id, tags included).
git filter-repo --invert-paths --path-glob 'ui/public/fonts/switzer-*.woff2' --force

# 4. Verify before anything leaves this machine.
git for-each-ref                                     # only refs/heads/main and refs/tags/*
git log --all --oneline -- 'ui/public/fonts/switzer-*' | wc -l          # must print 0
git rev-list --objects --all | grep -ci switzer.*woff2                  # must print 0
git gc --prune=now --aggressive && git count-objects -vH
docker run --rm --network none -v "$PWD:/repo:ro" zricethezav/gitleaks:latest git /repo --redact   # no real findings
git clone --no-local . /tmp/tt-check && (cd /tmp/tt-check && git checkout v0.3.0 \
  && python -m pytest tests/test_release.py -q)                          # needs the dev environment

# 5. Push main and the tags only. Never --mirror, never --all.
git remote add origin https://github.com/Satjeet2005/TypeTrace.git
git push origin refs/heads/main
git push origin --tags
```

## Afterwards

* The commit ids in the published repository differ from your working repository's (history was rewritten),
  and so do the tag objects. Do not push the working repository to the same remote; later releases
  go through the same procedure again, or switch your working repository to the published one (clone it
  and move work there) once you are ready to leave the old history behind.
* `git filter-repo` removes the `origin` remote on purpose; add it back as in step 5.
* To drop other history you would rather not publish (for example the planning prompts that were removed from
  the tree in this release), add `--path KICKOFF_PROMPTS.md` to the `--invert-paths` command in step 3.
* The Switzer font is loaded from the Fontshare CSS API at runtime (`ui/index.html`); see `THIRD_PARTY.md`.

## Publishing later releases

The mirror `~/Desktop/typetrace-public` is a rewritten copy whose commit ids differ from the working
repository. For the next release, redo the steps above from a fresh mirror clone (the rewrite is deterministic,
so unchanged history keeps the ids already on GitHub and `git push origin main` fast-forwards; if it does
not, stop and check before any force push). Push `main` and tags only, after Agent A confirms the merge.
