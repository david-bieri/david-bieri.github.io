# CV

The CV no longer lives in this repo. The master copy is **[david-bieri/cv](https://github.com/david-bieri/cv)**, which is linked to the Overleaf project through Overleaf's GitHub sync (retired here 4 Dec 2026).

- Edit the CV in Overleaf (or by PR to `david-bieri/cv`, then "Pull GitHub changes" in Overleaf).
- The media section is generated from this repo: with a checkout of `david-bieri/cv` beside this one, run
  `python3 tools/build_cv_media.py > ../cv/media_section.tex` and open a PR on the cv repo. How much of it prints is set by `\CVmediaRecent` in the CV's `main.tex`; see the README in the cv repo.
- The published PDF is `bieri-cv.pdf` at the site root (www.david-bieri.com/bieri-cv.pdf). Overwrite it with the Overleaf PDF when the CV changes; keep the name.
