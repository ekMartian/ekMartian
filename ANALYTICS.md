# How the profile cards update

Every image on this profile is drawn by the Python scripts in [`scripts/`](scripts), using only the standard library. Each one comes in a dark and a light version, and the README shows whichever matches your GitHub theme.

| Card | Drawn by | Data | Refreshed |
| --- | --- | --- | --- |
| Header and toolbox | `scripts/cards.py` | written in the script | by hand |
| GitHub activity | `scripts/dashboard.py` | [`data/calendar.json`](data/calendar.json) | daily, 03:23 UTC |
| Languages | `scripts/dashboard.py` | [`data/source.json`](data/source.json) | on demand |
| Codeforces | `scripts/codeforces.py` | [`data/codeforces.json`](data/codeforces.json) | daily, 04:43 UTC |

## What the numbers are

- **GitHub activity** is GitHub's own contribution calendar for this account, including private work that GitHub counts but doesn't show in detail: contributions so far this year, in the last 28 days, and the number of days with any activity in the last 26 weeks. GitHub draws the full graph itself, just below the README.
- **Languages** is the share of source code, by size, in my own projects, public and private. Dependencies, build output, generated files and coursework are left out. The JSON keeps only totals per language: no repository names or paths.
- **Codeforces** comes from the public [Codeforces API](https://codeforces.com/apiHelp/methods). "Problems solved" counts distinct problems with an accepted submission.

## Running it locally

```sh
python3 -m unittest discover -s tests      # tests
python3 -m scripts.cards render             # redraw the header and toolbox
python3 -m scripts.dashboard calendar render # redraw a card from its committed data
python3 -m scripts.dashboard source render
python3 -m scripts.codeforces render
```

Swap `render` for `check` to confirm the images match their data without writing anything.

## Safety

The workflows run only on the default branch. Collecting and publishing are separate jobs: the job that commits never sees the read token, and it accepts only fixed fields with numeric values. If a source is unavailable, or a new snapshot looks wrong (for example, totals that suddenly drop), nothing is published and the last good cards stay up.

The languages card is re-measured on demand. It needs two repository secrets: `PROFILE_READ_TOKEN`, a fine-grained token with read-only access to contents of the selected repositories, and `PROFILE_SOURCE_COHORT`, the list of repositories to measure. When they aren't set, which is the usual state, the daily run skips it and the card keeps its last measurement while the activity card carries on updating.
