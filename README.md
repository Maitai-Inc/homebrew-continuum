# Homebrew tap for Continuum

`continuum` answers static change-impact questions about the git checkout in the
current directory (Python and TypeScript/JavaScript): what depends on a symbol, how
far a change reaches, and which tests to run. It never runs tests itself.

```bash
brew install maitai-inc/continuum/continuum
```

or, after `brew tap maitai-inc/continuum`, just `brew install continuum`.
The same CLI is on PyPI: `pip install party-continuum`.

```bash
continuum dependents src/app/billing.py::charge
continuum impact
continuum tests --explain
```

`Formula/continuum.rb` follows PyPI: within about 15 minutes of a `party-continuum`
release, `update` tests the new formula on macOS and Linux and pushes a candidate
branch. It then opens a pull request for that branch and merges it with a token
from the Maitai CI App, so a release reaches `main` without a manual step. Before
merging it checks that the branch holds exactly the tested formula, changes nothing
else, and is newer than what `main` publishes; afterwards it deletes candidate
branches for that and older releases. Edits made to the formula here are
overwritten by the next release.

Publishing needs:

- the Maitai CI App installed on this repository with Contents and Pull requests
  read & write;
- the organization secrets `MAITAI_CI_APP_ID` and `MAITAI_CI_APP_PRIVATE_KEY`
  available to this repository. Without them `update` still stages the candidate
  and links its comparison in the workflow summary, then fails so the missing
  publish is visible.

The default branch should require one approving review, dismissal of stale
approvals, and approval from someone other than the last pusher. The Maitai CI App
is the only bypass actor, in "For pull requests only" mode, so people keep the
review requirement and the App can only publish through a pull request.
